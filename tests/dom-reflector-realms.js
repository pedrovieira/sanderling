// EventTarget fires input/change in the target's creation realm after adoption.
(() => {
    "use strict";
    function check(ok, label) { if (!ok) throw new Error(label); }
    function exercise(home, caller) {
        const box = home.document.createElement("input");
        box.type = "checkbox";
        const events = [];
        const controller = new caller.AbortController();
        controller.signal.addEventListener("abort", e => events.push(e));
        box.addEventListener("input", e => {
            events.push(e);
            // Re-enter a second EventTarget while the adopted node is dispatching.
            controller.abort("nested");
        });
        box.addEventListener("change", e => events.push(e));
        caller.document.adoptNode(box);
        caller.document.body.appendChild(box);
        try {
            check(box.ownerDocument === caller.document, "adoption");
            caller.HTMLElement.prototype.click.call(box);
            check(box.checked && events.map(e => e.type).join() === "input,abort,change", "event order");
            for (const event of [events[0], events[2]]) {
                check(event.target === box && event instanceof home.Event, "checkbox realm");
                if (home !== caller) check(!(event instanceof caller.Event), "adopter realm");
            }
            check(events[1].target === controller.signal && events[1] instanceof caller.Event, "nested realm");
        } finally {
            box.remove();
        }
    }
    const frame = document.createElement("iframe");
    document.body.appendChild(frame);
    try {
        const other = frame.contentWindow;
        check(other.Event !== Event, "distinct globals");
        exercise(window, window);
        exercise(other, window);
        exercise(window, other);
        exercise(other, other);
    } finally {
        frame.remove();
    }
    exercise(window, window);
    return "reflector realms ok";
})()
