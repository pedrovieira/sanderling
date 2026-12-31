//! `chrome.runtime.connectNative` and `sendNativeMessage`: programs on this computer that belong to
//! an extension, such as the app of a password manager.
//!
//! The program's installer leaves a file that says where the program is and which extensions may
//! use it. It does that for Chrome and other browsers, so their places count here too. The program
//! runs outside the sandbox with all that the user may do, so the user is asked before an extension
//! starts one for the first time.
//!
//! Messages are JSON in UTF-8, each after its length in four bytes, over the program's standard
//! input and output.

use std::ffi::OsStr;
use std::fs::File;
use std::io::{self, Read, Write};
#[cfg(windows)]
use std::io::{PipeReader, PipeWriter};
use std::path::{Component, Path, PathBuf, Prefix};
#[cfg(unix)]
use std::process::{Child, ChildStdin, ChildStdout, Command, Stdio};
use std::sync::Arc;
use std::sync::atomic::{AtomicUsize, Ordering};
use std::sync::mpsc::{Receiver, Sender, SyncSender, TryRecvError, channel, sync_channel};
use std::thread;
use std::time::{Duration, Instant};

use serde::{Deserialize, Serialize};
use serde_json::value::RawValue;
use serde_json::{Value, json};
use servo::{EventLoopWaker, StringRequest};

use super::library::short_name;
use super::permissions::{Question, Wish};
use super::session::{ScriptId, Session};
use super::{Extensions, Installed};
use crate::whole_file;

// Extensions look for these texts of Chrome's.
const NOT_FOUND: &str = "Specified native messaging host not found.";
const FORBIDDEN: &str = "Access to the specified native messaging host is forbidden.";
const INVALID_NAME: &str = "Invalid native messaging host name specified.";
const NOT_STARTED: &str = "Failed to start native messaging host.";
const EXITED: &str = "Native host has exited.";
const BROKEN: &str = "Error when communicating with the native messaging host.";

/// The file in the extension's folder with the programs that the user has allowed.
const FILE: &str = "companions.json";
/// Of a file that says where a program is.
const LARGEST_REGISTRATION: u64 = 1 << 20;
/// Of a message from a program. The same as in Chrome, like the next one.
const LARGEST_ANSWER: usize = 1 << 20;
const LARGEST_MESSAGE: usize = 64 << 20;
/// Of all messages that a program has not read yet.
const MOST_UNREAD: usize = 128 << 20;
/// How many messages of a program wait before it has to.
const MOST_ANSWERS: usize = 16;
/// In bytes, of messages that a page has not fetched yet. After that the program has to wait.
const MOST_UNFETCHED: usize = 8 << 20;
/// When to look again whether a page has fetched them.
const FETCH_DELAY: Duration = Duration::from_millis(50);
/// How many programs an extension can have at once.
const MOST_PROGRAMS: usize = 32;
/// How long a program may go on after its input has ended.
const END_LIMIT: Duration = Duration::from_secs(2);
const STACK: usize = 256 * 1024;

/// A program that an extension talks to.
#[derive(Clone, Debug, Deserialize, Eq, PartialEq, Serialize)]
pub struct Program {
    /// Such as `com.example.app`.
    pub name: String,
    pub path: PathBuf,
}

/// What an extension does with programs.
#[derive(Default)]
pub(super) struct Companions {
    /// The file with `saved`.
    file: PathBuf,
    /// What the user has allowed. This counts only while the extension's id is known to be that of
    /// its maker, because another extension could take the id of a removed one.
    saved: Vec<Program>,
    /// The same, until the browser closes or the extension is replaced.
    allowed: Vec<Program>,
    refused: Vec<Program>,
    links: Vec<Link>,
}

/// Between a page and a program.
struct Link {
    page: ScriptId,
    program: Program,
    purpose: Purpose,
    state: State,
}

enum Purpose {
    /// By its id.
    Port(String),
    /// Ends with the program's first message.
    Answer(StringRequest),
}

enum State {
    /// For the user to answer. With the messages from meanwhile, and their size.
    Waiting(Vec<String>, usize),
    Running(Conversation),
}

