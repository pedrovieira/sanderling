/* This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at https://mozilla.org/MPL/2.0/. */

//! Added for Sanderling: what a page or a service worker asks the browser about service workers,
//! and what it hears. The browser has the registrations and the states of the workers. Here are
//! only the objects that scripts see of them.

use std::cell::Cell;
use std::ffi::CString;

use js::context::JSContext;
use js::jsval::{NullValue, UndefinedValue};
use rustc_hash::FxBuildHasher;
use script_bindings::cell::DomRefCell;
use servo_base::id::{ServiceWorkerId, ServiceWorkerRegistrationId};
use servo_constellation_traits::ScriptToConstellationMessage;
use servo_constellation_traits::service_workers::{
    ServiceWorkerAnswer, ServiceWorkerError, ServiceWorkerEvent, ServiceWorkerInfo,
    ServiceWorkerMessage, ServiceWorkerNumber, ServiceWorkerRegistrationInfo,
};
use stylo_atoms::Atom;

use crate::dom::bindings::codegen::Bindings::NavigationPreloadManagerBinding::NavigationPreloadState;
use crate::dom::bindings::error::Error;
use crate::dom::bindings::inheritance::Castable;
use crate::dom::bindings::root::{Dom, DomRoot};
use crate::dom::bindings::str::ByteString;
use crate::dom::bindings::trace::HashMapTracedValues;
use crate::dom::bindings::utils::to_frozen_array;
use crate::dom::client::Client;
use crate::dom::eventtarget::EventTarget;
use crate::dom::globalscope::GlobalScope;
use crate::dom::promise::{Promise, RootedPromise, TracedPromise};
use crate::dom::serviceworker::ServiceWorker;
use crate::dom::serviceworkerregistration::ServiceWorkerRegistration;
use crate::dom::window::Window;
use crate::realms::enter_auto_realm;

/// What a promise gets for an answer without content.
#[derive(Clone, Copy, JSTraceable, MallocSizeOf, PartialEq)]
pub(crate) enum EmptyAnswer {
    Undefined,
    Null,
    /// Whether there was something to do.
    Boolean,
}

#[derive(JSTraceable, MallocSizeOf)]
#[cfg_attr(crown, crown::unrooted_must_root_lint::must_root)]
struct Question {
    promise: TracedPromise,
    empty_answer: EmptyAnswer,
}

/// What a global has of service workers.
#[derive(Default, JSTraceable, MallocSizeOf)]
#[cfg_attr(crown, crown::unrooted_must_root_lint::must_root)]
pub(crate) struct ServiceWorkerObjects {
    /// <https://w3c.github.io/ServiceWorker/#environment-settings-object-service-worker-registration-object-map>
    registrations: DomRefCell<
        HashMapTracedValues<
            ServiceWorkerRegistrationId,
            Dom<ServiceWorkerRegistration>,
            FxBuildHasher,
        >,
    >,
    /// <https://w3c.github.io/ServiceWorker/#environment-settings-object-service-worker-object-map>
    workers: DomRefCell<HashMapTracedValues<ServiceWorkerId, Dom<ServiceWorker>, FxBuildHasher>>,
    /// Those that the browser has not answered yet.
    questions: DomRefCell<HashMapTracedValues<ServiceWorkerNumber, Question, FxBuildHasher>>,
    last_number: Cell<ServiceWorkerNumber>,
}

impl GlobalScope {
    /// Returns whether the message is on its way.
    pub(crate) fn send_to_service_workers(&self, message: ServiceWorkerMessage) -> bool {
        let Some(frame_place) = self.frame_place() else {
            return false;
        };
        self.script_to_constellation_chan()
            .send(ScriptToConstellationMessage::ServiceWorker(
                self.origin().immutable().clone(),
                frame_place,
                Box::new(message),
            ))
            .inspect_err(|error| warn!("Could not send a message about service workers: {error:?}"))
            .is_ok()
    }

