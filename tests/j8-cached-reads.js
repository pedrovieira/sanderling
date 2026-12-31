// Run the same compiled reads with fresh receivers and changed descriptors.
(() => {
    "use strict";
    function check(ok, where) { if (!ok) throw new Error(where); }
    function caught(f) {
        try { f(); } catch (error) { return error; }
        throw new Error("missing exception");
    }
    function first(o) { return o.key; }
    function later(o) { return o.tail; }
    function call(o, n) { return o.fn(n); }
    function plus(n) { return this.key + n; }
    function make(n) { return { key: n, a: 1, b: 2, c: 3, tail: -n, fn: plus }; }
    const a = make(10), b = make(20);
    for (let i = 0; i < 16384; ++i) {
        const row = i & 1 ? a : b, n = i & 1 ? 10 : 20;
        check(first(row) === n && later(row) === -n && call(row, i) === n + i, "warm");
    }
    a.key = -0;
    a.tail = NaN;
    check(Object.is(first(a), -0) && Number.isNaN(later(a)), "same shape");
    const token = {};
    Object.defineProperty(a, "key", { value: token, writable: false });
    Object.defineProperty(a, "tail", { value: b, enumerable: false });
    check(first(a) === token && later(a) === b, "attributes");
    check(caught(() => { a.key = 4; }) instanceof TypeError && first(a) === token, "read only");
    let gets = 0, calls = 0, traps = 0;
    Object.defineProperty(a, "key", { get() {
        ++gets;
        check(this === a && first(b) === 20, "getter reentry");
        Object.defineProperty(this, "key", { value: 6, writable: true });
        return 5;
    } });
    check(first(a) === 5 && first(a) === 6 && gets === 1, "getter replacement");
    Object.defineProperty(a, "tail", { get() { ++gets; throw token; } });
    let kept = b;
    check(caught(() => { kept = later(a); }) === token && kept === b && gets === 2, "load throw");
    Object.defineProperty(a, "fn", { get() {
        ++gets;
        return function(n) { ++calls; check(this === a, "method receiver"); return this.key - n; };
    } });
    check(call(a, 2) === 4 && gets === 3 && calls === 1, "method getter");
    Object.defineProperty(a, "fn", { value: undefined });
    check(caught(() => call(a, 0)) instanceof TypeError, "noncallable");
    const proto = { key: 11, tail: 12, fn: plus };
    delete a.key;
    delete a.tail;
    delete a.fn;
    Object.setPrototypeOf(a, proto);
    check(first(a) === 11 && later(a) === 12 && call(a, 7) === 18, "inherited");
    proto.tail = 13;
    a.key = 14;
    check(first(a) === 14 && later(a) === 13 && call(a, 7) === 21, "shadow");
    const {proxy, revoke} = Proxy.revocable(b, { get(target, name, receiver) {
        ++traps;
        if (name === "tail") throw token;
        return name === "key" ? 17 : Reflect.get(target, name, receiver);
    } });
    check(first(proxy) === 17 && call(proxy, 7) === 24 && caught(() => later(proxy)) === token, "proxy");
    revoke();
    check(caught(() => first(proxy)) instanceof TypeError && traps === 4, "revoked");
    const dict = Object.create(null);
    dict.key = 30;
    dict.tail = 31;
    for (let i = 0; i < 1100; ++i) dict["field" + i] = i;
    check(first(dict) === 30 && later(dict) === 31, "many properties");
    for (let i = 0; i < 1100; i += 2) delete dict["field" + i];
    delete dict.tail;
    dict.tail = 32;
    check(first(dict) === 30 && later(dict) === 32, "deleted properties");
    const typed = new Uint8Array(4);
    typed.key = 9;
    typed.tail = 10;
    check(first(typed) === 9 && later(typed) === 10, "typed");
    check(first("abc") === undefined && caught(() => later(null)) instanceof TypeError, "primitive");
    const frame = document.createElement("iframe");
    document.body.append(frame);
    try {
        const foreign = new frame.contentWindow.Object();
        Object.assign(foreign, make(44));
        check(Object.getPrototypeOf(foreign) !== Object.prototype && first(foreign) === 44
              && later(foreign) === -44 && call(foreign, 1) === 45, "foreign");
    } finally {
        frame.remove();
    }
    const keep = [];
    for (let i = 0; i < 8192; ++i) {
        const row = make(i);
        if (!(i & 127)) keep.push(row);
        check(first(row) === i && later(row) === -i && call(row, i) === 2*i, "new receiver");
    }
    for (let i = 0; i < keep.length; ++i) check(later(keep[i]) === -128*i, "retained");
    check(first(b) === 20 && later(b) === -20 && call(b, 7) === 27, "initial receiver");
    return "cached reads ok";
})()