impl Companions {
    pub(super) fn open(folder: &Path) -> Self {
        let file = folder.join(FILE);
        // Without the file, or with a damaged one, the user is asked again.
        let saved = std::fs::read(&file).ok();
        let saved = saved.and_then(|text| serde_json::from_slice(&text).ok());
        Self {
            file,
            saved: saved.unwrap_or_default(),
            ..Self::default()
        }
    }

    fn is_allowed(&self, program: &Program, is_signed: bool) -> bool {
        self.allowed.contains(program) || (is_signed && self.saved.contains(program))
    }

    /// For the list of extensions: the programs that the user has decided about.
    pub(super) fn describe(&self, is_signed: bool) -> Value {
        let mut allowed: Vec<_> = self.allowed.iter().collect();
        for program in self.saved.iter().filter(|_| is_signed) {
            if !allowed.contains(&program) {
                allowed.push(program);
            }
        }
        let allowed = allowed.into_iter().map(|program| (program, true));
        let refused = self.refused.iter().map(|program| (program, false));
        allowed
            .chain(refused)
            .map(|(program, is_allowed)| {
                json!({ "path": shown_path(&program.path), "is_allowed": is_allowed })
            })
            .collect()
    }

    /// The user is asked again the next time. Ends all programs.
    pub(super) fn forget_decisions(&mut self, session: &mut Session) -> Result<(), String> {
        self.refused.clear();
        self.allowed.clear();
        self.saved.clear();
        self.end_all(session);
        self.save()
    }

    /// Ends all programs, and tells the pages.
    pub(super) fn end_all(&mut self, session: &mut Session) {
        for link in std::mem::take(&mut self.links) {
            link.end(session, EXITED);
        }
    }

    fn save(&self) -> Result<(), String> {
        serde_json::to_vec(&self.saved)
            .map_err(io::Error::from)
            .and_then(|text| whole_file::write(&self.file, &text))
            .map_err(|error| format!("The program could not be noted as allowed: {error}"))
    }

    /// Ends all programs.
    pub(super) fn stop(&mut self) {
        self.links.clear();
    }

    /// Whether this is a port to a program.
    pub(super) fn has_port(&self, page: ScriptId, port: &str) -> bool {
        self.links.iter().any(|link| link.is_port(page, port))
    }

    /// Passes a message on. The caller has made sure that there is such a port.
    pub(super) fn send(
        &mut self,
        session: &mut Session,
        page: ScriptId,
        port: &str,
        message: &str,
    ) {
        let link = self.links.iter().position(|link| link.is_port(page, port));
        let Some(index) = link else { return };
        if self.links[index].send(message.to_owned()).is_err() {
            self.links.swap_remove(index).end(session, BROKEN);
        }
    }

    pub(super) fn disconnect(&mut self, page: ScriptId, port: &str) {
        self.links.retain(|link| !link.is_port(page, port));
    }

    /// Passes on what the programs have said. Returns when to call this again.
    fn tick(&mut self, session: &mut Session, now: Instant) -> Option<Instant> {
        let mut next = None;
        for link in std::mem::take(&mut self.links) {
            // The program of a page that is gone ends here.
            if session.has_document(link.page) {
                self.links.extend(link.read(session, now, &mut next));
            }
        }
        session.set_companions(self.links.iter().map(|link| link.page));
        next
    }
}

impl Link {
    fn is_port(&self, page: ScriptId, port: &str) -> bool {
        self.page == page && matches!(&self.purpose, Purpose::Port(id) if id == port)
    }

    fn send(&mut self, message: String) -> Result<(), ()> {
        if message.len() > LARGEST_MESSAGE {
            return Err(());
        }
        match &mut self.state {
            State::Waiting(messages, size) => {
                *size += message.len();
                if *size > MOST_UNREAD {
                    return Err(());
                }
                messages.push(message);
                Ok(())
            }
            State::Running(conversation) => conversation.send(message),
        }
    }