    /// Returns a promise that gets the answer. `message` makes the question with the number that
    /// it has to carry.
    #[cfg_attr(crown, expect(crown::unrooted_must_root))]
    pub(crate) fn ask_service_workers(
        &self,
        cx: &mut JSContext,
        empty_answer: EmptyAnswer,
        message: impl FnOnce(ServiceWorkerNumber) -> ServiceWorkerMessage,
    ) -> RootedPromise {
        let promise = Promise::new(cx, self);
        let objects = self.service_worker_objects();
        let number = objects.last_number.get() + 1;
        objects.last_number.set(number);
        if self.send_to_service_workers(message(number)) {
            objects.questions.borrow_mut().insert(
                number,
                Question {
                    promise: promise.to_traced(),
                    empty_answer,
                },
            );
        } else {
            promise.reject_error(cx, Error::Abort(None));
        }
        promise
    }

    /// <https://w3c.github.io/ServiceWorker/#get-the-service-worker-registration-object>
    pub(crate) fn service_worker_registration(
        &self,
        cx: &mut JSContext,
        info: &ServiceWorkerRegistrationInfo,
    ) -> DomRoot<ServiceWorkerRegistration> {
        if let Some(registration) = self.known_registration(info.id) {
            registration.set_workers(cx, info);
            return registration;
        }
        let registration = ServiceWorkerRegistration::new(cx, self, info);
        registration.set_workers(cx, info);
        self.service_worker_objects()
            .registrations
            .borrow_mut()
            .insert(info.id, Dom::from_ref(&*registration));
        registration
    }

    /// <https://w3c.github.io/ServiceWorker/#get-the-service-worker-object>
    pub(crate) fn service_worker(
        &self,
        cx: &mut JSContext,
        info: &ServiceWorkerInfo,
    ) -> DomRoot<ServiceWorker> {
        if let Some(worker) = self.known_service_worker(info.id) {
            return worker;
        }
        let worker = ServiceWorker::new(cx, self, info);
        self.service_worker_objects()
            .workers
            .borrow_mut()
            .insert(info.id, Dom::from_ref(&*worker));
        worker
    }

    fn known_registration(
        &self,
        id: ServiceWorkerRegistrationId,
    ) -> Option<DomRoot<ServiceWorkerRegistration>> {
        self.service_worker_objects()
            .registrations
            .borrow()
            .get(&id)
            .map(|registration| DomRoot::from_ref(&**registration))
    }

    fn known_service_worker(&self, id: ServiceWorkerId) -> Option<DomRoot<ServiceWorker>> {
        self.service_worker_objects()
            .workers
            .borrow()
            .get(&id)
            .map(|worker| DomRoot::from_ref(&**worker))
    }

    /// Has to run in a task of its own, in the order in which the events have come.
    pub(crate) fn handle_service_worker_event(
        &self,
        cx: &mut JSContext,
        event: ServiceWorkerEvent,
    ) {
        let mut realm = enter_auto_realm(cx, self);
        let cx = &mut realm.current_realm();
        match event {
            ServiceWorkerEvent::Answer(number, answer) => self.handle_answer(cx, number, answer),
            // <https://w3c.github.io/ServiceWorker/#update-registration-state-algorithm>
            ServiceWorkerEvent::Changed(info) => {
                if let Some(registration) = self.known_registration(info.id) {
                    registration.set_workers(cx, &info);
                }
            },
            ServiceWorkerEvent::UpdateFound(id) => {
                if let Some(registration) = self.known_registration(id) {
                    registration
                        .upcast::<EventTarget>()
                        .fire_event(cx, Atom::from("updatefound"));
                }
            },
            // <https://w3c.github.io/ServiceWorker/#update-state-algorithm>
            ServiceWorkerEvent::StateChanged(id, state) => {
                if let Some(worker) = self.known_service_worker(id) {
                    worker.set_state(state);
                    worker
                        .upcast::<EventTarget>()
                        .fire_event(cx, atom!("statechange"));
                }
            },
            ServiceWorkerEvent::ControllerChanged(info) => {
                if let Some(container) = self.service_worker_container() {
                    container.set_controller(cx, info);
                }
            },
            ServiceWorkerEvent::Message {
                source,
                origin,
                data,
            } => {
                if let Some(container) = self.service_worker_container() {
                    container.receive_message(cx, source, origin, data);
                }
            },
        }
    }

