/* This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at https://mozilla.org/MPL/2.0/. */

#![deny(unsafe_code)]
#![deny(clippy::unwrap_used)]
#![deny(clippy::panic)]

#[macro_use]
mod tracing;

mod broadcastchannel;
mod browsingcontext;
mod code_store;
mod constellation;
mod constellation_webview;
mod embedder;
mod event_loop;
mod gateway;
mod logging;
mod pipeline;
#[cfg(feature = "multiprocess")]
mod process_manager;
#[cfg(feature = "multiprocess")]
mod sandboxing;
mod screenshot_readiness_request;
mod service_worker_disk;
mod service_workers;
mod session_history;
#[cfg(feature = "multiprocess")]
mod style_settings;
mod web_locks;

pub use crate::code_store::{
    forget_machine_code, processes_with_stored_machine_code, turn_off_stored_machine_code,
};
pub use crate::constellation::{Constellation, InitialConstellationState};
pub use crate::embedder::ConstellationToEmbedderMsg;
pub use crate::event_loop::EventLoop;
pub use crate::gateway::is_active;
#[cfg(feature = "multiprocess")]
pub use crate::event_loop::NewScriptEventLoopProcessInfo;
pub use crate::logging::{FromEmbedderLogger, FromScriptLogger};
#[cfg(feature = "multiprocess")]
#[cfg(feature = "multiprocess")]
pub use crate::sandboxing::CONTENT_PROGRAM;
#[cfg(feature = "webgl")]
pub use crate::sandboxing::{start_drawing, start_graphics};
pub use crate::sandboxing::{
    DECODER_PROCESS, DRAWING_PROCESS, GRAPHICS_PROCESS, NETWORK_PROCESS, UnprivilegedContent,
    content_process_sandbox_profile, start_network,
};