    /// Passes on what the program has said. Returns the link if it goes on.
    fn read(self, session: &mut Session, now: Instant, next: &mut Option<Instant>) -> Option<Self> {
        let State::Running(conversation) = &self.state else {
            return Some(self);
        };
        loop {
            if session.unfetched(self.page) > MOST_UNFETCHED {
                *next = Some(now + FETCH_DELAY);
                return Some(self);
            }
            let said = match conversation.answers.try_recv() {
                Ok(said) => said,
                Err(TryRecvError::Empty) => return Some(self),
                Err(TryRecvError::Disconnected) => Err(EXITED),
            };
            match (said, &self.purpose) {
                (Ok(message), Purpose::Port(port)) => {
                    session.message_from_program(self.page, port, &message);
                }
                (Ok(message), Purpose::Answer(_)) => {
                    if let Purpose::Answer(request) = self.purpose {
                        request.success(format!(r#"{{"value":{message}}}"#));
                    }
                    return None;
                }
                (Err(reason), _) => {
                    self.end(session, reason);
                    return None;
                }
            }
        }
    }

    /// Tells the page why there is nothing more to come.
    fn end(self, session: &mut Session, reason: &str) {
        match self.purpose {
            Purpose::Port(port) => session.program_ended(self.page, &port, reason),
            Purpose::Answer(request) => request.failure(reason.into()),
        }
    }
}

impl Extensions {
    /// Connects a port of a page to a program.
    pub(super) fn connect_program(
        &self,
        installed: &Installed,
        page: ScriptId,
        port: String,
        name: &str,
    ) -> Result<(), String> {
        let program = self.find_program(installed, name)?;
        if installed.companions.borrow().has_port(page, &port) {
            return Err("There is a port with this id.".into());
        }
        self.link(installed, page, program, Purpose::Port(port), Vec::new());
        Ok(())
    }

    /// Sends a program one message, and the page its answer.
    pub(super) fn ask_program(
        &self,
        installed: &Installed,
        page: ScriptId,
        name: &str,
        message: &str,
        request: StringRequest,
    ) {
        if message.len() > LARGEST_MESSAGE {
            return request.failure(BROKEN.into());
        }
        match self.find_program(installed, name) {
            Ok(program) => {
                let purpose = Purpose::Answer(request);
                self.link(installed, page, program, purpose, vec![message.to_owned()]);
            }
            Err(error) => request.failure(error),
        }
    }

    /// The program that an extension may use by this name, if the user does not mind.
    fn find_program(&self, installed: &Installed, name: &str) -> Result<Program, String> {
        let extension = &installed.extension;
        if !extension.has_permission("nativeMessaging") {
            return Err("The extension does not have the nativeMessaging permission.".into());
        }
        let program = find(name, &extension.id)?;
        let companions = installed.companions.borrow();
        if companions.refused.contains(&program) {
            return Err(FORBIDDEN.into());
        }
        if companions.links.len() >= MOST_PROGRAMS {
            return Err(NOT_STARTED.into());
        }
        Ok(program)
    }

    /// Starts the program, once the user has allowed it.
    fn link(
        &self,
        installed: &Installed,
        page: ScriptId,
        program: Program,
        purpose: Purpose,
        messages: Vec<String>,
    ) {
        let mut companions = installed.companions.borrow_mut();
        let is_signed = self.library.borrow().is_signed(&installed.extension.id);
        let is_allowed = companions.is_allowed(&program, is_signed);
        let size = messages.iter().map(String::len).sum();
        let mut link = Link {
            page,
            program,
            purpose,
            state: State::Waiting(messages, size),
        };
        if is_allowed {
            self.start_program(installed, &mut link);
        } else {
            self.ask_about_program(installed, &link.program);
        }
        companions.links.push(link);
        let pages = companions.links.iter().map(|link| link.page);
        installed.session.borrow_mut().set_companions(pages);
    }

    fn start_program(&self, installed: &Installed, link: &mut Link) {
        let State::Waiting(messages, _) = &mut link.state else {
            return;
        };
        let mut conversation = Conversation::start(
            link.program.path.clone(),
            &installed.extension.id,
            self.waker.borrow().clone(),
        );
        for message in std::mem::take(messages) {
            // They are small enough, or they would not be here.
            let _ = conversation.send(message);
        }
        link.state = State::Running(conversation);
    }

    fn ask_about_program(&self, installed: &Installed, program: &Program) {
        let extension_id = &installed.extension.id;
        let mut questions = self.questions.borrow_mut();
        let is_asked = questions.iter().any(|question| {
            question.extension_id == *extension_id
                && matches!(&question.wish, Wish::Program(asked) if asked == program)
        });
        if is_asked {
            return;
        }
        let id = self.last_question.get() + 1;
        self.last_question.set(id);
        questions.push(Question {
            id,
            extension_id: extension_id.clone(),
            wish: Wish::Program(program.clone()),
            asked_at: Instant::now(),
        });
        self.notifications_changed.set(true);
    }

    /// The user has decided whether an extension may start a program.
    pub(super) fn decide_about_program(
        &self,
        installed: &Installed,
        program: Program,
        is_allowed: bool,
    ) {
        let mut companions = installed.companions.borrow_mut();
        if is_allowed {
            companions.allowed.push(program.clone());
            if self.library.borrow().is_signed(&installed.extension.id) {
                companions.saved.push(program.clone());
                if let Err(error) = companions.save() {
                    eprintln!("sanderling: {error}");
                }
            }
        } else {
            companions.refused.push(program.clone());
        }
        for mut link in std::mem::take(&mut companions.links) {
            if link.program == program && matches!(link.state, State::Waiting(..)) {
                if !is_allowed {
                    link.end(&mut installed.session.borrow_mut(), FORBIDDEN);
                    continue;
                }
                self.start_program(installed, &mut link);
            }
            companions.links.push(link);
        }
    }

    /// What the question about a program says.
    pub(super) fn describe_program(&self, installed: &Installed, program: &Program) -> String {
        let extension = &installed.extension;
        let mut text = format!(
            "It wants to start a program on this computer and exchange messages with it:\n{}",
            shown_path(&program.path)
        );
        if !self.library.borrow().is_signed(&extension.id) {
            // Anyone can write another extension's public key into a file, and has its id then.
            text += &format!(
                "\nThis copy of {} is not signed by its maker. Allow it only if you trust where \
                 it is from.",
                short_name(&extension.name)
            );
        }
        text
    }
}

impl Installed {
    /// Passes on what programs have said. Returns when to call this again.
    pub(super) fn hear_programs(&self, now: Instant) -> Option<Instant> {
        let mut session = self.session.borrow_mut();
        self.companions.borrow_mut().tick(&mut session, now)
    }
}

/// For the question, where a name must not look like more than that.
pub(super) fn shown_path(path: &Path) -> String {
    let is_shown = |c: &char| {
        !c.is_control()
            && !matches!(c, '\u{200b}'..='\u{200f}' | '\u{2028}'..='\u{202e}' | '\u{2060}'..='\u{206f}' | '\u{feff}')
    };
    path.to_string_lossy().chars().filter(is_shown).collect()
}

// Where programs are

/// What a program's installer has written down.
#[derive(Deserialize)]
struct Registration {
    name: String,
    path: String,
    #[serde(rename = "type")]
    kind: String,
    allowed_origins: Vec<String>,
}

/// Looks for a program that an extension may use.
fn find(name: &str, extension_id: &str) -> Result<Program, &'static str> {
    if !is_name(name) {
        return Err(INVALID_NAME);
    }
    choose(name, extension_id, registrations(name))
}

/// The first of the files counts that lets the extension use its program. Browsers have different
/// ids for the same extension.
fn choose(
    name: &str,
    extension_id: &str,
    files: impl IntoIterator<Item = PathBuf>,
) -> Result<Program, &'static str> {
    let mut problem = NOT_FOUND;
    for file in files {
        let Some(registration) = read(&file).filter(|it| it.name == name && it.kind == "stdio")
        else {
            continue;
        };
        let is_for = |origin: &String| {
            let id = origin.strip_prefix("chrome-extension://");
            id.is_some_and(|id| id.strip_suffix('/').unwrap_or(id) == extension_id)
        };
        if !registration.allowed_origins.iter().any(is_for) {
            problem = FORBIDDEN;
            continue;
        }
        let path = PathBuf::from(&registration.path);
        let path = match file.parent() {
            Some(folder) if cfg!(windows) => folder.join(path),
            _ => path,
        };
        if path.is_absolute() && !is_remote(&path) && path.is_file() {
            return Ok(Program {
                name: name.to_owned(),
                path,
            });
        }
    }
    Err(problem)
}

