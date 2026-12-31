// Run with bench_shapes on the control first, then on the candidate.
(() => {
    "use strict";
    function equal(value, expected, where) {
        if (!Object.is(value, expected)) throw Error(where + " expected " + String(expected) + ", got " + String(value));
    }
    function thrown(f) {
        try { f(); } catch (e) { return e; }
        throw Error("missing exception");
    }
    const keys = Object.keys, slot = Object.getOwnPropertyDescriptor(Object, "keys");
    const holder = { keys }, token = {}, sym = Symbol("ignored");
    function count(x) { return Object.keys(x).length; }
    function plain(fn, x) { return fn(x).length; }
    function named(box, x) { return box.keys(x).length; }
    function deferred(box, arg) { return box().keys(arg()).length; }
    function extra(x, side) { return Object.keys(x, side()).length; }
    function moved(x) {
        let alias;
        const n = (alias = Object.keys(x)).length;
        return [n, alias];
    }
    function retained(x, keep) {
        const list = Object.keys(x);
        const n = list.length;
        if (keep) keep.push(list);
        return n;
    }
    // Only ordinary data goes through the independent descriptor check. A
    // second enumeration of a proxy could duplicate observable effects.
    function ordinary(x, names) {
        const own = Object.getOwnPropertyNames(x).filter(k => Object.getOwnPropertyDescriptor(x, k).enumerable);
        equal(own.join("|"), names.join("|"), "descriptor order");
        equal(own.length, names.length, "descriptor count");
        equal(keys(x).join("|"), own.join("|"), "materialized order");
        equal(count(x), own.length, "builtin");
        equal(plain(keys, x), own.length, "plain");
        equal(named(holder, x), own.length, "method");
    }

    // These direct calls use different sources of the argument to exercise
    // ordinary and short dispatch before the functions can tier up.
    function parsed(fn, text) { return fn(JSON.parse(text)).length; }
    function immediate(fn, value) { return fn(value).length; }
    function projected(fn, record) { return fn(record.data).length; }
    function numeric(fn, value) { return fn(value)[0]; }
    function dynamic(fn, value, field) { return fn(value)[field]; }
    function mixed(fn, value, escape) {
        const list = fn(value);
        if (escape) return list;
        const n = list.length;
        return [n, list];
    }
    const specimen = { foo: 1, "01": 2, "1.2": 3, "4294967295": 4 };
    const record = { data: specimen };
    const text = JSON.stringify(specimen);
    const survivors = [];
    for (let i = 0; i < 160; ++i) {
        equal(parsed(keys, text), 4, "parsed keys");
        equal(immediate(keys, specimen), 4, "direct alias");
        equal(projected(keys, record), 4, "field argument");
        if ((i & 15) === 0) survivors.push(keys(specimen));
    }
    const order = "foo|01|1.2|4294967295";
    for (let i = 0; i < survivors.length; ++i) {
        equal(survivors[i].join("|"), order, "independent array");
        survivors[i].length = 0;
        survivors[i].push("local");
        equal(immediate(keys, specimen), 4, "private list survives mutation");
        equal(numeric(keys, specimen), "foo", "other consumer");
        equal(dynamic(keys, specimen, "length"), 4, "computed length");
        equal(dynamic(keys, specimen, "0"), "foo", "computed index");
    }
    const pair2 = mixed(keys, specimen, false);
    equal(pair2[0], 4, "live length");
    equal(pair2[1].join("|"), order, "live result");
    equal(mixed(keys, specimen, true) !== pair2[1], true, "conflicting use returns fresh result");

    const nonenum = Symbol();
    Object.defineProperty(specimen, "invisible", {value: 0, configurable: true});
    specimen[nonenum] = 1;
    // At this very same call site, substitute other genuine native methods.
    equal(immediate(Object.getOwnPropertyNames, specimen), 5, "names include hidden");
    equal(immediate(Object.getOwnPropertySymbols, specimen), 1, "symbols only");
    equal(immediate(Reflect.ownKeys, specimen), 6, "all keys");
    equal(immediate(keys, specimen), 4, "actual intrinsic restored");
    equal(immediate(keys, Object.create(null)), 0, "empty null-prototype");
    equal(immediate(keys, new Uint8Array(3)), 3, "typed array");
    equal(immediate(keys, new String("ab")), 2, "boxed indices");
    equal(immediate(keys, (function() { return arguments; })(1, 2)), 2, "arguments indices");
    const sparse = [];
    sparse[200] = 1;
    sparse.a = 2;
    equal(immediate(keys, sparse), 2, "sparse indices");
    const revoked = Proxy.revocable(specimen, {});
    revoked.revoke();
    equal(thrown(() => immediate(keys, revoked.proxy)) instanceof TypeError, true, "revoked input");
    equal(thrown(() => new keys(specimen)) instanceof TypeError, true, "constructor error");
    equal(thrown(() => immediate(() => null, specimen)) instanceof TypeError, true, "null result");
    equal(thrown(() => parsed(keys, "[")) instanceof SyntaxError, true, "argument exception");
    equal(immediate(keys, specimen), 4, "resume after exceptions");

    // Re-enter the exact same call site during key enumeration, then unwind.
    let traffic = "";
    const nested = new Proxy({one: 1, two: 2}, {
        ownKeys(t) {
            traffic += "K";
            equal(immediate(keys, specimen), 4, "reentry");
            return Reflect.ownKeys(t);
        },
        getOwnPropertyDescriptor(t, k) {
            traffic += k;
            if (k === "two") throw token;
            return Reflect.getOwnPropertyDescriptor(t, k);
        }
    });
    equal(thrown(() => immediate(keys, nested)), token, "reentrant descriptor failure");
    equal(traffic, "Konetwo", "single reentrant enumeration");
    const alternative = function keys() {
        return new Proxy({}, {get(t, k) {
            equal(k, "length", "replacement read");
            traffic += "L";
            return token;
        }});
    };
    equal(immediate(alternative, specimen), token, "same name replacement");
    equal(traffic, "KonetwoL", "replacement read once");
    for (let i = 0; i < 32; ++i) {
        Object.defineProperty(specimen, "hidden", {configurable: true, enumerable: !!(i & 1), get() { throw token; }});
        equal(immediate(keys, specimen), 4 + (i & 1), "changed descriptor");
        specimen[i] = true;
        equal(immediate(keys, specimen), 5 + (i & 1), "index added");
        delete specimen[i];
    }
    delete specimen.hidden;
    const locked = Object.freeze({ a: 1, b: 2 });
    equal(immediate(keys, locked), 2, "frozen input");
    const long = {};
    for (let i = 0; i < 257; ++i) long["field" + i] = i;
    equal(immediate(keys, long), 257, "large input");
    for (let i = 0; i < 257; ++i) if (i % 3 === 0) delete long["field" + i];
    equal(immediate(keys, long), 171, "dictionary churn");
    if (typeof globalThis.gc === "function") globalThis.gc();
    equal(immediate(keys, specimen), 4, "after possible collection");
    equal(pair2[1].join("|"), order, "old array remains intact");
    const suspended = (function* () { const array = keys(specimen); yield array.length; return array; })();
    equal(suspended.next().value, 4, "suspension");
    equal(suspended.next().value.join("|"), order, "resume with materialized array");

    const row = { a: 1, b: 2 }, old = [];
    ordinary(row, ["a", "b"]);
    for (let i = 0; i < 8192; ++i) {
        equal(count(row), 2, "warm");
        equal(plain(keys, row), 2, "warm plain");
        equal(named(holder, row), 2, "warm method");
        equal(retained(row, null), 2, "warm conditional");
        equal(moved(row)[0], 2, "warm move");
    }
    equal(retained(row, old), 2, "retained length");
    const pair = moved(row);
    equal(Array.isArray(pair[1]), true, "alias is array");
    equal(pair[1] === old[0], false, "fresh arrays");
    pair[1][0] = "changed";
    pair[1].push("extra");
    equal(pair[0], 2, "saved length");
    equal(pair[1].join(), "changed,b,extra", "alias survives");
    ordinary(row, ["a", "b"]);
    row.c = 3;
    ordinary(row, ["a", "b", "c"]);
    Object.defineProperty(row, "a", { enumerable: false });
    ordinary(row, ["b", "c"]);
    Object.defineProperty(row, "a", { enumerable: true });
    delete row.b;
    row.b = 4;
    ordinary(row, ["a", "c", "b"]);
    equal(old[0].join(), "a,b", "pre-mutation snapshot");
    const tricky = Object.create({ inherited: 1 });
    let reads = 0;
    Object.defineProperty(tricky, "visible", { enumerable: true, get() { ++reads; throw token; } });
    Object.defineProperty(tricky, "hidden", { value: 1 });
    tricky[sym] = 1;
    ordinary(tricky, ["visible"]);
    tricky[10] = 1;
    tricky["01"] = 2;
    tricky[2] = 3;
    ordinary(tricky, ["2", "10", "visible", "01"]);
    equal(reads, 0, "enumeration read a value");
    ordinary(Object.create(null), []);
    equal(count([, , 5]), 1, "holes");
    equal(count("abc"), 3, "boxed string");
    equal(count(0), 0, "boxed number");
    equal(thrown(() => count(null)) instanceof TypeError, true, "null");
    equal(thrown(() => count(undefined)) instanceof TypeError, true, "undefined");

    let log = "", fault = "";
    const target = { x: 1, y: 2, [sym]: 3 };
    Object.defineProperty(target, "h", { value: 4, configurable: true });
    const proxy = new Proxy(target, {
        ownKeys() {
            log += "k";
            if (fault === "k") throw token;
            return ["y", sym, "h", "x", "absent"];
        },
        getOwnPropertyDescriptor(t, k) {
            log += k;
            if (fault === k) throw token;
            return Object.getOwnPropertyDescriptor(t, k);
        },
        get() { throw Error("proxy value read"); }
    });
    equal(count(proxy), 2, "proxy length");
    equal(log, "kyhxabsent", "trap order and symbol exclusion");
    for (const [site, expected] of [["k", "k"], ["x", "kyhx"]]) {
        log = "";
        fault = site;
        equal(thrown(() => count(proxy)), token, "proxy throw");
        equal(log, expected, "trap retry");
    }
    equal(count(row), 3, "normal return after trap");

    const box = () => { log += "r"; return Object; };
    const arg = () => { log += "a"; return row; };
    const result = { get length() {
        equal(this, result, "length receiver");
        log += "l";
        if (fault === "l") throw token;
        return token;
    } };
    function replacement(x) {
        equal(this, Object, "call receiver");
        equal(x, row, "original argument");
        log += "c";
        return result;
    }
    try {
        fault = log = "";
        Object.keys = replacement;
        equal(count(row), token, "overwritten builtin");
        equal(log, "cl", "overwritten call");
        Object.defineProperty(Object, "keys", { configurable: true, get() {
            equal(this, Object, "method getter receiver");
            log += "g";
            if (fault === "g") throw token;
            return replacement;
        } });
        log = "";
        equal(count(row), token, "warmed lookup became getter");
        equal(log, "gcl", "warmed lookup once");
        fault = "g";
        log = "";
        equal(thrown(() => count(row)), token, "warmed getter throw");
        equal(log, "g", "warmed getter retry");
        fault = log = "";
        equal(deferred(box, arg), token, "uncoerced length");
        equal(log, "rgacl", "evaluation order");
        for (const [site, expected] of [["g", "rg"], ["l", "rgacl"]]) {
            fault = site;
            log = "";
            equal(thrown(() => deferred(box, arg)), token, "accessor throw");
            equal(log, expected, "accessor retry");
        }
        fault = log = "";
        equal(thrown(() => deferred(box, () => { log += "a"; throw token; })), token, "argument throw");
        equal(log, "rga", "call skipped");
        Object.defineProperty(Object, "keys", slot);
        log = "";
        equal(deferred(box, () => { Object.keys = replacement; return arg(); }), 3, "callee fixed before arguments");
        equal(log, "ra", "single argument evaluation");
        equal(count(row), token, "next lookup sees replacement");
    } finally {
        Object.defineProperty(Object, "keys", slot);
    }
    equal(extra(row, () => { row.d = 4; }), 4, "extra argument mutation");
    equal(count(row), 4, "restored builtin");
    holder.keys = new Proxy(keys, { apply(fn, receiver, args) {
        equal(receiver, holder, "callable proxy receiver");
        equal(args[0], row, "callable proxy argument");
        return { length: 93 };
    } });
    equal(named(holder, row), 93, "callable proxy");
    holder.keys = keys;
    equal(plain(keys.bind(null), row), 4, "bound intrinsic");
    equal(keys.call(holder, row).length, 4, "borrowed call");
    equal(keys.apply(holder, [row]).length, 4, "borrowed apply");

    const frame = document.createElement("iframe");
    document.body.append(frame);
    try {
        const other = frame.contentWindow;
        equal(other.Object === Object, false, "separate realm");
        holder.keys = other.Object.keys;
        const foreign = new other.Object();
        foreign.a = 1;
        for (let i = 0; i < 64; ++i) {
            equal(plain(holder.keys, row), 4, "foreign intrinsic");
            equal(named(holder, row), 4, "foreign method");
            equal(count(foreign), 1, "foreign argument");
        }
        equal(Object.getPrototypeOf(holder.keys(row)), other.Array.prototype, "foreign result prototype");
        equal(Object.getPrototypeOf(keys(foreign)), Array.prototype, "local result prototype");
        const error = thrown(() => named(holder, null));
        equal(error instanceof other.TypeError, true, "foreign exception");
        equal(error instanceof TypeError, false, "foreign error prototype");
    } finally {
        holder.keys = keys;
        frame.remove();
    }
    equal(named(holder, row), 4, "local realm restored");
    // Changing the function object's own state can rebuild its private call cell.
    const marker = Symbol();
    try {
        Object.defineProperty(keys, marker, {value: "marker", configurable: true});
        equal(immediate(keys, specimen), 4, "changed intrinsic object");
        equal(keys(specimen).join("|"), order, "ordinary list after cell change");
    } finally {
        delete keys[marker];
    }
    equal(immediate(keys, specimen), 4, "intrinsic object restored");
    return "keys length ok";
})()
