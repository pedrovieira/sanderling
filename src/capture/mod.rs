//! Cameras, microphones and screens for pages: who may use what, and what is open. The questions
//! to the user are in `browser/capture.rs`. An agent has nobody to ask, see [`answers_itself`].

mod echo;
mod names;
mod open;
mod pictures;
mod wishes;

use std::sync::atomic::{AtomicU64, Ordering};
use std::sync::{Arc, LazyLock, Mutex, MutexGuard, PoisonError};
use std::thread;

use embedder_traits::capture::{CaptureDevice, CaptureError, CaptureKind, CaptureWish};
use sanderling_capture::{Access, Device, Kind, Watch};
use servo::{CaptureDevicesRequest, CaptureRequest, GenericCallback, WebViewId};
use servo_url::ImmutableOrigin;
use url::Url;

pub use self::echo::prepare as prepare_echo;
pub use self::names::{forget as forget_names, keep_in as keep_names_in, site};
pub use self::open::{Open, Plan, may_use};
pub use self::wishes::check_video;

/// How many devices the pages of a tab can have at a time. A call needs three.
const MOST_OPEN: usize = 16;
/// How many frames of a tab can wait to hear of new devices.
const MOST_WATCHERS: usize = 32;

/// Has the browser look at what is new.
pub type Wake = Arc<dyn Fn() + Send + Sync>;

/// Whether pages get what they ask for without a question: only in tests, and only made up devices.
pub fn answers_itself() -> bool {
    static ANSWERS: LazyLock<bool> = LazyLock::new(|| {
        std::env::var_os("SANDERLING_ALLOW_CAPTURE").is_some_and(|allow| allow == "1")
    });
    sanderling_capture::pretend::is_on() && *ANSWERS
}

/// The sites that the user always allows to use a camera or a microphone, as [`site`] calls them.
#[derive(Clone, Default)]
pub struct Stored {
    pub cameras: Vec<String>,
    pub microphones: Vec<String>,
}

impl Stored {
    fn has(&self, site: &str, kind: CaptureKind) -> bool {
        let sites = match kind {
            CaptureKind::Camera => &self.cameras,
            CaptureKind::Microphone => &self.microphones,
            CaptureKind::Speaker | CaptureKind::Screen => return false,
        };
        sites.iter().any(|other| other == site)
    }
}

/// What the page of a tab and the frames in it may use, and do. A new page starts with a new one.
pub struct Captures {
    /// Another one for each page.
    pub page: u64,
    allowed: Vec<(ImmutableOrigin, CaptureKind)>,
    refused: Vec<(ImmutableOrigin, CaptureKind)>,
    /// Whether the user has stopped the page, which then has to ask, whatever was allowed before.
    is_stopped: bool,
    open: Vec<Open>,
}

impl Default for Captures {
    fn default() -> Self {
        static LAST: AtomicU64 = AtomicU64::new(0);
        Self {
            page: LAST.fetch_add(1, Ordering::Relaxed),
            allowed: Vec::new(),
            refused: Vec::new(),
            is_stopped: false,
            open: Vec::new(),
        }
    }
}

/// Whether the page in a tab is of the origin that asks, and not only has a frame of it.
pub fn is_own(page: Option<&Url>, origin: &ImmutableOrigin) -> bool {
    match (page, origin) {
        // Every file has an origin that nothing else is equal to, also when it is looked at again.
        (Some(page), ImmutableOrigin::Opaque(_)) => page.scheme() == "file",
        (Some(page), _) => ImmutableOrigin::new(page) == *origin,
        (None, _) => false,
    }
}

impl Captures {
    /// Whether a page of an origin may use something now. None if the user has to be asked.
    ///
    /// What the user always allows is only for the site itself: any other could have it in a frame
    /// that nobody sees, in a call to a stranger.
    pub fn permission(
        &self,
        page: Option<&Url>,
        origin: &ImmutableOrigin,
        kind: CaptureKind,
        stored: &Stored,
    ) -> Option<bool> {
        if !origin.is_potentially_trustworthy() {
            return Some(false);
        }
        if answers_itself() {
            return Some(true);
        }
        let kind = match kind {
            // Their names come with those of microphones.
            CaptureKind::Speaker => CaptureKind::Microphone,
            CaptureKind::Screen => return None,
            kind => kind,
        };
        let is_in = |list: &[(ImmutableOrigin, CaptureKind)]| {
            list.iter().any(|(other, of)| other == origin && *of == kind)
        };
        if is_in(&self.refused) {
            Some(false)
        } else if is_in(&self.allowed) || self.is_stored(page, origin, kind, stored) {
            Some(true)
        } else {
            None
        }
    }