    fn service_worker_container(
        &self,
    ) -> Option<DomRoot<crate::dom::serviceworkercontainer::ServiceWorkerContainer>> {
        self.downcast::<Window>()?
            .existing_navigator()?
            .existing_service_worker_container()
    }

    fn handle_answer(
        &self,
        cx: &mut JSContext,
        number: ServiceWorkerNumber,
        answer: Result<ServiceWorkerAnswer, ServiceWorkerError>,
    ) {
        let (promise, empty_answer) = {
            let mut questions = self.service_worker_objects().questions.borrow_mut();
            let Some(question) = questions.remove(&number) else {
                return warn!("An answer about service workers that nobody waits for");
            };
            (question.promise.root(cx), question.empty_answer)
        };
        let answer = match answer {
            Ok(answer) => answer,
            Err(error) => return promise.reject_error(cx, to_script_error(error)),
        };
        match answer {
            ServiceWorkerAnswer::Done(done) if empty_answer == EmptyAnswer::Boolean => {
                promise.resolve_native(cx, &done)
            },
            ServiceWorkerAnswer::Nothing | ServiceWorkerAnswer::Done(_) => match empty_answer {
                EmptyAnswer::Undefined => promise.resolve_native(cx, &()),
                EmptyAnswer::Null => promise.resolve_native(cx, &NullValue()),
                EmptyAnswer::Boolean => promise.resolve_native(cx, &false),
            },
            ServiceWorkerAnswer::Registration(info) => {
                let registration = self.service_worker_registration(cx, &info);
                promise.resolve_native(cx, &*registration);
            },
            ServiceWorkerAnswer::Registrations(infos) => {
                let registrations: Vec<_> = infos
                    .iter()
                    .map(|info| self.service_worker_registration(cx, info))
                    .collect();
                rooted!(&in(cx) let mut array = UndefinedValue());
                to_frozen_array(cx, &registrations, array.handle_mut());
                promise.resolve(cx, array.handle());
            },
            ServiceWorkerAnswer::Client(info) => {
                let client = Client::new(cx, self, info);
                promise.resolve_native(cx, &*client);
            },
            ServiceWorkerAnswer::Clients(infos) => {
                let clients: Vec<_> = infos
                    .into_iter()
                    .map(|info| Client::new(cx, self, info))
                    .collect();
                rooted!(&in(cx) let mut array = UndefinedValue());
                to_frozen_array(cx, &clients, array.handle_mut());
                promise.resolve(cx, array.handle());
            },
            ServiceWorkerAnswer::Preload { is_enabled, header } => {
                let mut state = NavigationPreloadState::empty();
                state.enabled = is_enabled;
                state.headerValue = Some(ByteString::new(header));
                promise.resolve_native(cx, &state);
            },
        }
    }
}

fn to_script_error(error: ServiceWorkerError) -> Error {
    match error {
        ServiceWorkerError::Type(text) => {
            Error::Type(CString::new(text).unwrap_or_else(|_| c"Service worker error".to_owned()))
        },
        ServiceWorkerError::Security(text) => Error::Security(Some(text)),
        ServiceWorkerError::InvalidState(text) => Error::InvalidState(Some(text)),
        ServiceWorkerError::NotAllowed(text) => Error::NotAllowed(Some(text)),
        ServiceWorkerError::Abort(text) => Error::Abort(Some(text)),
    }
}
