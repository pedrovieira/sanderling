//! Saves pictures, links and whole pages where the user wants them, and copies pictures. What is
//! saved is in the list of downloads from the moment that the user has chosen a place.

use std::path::PathBuf;
use std::sync::mpsc::{Receiver, Sender, TryRecvError, channel};
use std::sync::{Arc, Mutex, PoisonError};
use std::thread;
use std::time::Duration;

use arboard::ImageData;
use image::RgbaImage;
use net::download::{Download, Sink};
use sanderling::downloads::{Downloads, Problem, Wish, file_name};
use servo::{
    Downloader, EventLoopWaker as _, FilePart, FileProblem, FileStream, JSValue, ServoUrl,
    WebViewId,
};
use url::Url;

use super::{Browser, Waker, with_clipboard};
use crate::saving::{self, Copy};
use crate::{files, picture, settings_page as own_pages};

/// How long a server can take to say something about a file.
const LONGEST_SILENCE: Duration = Duration::from_secs(60);

/// How much of a file is kept in memory while the user chooses a place for it. After that it waits,
/// and is fetched again.
const MOST_AHEAD: usize = 32 * 1024 * 1024;

const LOOK: Duration = Duration::from_millis(200);

/// Something that the user is to choose a place for.
struct Ask {
    name: String,
    answer: Sender<Option<PathBuf>>,
}

/// What a file is to the page that it is on.
pub(super) enum From {
    /// It is in the page with this address, which has loaded it.
    Page(Url),
    /// The page only leads there.
    Link,
}

/// What the threads that save something need of the window.
#[derive(Clone)]
struct Saver {
    downloads: Downloads,
    downloader: Downloader,
    asks: Arc<Mutex<Vec<Ask>>>,
    waker: Waker,
}

/// What windows keep for this.
#[derive(Default)]
pub(super) struct Saving {
    asks: Arc<Mutex<Vec<Ask>>>,
    /// The picture that is to be copied, once it is there. Another one takes its place.
    copied: Arc<Mutex<Copied>>,
}

#[derive(Default)]
struct Copied {
    /// Goes up with each picture that the user asks for.
    number: u64,
    picture: Option<RgbaImage>,
}

impl Browser {
    /// Puts a picture itself into the clipboard. Its page has loaded it, so it is there soon.
    pub(super) fn copy_picture(&self, url: Url, page: Url, webview: WebViewId) {
        let Some(saver) = self.saver() else { return };
        let copied = self.saving.copied.clone();
        let number = {
            let mut copied = copied.lock().unwrap_or_else(PoisonError::into_inner);
            copied.number += 1;
            copied.picture = None;
            copied.number
        };
        thread::spawn(move || {
            let is_wanted = || {
                let copied = copied.lock().unwrap_or_else(PoisonError::into_inner);
                copied.number == number
            };
            let file = saving::fetch(&saver.downloader, &url, &page, webview, is_wanted);
            let picture = file.and_then(|file| picture::whole(file.bytes()));
            let mut copied = copied.lock().unwrap_or_else(PoisonError::into_inner);
            if copied.number != number {
                return;
            }
            if picture.is_none() {
                let download = download(&url, None);
                let problem = Problem::File("This image could not be copied".into());
                let _ = saver.downloads.failed(&download, Wish::default(), problem);
            }
            copied.picture = picture;
            drop(copied);
            saver.waker.wake();
        });
    }

    /// The clipboard is only used from this thread.
    pub(super) fn take_copied_picture(&self) {
        let picture = {
            let mut copied = (self.saving.copied.lock()).unwrap_or_else(PoisonError::into_inner);
            copied.picture.take()
        };
        let Some(picture) = picture else { return };
        let (width, height) = picture.dimensions();
        with_clipboard(|clipboard| {
            clipboard.set_image(ImageData {
                width: width as usize,
                height: height as usize,
                bytes: picture.into_raw().into(),
            })
        });
    }

    fn saver(&self) -> Option<Saver> {
        Some(Saver {
            downloads: self.downloads.clone()?,
            downloader: self.servo.network_manager().downloader(),
            asks: self.saving.asks.clone(),
            waker: self.waker.clone(),
        })
    }

    pub(super) fn save_file(&self, url: Url, from: From, webview: WebViewId) {
        let Some(saver) = self.saver() else { return };
        let page = match from {
            From::Page(page) => Some(page),
            From::Link => {
                // As if the user had opened it.
                self.extensions.allow_opened(&url);
                None
            }
        };
        thread::spawn(move || saver.save_file(url, page, webview));
    }

    /// Saves the page in front as one file.
    pub(super) fn save_page(&self) {
        let (Some(page), Some(saver)) = (self.tabs.page(), self.saver()) else {
            return;
        };
        let Some(url) = page.url().filter(|url| !own_pages::is_own(url)) else {
            return;
        };
        let title = page.page_title().unwrap_or_default();
        let webview = page.id();
        let mark = format!("sanderling{:016x}n", getrandom::u64().unwrap_or_default());
        let script = format!("({})(\"{mark}\")", saving::COPY);
        page.evaluate_javascript(script, move |answer| {
            let copy = match answer {
                Ok(JSValue::String(text)) if !text.is_empty() => serde_json::from_str(&text).ok(),
                _ => None,
            };
            thread::spawn(move || match copy {
                Some(copy) => saver.save_page(&copy, &mark, url, &title, webview),
                // Such as a picture or a text, which is a file already.
                None => saver.save_file(url.clone(), Some(url), webview),
            });
        });
    }