    fn is_stored(
        &self,
        page: Option<&Url>,
        origin: &ImmutableOrigin,
        kind: CaptureKind,
        stored: &Stored,
    ) -> bool {
        !self.is_stopped
            && is_own(page, origin)
            && site(origin).is_some_and(|site| stored.has(&site, kind))
    }

    /// Until the page goes.
    pub fn allow(&mut self, origin: &ImmutableOrigin, kind: CaptureKind) {
        self.allowed.push((origin.clone(), kind));
    }

    /// Without another question until the page goes.
    pub fn refuse(&mut self, origin: &ImmutableOrigin, kind: CaptureKind) {
        self.refused.push((origin.clone(), kind));
    }

    /// Opens what the page may have.
    pub fn start(
        &mut self,
        page: Option<&Url>,
        request: CaptureRequest,
        plans: Vec<Plan>,
        stored: &Stored,
        wake: Wake,
    ) {
        self.open.retain(|open| !open.is_over());
        if self.open.len() + plans.len() > MOST_OPEN {
            request.answer(Err(CaptureError::NotReadable));
            return;
        }
        let origin = request.origin.clone();
        // What is allowed for now as well stays when the site is taken off the list.
        let is_stored = |kind| {
            !self.allowed.contains(&(origin.clone(), kind))
                && self.is_stored(page, &origin, kind, stored)
        };
        let open = open::start(request, plans, is_stored, wake);
        self.open.extend(open);
    }

    /// Whether anything is open or about to be.
    pub fn is_busy(&self) -> bool {
        self.open.iter().any(|open| !open.is_over())
    }

    /// What is open now, and for whom.
    pub fn opened(&self) -> impl Iterator<Item = &Open> {
        self.open.iter().filter(|open| !open.is_over())
    }

    /// Those that have begun.
    pub fn running(&self) -> impl Iterator<Item = &Open> {
        self.open.iter().filter(|open| open.is_running())
    }

    /// Lets go of what has ended. Returns what the system's settings forbid, if that is why.
    pub fn clean_up(&mut self) -> Option<Access> {
        let denied = self.open.iter().find_map(Open::denied);
        self.open.retain(|open| !open.is_over());
        denied
    }

    /// The user wants the page to stop. It has to ask before it can go on.
    pub fn stop(&mut self) {
        self.open.clear();
        self.allowed.clear();
        self.is_stopped = true;
    }

    /// Closes what is only open because of a site that is not on the lists any more.
    pub fn stored_changed(&mut self, stored: &Stored) {
        self.open.retain(|open| {
            !open.is_stored || site(&open.origin).is_some_and(|site| stored.has(&site, open.kind))
        });
    }
}

/// What a page has asked for, once the devices are known.
pub struct Asked {
    /// For each kind, the devices that would do, the best one first.
    pub groups: Vec<(CaptureKind, Vec<Device>)>,
}

impl Asked {
    pub fn new(request: &CaptureRequest, all: &[Device]) -> Result<Self, CaptureError> {
        let CaptureWish::Devices { audio, video } = &request.wish else {
            return Err(CaptureError::NotFound);
        };
        let ids = |device: &Device| names::ids(&request.origin, device);
        let mut groups = Vec::new();
        if let Some(video) = video {
            check_video(video)?;
            let found = wishes::devices(all, Kind::Camera, &video.device, ids)?;
            groups.push((CaptureKind::Camera, found));
        }
        if let Some(audio) = audio {
            let found = wishes::devices(all, Kind::Microphone, &audio.device, ids)?;
            groups.push((CaptureKind::Microphone, found));
        }
        if groups.is_empty() {
            return Err(CaptureError::NotFound);
        }
        Ok(Self { groups })
    }

    pub fn kinds(&self) -> impl Iterator<Item = CaptureKind> {
        self.groups.iter().map(|(kind, _)| *kind)
    }