/// Lower case letters, digits and underscores, with single dots between them. It becomes part of a
/// path.
fn is_name(name: &str) -> bool {
    name.split('.').all(|part| {
        let is_right = |byte| matches!(byte, b'a'..=b'z' | b'0'..=b'9' | b'_');
        !part.is_empty() && part.bytes().all(is_right)
    })
}

fn read(file: &Path) -> Option<Registration> {
    if is_remote(file) {
        return None;
    }
    let mut text = String::new();
    let opened = File::open(file).ok()?;
    let mut opened = opened.take(LARGEST_REGISTRATION);
    opened.read_to_string(&mut text).ok()?;
    serde_json::from_str(text.trim_start_matches('\u{feff}')).ok()
}

/// Whether Windows would look for it on another computer, or take it for a device.
fn is_remote(path: &Path) -> bool {
    match path.components().next() {
        Some(Component::Prefix(prefix)) => {
            !matches!(prefix.kind(), Prefix::Disk(_) | Prefix::VerbatimDisk(_))
        }
        _ => false,
    }
}

/// The files that there can be for a program: those for Sanderling, and then those for others.
#[cfg(not(windows))]
fn registrations(name: &str) -> Vec<PathBuf> {
    let home = std::env::var_os("HOME").map(PathBuf::from);
    #[cfg(target_os = "macos")]
    let (own, own_folders, folders) = (
        home.map(|home| home.join("Library/Application Support")),
        [
            "Sanderling",
            "Google/Chrome",
            "Chromium",
            "BraveSoftware/Brave-Browser",
            "Microsoft Edge",
        ],
        [
            "/Library/Application Support/Sanderling/NativeMessagingHosts",
            "/Library/Google/Chrome/NativeMessagingHosts",
            "/Library/Application Support/Chromium/NativeMessagingHosts",
            "/Library/Microsoft/Edge/NativeMessagingHosts",
        ],
    );
    #[cfg(not(target_os = "macos"))]
    let (own, own_folders, folders) = (
        std::env::var_os("XDG_CONFIG_HOME")
            .map(PathBuf::from)
            .or_else(|| Some(home?.join(".config"))),
        [
            "sanderling",
            "google-chrome",
            "chromium",
            "BraveSoftware/Brave-Browser",
            "microsoft-edge",
        ],
        [
            "/etc/sanderling/native-messaging-hosts",
            "/etc/opt/chrome/native-messaging-hosts",
            "/etc/chromium/native-messaging-hosts",
            "/etc/opt/edge/native-messaging-hosts",
        ],
    );
    let file = format!("{name}.json");
    let own = own.into_iter().flat_map(|own| {
        own_folders.map(|folder| own.join(folder).join("NativeMessagingHosts").join(&file))
    });
    let folders = folders.map(|folder| Path::new(folder).join(&file));
    own.chain(folders).collect()
}