    /// Asks where to put what is ready to be saved.
    pub(super) fn ask_where_to_save(&self) {
        if self.tabs.is_save_wanted.take() {
            self.save_page();
        }
        let asks = {
            let mut asks = (self.saving.asks.lock()).unwrap_or_else(PoisonError::into_inner);
            std::mem::take(&mut *asks)
        };
        for Ask { name, answer } in asks {
            let folder = self.downloads.as_ref().map(|downloads| downloads.folder());
            let ending = name.rsplit_once('.').map(|(_, ending)| ending.to_owned());
            let ending = ending.unwrap_or_default();
            files::save_as(&self.window, folder.as_deref(), &name, &ending, move |path| {
                let _ = answer.send(path);
            });
        }
    }
}

impl Saver {
    /// Returns where the answer will be.
    fn ask(&self, name: String) -> Receiver<Option<PathBuf>> {
        let (answer, answered) = channel();
        let mut asks = self.asks.lock().unwrap_or_else(PoisonError::into_inner);
        asks.push(Ask { name, answer });
        drop(asks);
        self.waker.wake();
        answered
    }

    /// Waits for the page's answer on a thread of its own, and writes the file there too.
    fn save_file(&self, url: Url, page: Option<Url>, webview: WebViewId) {
        let fetch = || {
            let mut stream = (self.downloader).stream(url.clone(), page.as_ref(), Some(webview));
            stream.head(LONGEST_SILENCE).map(|head| (stream, head))
        };
        let (stream, head) = match fetch() {
            Ok(started) => started,
            Err(problem) => {
                let download = download(&url, None);
                let _ = self.downloads.failed(&download, Wish::default(), describe(problem));
                return;
            }
        };
        let download = Download {
            disposition: head.disposition,
            length: head.length,
            ..download(&head.url, head.mime_type)
        };
        let answered = self.ask(file_name(&download));
        let Some((path, early)) = fetch_ahead(stream, &answered) else {
            return;
        };
        let wish = Wish {
            path: Some(path),
            replaces: true,
            extension: None,
        };
        let Some(mut sink) = self.downloads.begin(download, wish).1 else {
            return;
        };
        let rest = match early {
            Early::Part(bytes, stream) => {
                if !sink.write(&bytes) {
                    return;
                }
                Ok(stream)
            }
            Early::Whole(bytes, result) => {
                if sink.write(&bytes) {
                    sink.finish(result.map_err(|problem| describe(problem).to_string()));
                }
                return;
            }
            Early::TooMuch => fetch().map(|(stream, _)| stream),
        };
        match rest {
            Ok(stream) => write(stream, sink),
            Err(problem) => sink.finish(Err(describe(problem).to_string())),
        }
    }

    fn save_page(&self, copy: &Copy, mark: &str, url: Url, title: &str, webview: WebViewId) {
        let name = sanderling::downloads::safe(&format!("{}.html", saving::name_for(title, &url)));
        let Ok(Some(path)) = self.ask(name).recv() else {
            return;
        };
        let wish = Wish {
            path: Some(path),
            replaces: true,
            extension: None,
        };
        let (_, sink) = (self.downloads).begin(download(&url, Some("text/html".into())), wish);
        let Some(mut sink) = sink else { return };
        let html = {
            // Asked from several threads.
            let (sink, downloader) = (Mutex::new(&mut sink), Mutex::new(self.downloader.clone()));
            let is_wanted = || sink.lock().is_ok_and(|sink| sink.is_wanted());
            let fetch = |file: &Url| {
                let downloader = downloader.lock().ok()?.clone();
                saving::fetch(&downloader, file, &url, webview, is_wanted)
            };
            saving::whole_page(copy, mark, &url, fetch, is_wanted)
        };
        if let Some(html) = html
            && sink.write(html.as_bytes())
        {
            sink.finish(Ok(()));
        }
    }
}

/// What has come while the user was choosing.
enum Early {
    Part(Vec<u8>, FileStream),
    Whole(Vec<u8>, Result<(), FileProblem>),
    TooMuch,
}

/// Returns None if the user does not want the file after all.
fn fetch_ahead(
    mut stream: FileStream,
    answered: &Receiver<Option<PathBuf>>,
) -> Option<(PathBuf, Early)> {
    let mut bytes = Vec::new();
    loop {
        match answered.try_recv() {
            Ok(path) => return Some((path?, Early::Part(bytes, stream))),
            Err(TryRecvError::Disconnected) => return None,
            Err(TryRecvError::Empty) => {}
        }
        match stream.next(LOOK) {
            FilePart::Bytes(part) if bytes.len() + part.len() > MOST_AHEAD => {
                drop(stream);
                return Some((answered.recv().ok()??, Early::TooMuch));
            }
            FilePart::Bytes(part) => bytes.extend(part),
            FilePart::End(result) => {
                return Some((answered.recv().ok()??, Early::Whole(bytes, result)));
            }
            FilePart::Nothing => {}
        }
    }
}

fn write(mut stream: FileStream, mut sink: Box<dyn Sink>) {
    loop {
        match stream.next(LOOK) {
            FilePart::Bytes(bytes) => {
                if !sink.write(&bytes) {
                    return;
                }
            }
            FilePart::End(result) => {
                return sink.finish(result.map_err(|problem| describe(problem).to_string()));
            }
            FilePart::Nothing if sink.is_wanted() => {}
            FilePart::Nothing => return,
        }
    }
}

fn download(url: &Url, mime_type: Option<String>) -> Download {
    Download {
        url: ServoUrl::from_url(url.clone()),
        webview: None,
        is_in_frame: false,
        name: None,
        disposition: None,
        mime_type,
        length: None,
    }
}

fn describe(problem: FileProblem) -> Problem {
    match problem {
        FileProblem::Status(status) => Problem::Status(status),
        FileProblem::Network(text) => Problem::Network(text),
    }
}