    /// What to open, with the device of each kind that was chosen. Without a choice it is the best.
    pub fn plans(self, request: &CaptureRequest, chosen: &[usize]) -> Vec<Plan> {
        let CaptureWish::Devices { audio, video } = &request.wish else {
            return Vec::new();
        };
        let plan = |(at, (kind, mut devices)): (usize, (CaptureKind, Vec<Device>))| {
            let chosen = chosen.get(at).copied().filter(|chosen| *chosen < devices.len());
            let device = devices.swap_remove(chosen.unwrap_or(0));
            match kind {
                CaptureKind::Camera => Some(Plan::Camera(device, video.clone()?)),
                CaptureKind::Microphone => Some(Plan::Microphone(device, audio.clone()?)),
                CaptureKind::Speaker | CaptureKind::Screen => None,
            }
        };
        self.groups.into_iter().enumerate().filter_map(plan).collect()
    }
}

/// Answers `enumerateDevices()`. `may_use` says of a kind whether the page may use it now. If not, it
/// only learns whether there is one.
pub fn list_devices(request: CaptureDevicesRequest, may_use: impl Fn(CaptureKind) -> bool) {
    let kinds = [
        (Kind::Microphone, CaptureKind::Microphone),
        (Kind::Camera, CaptureKind::Camera),
        (Kind::Speaker, CaptureKind::Speaker),
    ];
    let kinds = kinds.map(|(kind, of)| (kind, of, may_use(of)));
    if !request.origin.is_potentially_trustworthy() {
        return;
    }
    // Asking the system can take a moment.
    let _ = thread::Builder::new().name("Capture devices".into()).spawn(move || {
        let list = listed(&sanderling_capture::devices(), &kinds, |device| {
            names::ids(&request.origin, device)
        });
        request.answer(list);
    });
}

fn listed(
    all: &[Device],
    kinds: &[(Kind, CaptureKind, bool)],
    ids: impl Fn(&Device) -> (String, String),
) -> Vec<CaptureDevice> {
    let mut list = Vec::new();
    for (kind, of, is_allowed) in kinds {
        let mut found: Vec<_> = all.iter().filter(|device| device.kind == *kind).collect();
        found.sort_by_key(|device| !device.is_default);
        if *is_allowed {
            list.extend(found.into_iter().map(|device| {
                let (id, group) = ids(device);
                CaptureDevice { kind: *of, id, label: device.label.clone(), group }
            }));
        } else if !found.is_empty() && *of != CaptureKind::Speaker {
            let nothing = String::new;
            list.push(CaptureDevice { kind: *of, id: nothing(), label: nothing(), group: nothing() });
        }
    }
    list
}

/// Pages that want to hear when devices come and go.
struct Watching {
    watch: Option<Watch>,
    known: Vec<Device>,
    pages: Vec<(WebViewId, GenericCallback<()>)>,
}

static WATCHING: Mutex<Watching> = Mutex::new(Watching {
    watch: None,
    known: Vec::new(),
    pages: Vec::new(),
});

fn watching() -> MutexGuard<'static, Watching> {
    WATCHING.lock().unwrap_or_else(PoisonError::into_inner)
}

pub fn watch(page: WebViewId, on_change: GenericCallback<()>) {
    let is_first = {
        let mut watching = watching();
        if watching.pages.iter().filter(|(other, _)| *other == page).count() >= MOST_WATCHERS {
            return;
        }
        watching.pages.push((page, on_change));
        watching.pages.len() == 1
    };
    if is_first {
        let _ = thread::Builder::new().name("Capture devices".into()).spawn(|| {
            // In this order nothing is missed.
            let watch = sanderling_capture::watch(devices_changed);
            let known = sanderling_capture::devices();
            let mut watching = watching();
            watching.known = known;
            let before = watching.watch.replace(watch);
            drop(watching);
            drop(before);
        });
    }
}

/// The system can say this several times for one change, and also when nothing has changed.
fn devices_changed() {
    let now = sanderling_capture::devices();
    let mut watching = watching();
    if now != watching.known {
        watching.known = now;
        watching.pages.retain(|(_, on_change)| on_change.send(()).is_ok());
    }
}