/// The files that there can be for a program: those for Sanderling, and then those for others.
#[cfg(windows)]
fn registrations(name: &str) -> Vec<PathBuf> {
    use windows_sys::Win32::System::Registry::{
        HKEY_CURRENT_USER, HKEY_LOCAL_MACHINE, RRF_SUBKEY_WOW6432KEY, RRF_SUBKEY_WOW6464KEY,
    };

    let browsers = [
        "Sanderling",
        r"Google\Chrome",
        "Chromium",
        r"BraveSoftware\Brave-Browser",
        r"Microsoft\Edge",
    ];
    let mut files = Vec::new();
    for browser in browsers {
        let key = format!(r"SOFTWARE\{browser}\NativeMessagingHosts\{name}");
        for root in [HKEY_CURRENT_USER, HKEY_LOCAL_MACHINE] {
            // Programs with 32 bits have a part of the registry of their own.
            for view in [RRF_SUBKEY_WOW6432KEY, RRF_SUBKEY_WOW6464KEY] {
                files.extend(registry_path(root, &key, view));
            }
        }
    }
    files.retain(|file| file.is_absolute());
    files.dedup();
    files
}

/// The text that a registry key itself has.
#[cfg(windows)]
fn registry_path(
    root: windows_sys::Win32::System::Registry::HKEY,
    key: &str,
    view: u32,
) -> Option<PathBuf> {
    use std::os::windows::ffi::OsStringExt;
    use std::ptr::{null, null_mut};

    use windows_sys::Win32::System::Registry::{RRF_RT_REG_SZ, RegGetValueW};

    let key: Vec<u16> = key.encode_utf16().chain([0]).collect();
    // Longer than any path that programs can open without special names.
    let mut text = [0_u16; 1024];
    let mut size = size_of_val(&text) as u32;
    // SAFETY: the key ends with a zero, and `size` is the room in `text` in bytes.
    let result = unsafe {
        RegGetValueW(
            root,
            key.as_ptr(),
            null(),
            RRF_RT_REG_SZ | view,
            null_mut(),
            text.as_mut_ptr().cast(),
            &mut size,
        )
    };
    let length = text.iter().position(|&unit| unit == 0)?;
    let is_there = result == 0 && length > 0;
    is_there.then(|| std::ffi::OsString::from_wide(&text[..length]).into())
}