/// The page has gone.
pub fn forget_watchers(page: WebViewId) {
    let mut watching = watching();
    watching.pages.retain(|(other, _)| *other != page);
    if watching.pages.is_empty()
        && let Some(watch) = watching.watch.take()
    {
        // This can wait for a call that waits for the lock.
        thread::spawn(move || drop(watch));
    }
}

/// For pages without anybody to ask: the made up devices of tests, or nothing.
pub fn answer_alone(captures: &mut Captures, page: Option<&Url>, request: CaptureRequest) {
    if !answers_itself() || !request.origin.is_potentially_trustworthy() {
        // Dropping it refuses it.
        return;
    }
    let plans = match &request.wish {
        CaptureWish::Screen(wish) => match sanderling_capture::sources(true) {
            Ok(sources) if !sources.is_empty() => {
                Ok(vec![Plan::Screen(sources[0].id.clone(), wish.clone())])
            }
            _ => Err(CaptureError::NotFound),
        },
        CaptureWish::Devices { .. } => Asked::new(&request, &sanderling_capture::devices())
            .map(|asked| asked.plans(&request, &[])),
    };
    match plans {
        Ok(plans) => captures.start(page, request, plans, &Stored::default(), Arc::new(|| {})),
        Err(error) => _ = request.answer(Err(error)),
    }
}

#[cfg(test)]
mod tests {
    use servo::ServoUrl;

    use super::*;

    fn origin(address: &str) -> ImmutableOrigin {
        ServoUrl::parse(address).unwrap().origin()
    }

    #[test]
    fn who_may_use_what() {
        let (meet, evil) = (origin("https://meet.test/"), origin("https://evil.test/"));
        let page = Url::parse("https://meet.test/room").unwrap();
        let other = Url::parse("https://evil.test/").unwrap();
        let stored = Stored {
            cameras: vec!["meet.test".into()],
            microphones: Vec::new(),
        };
        let mut captures = Captures::default();
        let camera = CaptureKind::Camera;
        assert_eq!(captures.permission(Some(&page), &meet, camera, &stored), Some(true));
        // In a frame of another site, the user has to know who wants it.
        assert_eq!(captures.permission(Some(&other), &meet, camera, &stored), None);
        assert_eq!(captures.permission(Some(&page), &evil, camera, &stored), None);
        let microphone = CaptureKind::Microphone;
        assert_eq!(captures.permission(Some(&page), &meet, microphone, &stored), None);
        captures.allow(&meet, microphone);
        assert_eq!(captures.permission(Some(&page), &meet, microphone, &stored), Some(true));
        assert_eq!(
            captures.permission(Some(&page), &meet, CaptureKind::Speaker, &stored),
            Some(true)
        );
        assert_eq!(captures.permission(Some(&page), &meet, CaptureKind::Screen, &stored), None);
        captures.refuse(&evil, camera);
        assert_eq!(captures.permission(Some(&page), &evil, camera, &stored), Some(false));
        let insecure = origin("http://meet.test/");
        assert_eq!(captures.permission(Some(&page), &insecure, camera, &stored), Some(false));

        captures.stop();
        assert_eq!(captures.permission(Some(&page), &meet, camera, &stored), None);
        assert_eq!(captures.permission(Some(&page), &meet, microphone, &stored), None);
        assert_eq!(captures.permission(Some(&page), &evil, camera, &stored), Some(false));
    }

    #[test]
    fn devices_have_no_names_before_they_are_allowed() {
        let all: Vec<_> = [("a", Kind::Camera, false), ("b", Kind::Camera, true), ("c", Kind::Speaker, true)]
            .into_iter()
            .map(|(id, kind, is_default)| Device {
                id: id.into(),
                kind,
                label: format!("Device {id}"),
                group: "group".into(),
                is_default,
            })
            .collect();
        let list = |is_allowed| {
            let kinds = [
                (Kind::Camera, CaptureKind::Camera, is_allowed),
                (Kind::Speaker, CaptureKind::Speaker, is_allowed),
                (Kind::Microphone, CaptureKind::Microphone, is_allowed),
            ];
            let list = listed(&all, &kinds, |device| (format!("id of {}", device.id), String::new()));
            list.into_iter().map(|device| device.id + "/" + &device.label).collect::<Vec<_>>()
        };
        assert_eq!(list(false), ["/"]);
        assert_eq!(list(true), ["id of b/Device b", "id of a/Device a", "id of c/Device c"]);
    }
}