// Talking to a program

/// What a program says, or why it says nothing more.
type Said = Result<String, &'static str>;

/// A program that runs, or is about to. Dropping this ends it.
struct Conversation {
    messages: Sender<String>,
    /// The size of those that the program has not read yet.
    unread: Arc<AtomicUsize>,
    answers: Receiver<Said>,
    /// Closes when this is dropped.
    _is_wanted: Sender<()>,
}

impl Conversation {
    /// Returns before the program runs, because the system can take a while to start one.
    fn start(path: PathBuf, extension_id: &str, waker: Option<Arc<dyn EventLoopWaker>>) -> Self {
        let (messages, inbox) = channel();
        let (outbox, answers) = sync_channel(MOST_ANSWERS);
        let (is_wanted, unwanted) = channel();
        let unread = Arc::new(AtomicUsize::new(0));
        let teller = Teller { outbox, waker };
        let extension_id = extension_id.to_owned();
        let unread_there = unread.clone();
        spawn_thread("Companion", move || {
            if let Err(error) = run(
                &path,
                &extension_id,
                inbox,
                unread_there,
                &teller,
                &unwanted,
            ) {
                eprintln!("sanderling: could not start {}: {error}", path.display());
                teller.tell(Err(NOT_STARTED));
            }
        });
        Self {
            messages,
            unread,
            answers,
            _is_wanted: is_wanted,
        }
    }

    fn send(&mut self, message: String) -> Result<(), ()> {
        let size = message.len();
        if self.unread.fetch_add(size, Ordering::Relaxed) + size > MOST_UNREAD {
            return Err(());
        }
        // If the program has ended, the page hears about it soon.
        let _ = self.messages.send(message);
        Ok(())
    }
}

/// Speaks to the browser's main thread.
#[derive(Clone)]
struct Teller {
    outbox: SyncSender<Said>,
    waker: Option<Arc<dyn EventLoopWaker>>,
}

impl Teller {
    /// Waits while there is too much to tell. Returns false if nobody listens any more.
    fn tell(&self, said: Said) -> bool {
        let is_heard = self.outbox.send(said).is_ok();
        if let Some(waker) = &self.waker {
            waker.wake();
        }
        is_heard
    }
}

fn spawn_thread(name: &str, work: impl FnOnce() + Send + 'static) -> bool {
    let builder = thread::Builder::new().name(name.into()).stack_size(STACK);
    builder.spawn(work).is_ok()
}

#[cfg(windows)]
use sanderling_sandbox::Outside as Process;

#[cfg(unix)]
struct Process(Child);

/// Starts a program, with pipes for its input and output. It gets nothing else of the browser's.
#[cfg(unix)]
fn start(path: &Path, extension_id: &str) -> io::Result<(Process, ChildStdin, ChildStdout)> {
    use std::os::unix::process::CommandExt;

    let mut command = Command::new(path);
    command
        .arg(format!("chrome-extension://{extension_id}/"))
        .stdin(Stdio::piped())
        .stdout(Stdio::piped());
    if let Some(folder) = path.parent() {
        command.current_dir(folder);
    }
    for (name, _) in std::env::vars_os() {
        if !is_passed_on(&name) {
            command.env_remove(name);
        }
    }
    // Ctrl+C in a terminal is for the browser, which then ends the program.
    command.process_group(0);
    // SAFETY: between `fork` and `exec`, this only makes system calls that are allowed there.
    unsafe {
        command.pre_exec(|| {
            keep_files_from_program();
            Ok(())
        });
    }
    let mut program = command.spawn()?;
    let (Some(input), Some(output)) = (program.stdin.take(), program.stdout.take()) else {
        unreachable!("both are pipes");
    };
    Ok((Process(program), input, output))
}

#[cfg(unix)]
impl Process {
    /// Returns whether it has ended by then.
    fn wait(&mut self, limit: Duration) -> bool {
        let limit = Instant::now() + limit;
        while Instant::now() < limit {
            match self.0.try_wait() {
                Ok(None) => thread::sleep(Duration::from_millis(20)),
                _ => return true,
            }
        }
        false
    }

    fn end(&mut self) {
        let _ = self.0.kill();
        // Otherwise it stays around as a zombie.
        let _ = self.0.wait();
    }
}

#[cfg(windows)]
fn start(path: &Path, extension_id: &str) -> io::Result<(Process, PipeWriter, PipeReader)> {
    let origin = format!("chrome-extension://{extension_id}/");
    // The second one is what Chrome says for service workers, which have no window.
    let arguments = [&*origin, "--parent-window=0"];
    sanderling_sandbox::spawn_outside(path, &arguments, is_passed_on)
}

/// Whether the program gets a variable of our environment. Some are about this browser alone.
fn is_passed_on(name: &OsStr) -> bool {
    !name
        .to_string_lossy()
        .to_ascii_uppercase()
        .starts_with("SANDERLING_")
}

/// Closes all but the standard files when the program starts. Rust opens its own like this, but
/// some that other libraries have opened would stay open.
#[cfg(unix)]
fn keep_files_from_program() {
    const FIRST: libc::c_int = 3;
    // SAFETY: these change nothing but a flag of files, in the new process alone.
    unsafe {
        #[cfg(target_os = "linux")]
        {
            // `CLOSE_RANGE_CLOEXEC`, since Linux 5.11.
            let flag: libc::c_uint = 1 << 2;
            if libc::syscall(libc::SYS_close_range, FIRST, libc::c_uint::MAX, flag) == 0 {
                return;
            }
        }
        let mut limit = libc::rlimit {
            rlim_cur: 0,
            rlim_max: 0,
        };
        let is_known = libc::getrlimit(libc::RLIMIT_NOFILE, &mut limit) == 0;
        let most = if is_known {
            limit.rlim_cur.min(1 << 16)
        } else {
            1 << 16
        };
        for file in FIRST..most as libc::c_int {
            libc::fcntl(file, libc::F_SETFD, libc::FD_CLOEXEC);
        }
    }
}

/// Starts the program and stays until it has ended.
fn run(
    path: &Path,
    extension_id: &str,
    inbox: Receiver<String>,
    unread: Arc<AtomicUsize>,
    teller: &Teller,
    unwanted: &Receiver<()>,
) -> io::Result<()> {
    let (mut program, input, output) = start(path, extension_id)?;
    let reader = teller.clone();
    let is_working = spawn_thread("CompanionInput", move || {
        // An error means that the program has ended, which the other thread sees too.
        let _ = write_messages(input, &inbox, &unread);
    }) && spawn_thread("CompanionOutput", move || {
        read_messages(output, &reader);
    });
    if is_working {
        // This never gets a message. It ends when the browser does not need the program any more,
        // and so does the program's input.
        let _ = unwanted.recv();
    } else {
        teller.tell(Err(NOT_STARTED));
    }
    if !program.wait(END_LIMIT) {
        program.end();
    }
    Ok(())
}

fn write_messages(
    mut input: impl Write,
    inbox: &Receiver<String>,
    unread: &AtomicUsize,
) -> io::Result<()> {
    for message in inbox {
        // `LARGEST_MESSAGE` fits.
        input.write_all(&(message.len() as u32).to_ne_bytes())?;
        input.write_all(message.as_bytes())?;
        input.flush()?;
        unread.fetch_sub(message.len(), Ordering::Relaxed);
    }
    Ok(())
}

fn read_messages(mut output: impl Read, teller: &Teller) {
    loop {
        let said = read_message(&mut output);
        let is_end = said.is_err();
        if !teller.tell(said) || is_end {
            return;
        }
    }
}

fn read_message(output: &mut impl Read) -> Said {
    let mut length = [0; 4];
    output.read_exact(&mut length).map_err(|_| EXITED)?;
    let length = u32::from_ne_bytes(length) as usize;
    if length > LARGEST_ANSWER {
        return Err(BROKEN);
    }
    let mut message = vec![0; length];
    output.read_exact(&mut message).map_err(|_| EXITED)?;
    let message = String::from_utf8(message).map_err(|_| BROKEN)?;
    // It becomes part of other JSON, and must not be able to add to that.
    match serde_json::from_str::<&RawValue>(&message) {
        Ok(_) => Ok(message),
        Err(_) => Err(BROKEN),
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    const ID: &str = "odlameecjipmbmbejkplpemijjgpljce";

    #[test]
    fn names() {
        assert!(is_name("com.example.my_app2"));
        assert!(is_name("app"));
        for wrong in [
            "", ".", ".a", "a.", "a..b", "../a", "a/b", r"a\b", "A", "a b", "a\0", "é",
        ] {
            assert!(!is_name(wrong), "{wrong:?}");
        }
    }

    #[test]
    fn registrations_count_only_for_their_extensions() {
        let folder =
            std::env::temp_dir().join(format!("sanderling-programs-{}", std::process::id()));
        std::fs::create_dir_all(&folder).unwrap();
        let program = std::env::current_exe().unwrap();
        let write = |file: &str, name: &str, path: &Path, origin: &str| {
            let text = json!({
                "name": name, "description": "", "path": path, "type": "stdio",
                "allowed_origins": ["https://example.com/", origin],
            });
            let file = folder.join(file);
            std::fs::write(&file, text.to_string()).unwrap();
            file
        };
        let own = format!("chrome-extension://{ID}/");
        let right = write("right", "app", &program, &own);
        let other = write("other", "app", &program, "chrome-extension://aaaa/");
        let any = write("any", "app", &program, "chrome-extension://*/");
        let wrong_name = write("name", "app2", &program, &own);
        let relative = write("relative", "app", Path::new("../nothing"), &own);
        let far = write("far", "app", Path::new(r"\\server\share\a.exe"), &own);
        let missing = folder.join("missing");
        let path = |files: &[&PathBuf]| {
            let found = choose("app", ID, files.iter().map(|&file| file.clone()));
            found.map(|program| program.path)
        };
        assert_eq!(path(&[&right]), Ok(program.clone()));
        assert_eq!(path(&[&missing, &any, &other, &right]), Ok(program));
        assert_eq!(path(&[&other]), Err(FORBIDDEN));
        assert_eq!(path(&[&any]), Err(FORBIDDEN));
        for file in [&wrong_name, &relative, &far, &missing] {
            assert_eq!(path(&[file]), Err(NOT_FOUND));
        }
        std::fs::remove_dir_all(folder).unwrap();
    }

    #[test]
    fn messages_of_programs() {
        let frame = |length: usize, text: &[u8]| {
            let mut bytes = (length as u32).to_ne_bytes().to_vec();
            bytes.extend(text);
            bytes
        };
        let read = |bytes: Vec<u8>| read_message(&mut bytes.as_slice());
        assert_eq!(read(frame(7, br#"{"a":1}"#)), Ok(r#"{"a":1}"#.into()));
        assert_eq!(read(Vec::new()), Err(EXITED));
        assert_eq!(read(frame(9, b"{}")), Err(EXITED));
        assert_eq!(read(frame(LARGEST_ANSWER + 1, b"")), Err(BROKEN));
        // These would add events of their own to those for the page.
        for text in ["", "1},{\"type\":\"event\"", "1 2", "{\"a\"", "\u{0}"] {
            assert_eq!(read(frame(text.len(), text.as_bytes())), Err(BROKEN));
        }
        assert_eq!(read(frame(3, b"\"\xff\"")), Err(BROKEN));
        // Deep nesting must not use up the stack.
        let deep = "[".repeat(LARGEST_ANSWER);
        assert_eq!(read(frame(deep.len(), deep.as_bytes())), Err(BROKEN));
        let half = LARGEST_ANSWER / 2;
        let deep = "[".repeat(half) + &"]".repeat(half);
        assert_eq!(read(frame(deep.len(), deep.as_bytes())), Ok(deep.clone()));
    }

    #[test]
    fn paths_in_questions() {
        assert_eq!(shown_path(Path::new("/a\n/b\u{202e}c")), "/a/bc");
    }
}
