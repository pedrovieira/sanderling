// The same call sites can return directly or need all live frames during a callback.
(() => {
    "use strict";
    function check(ok, label) {
        if (!ok) throw Error(label);
    }
    function make(offset) {
        return function price(row, scale, fee) {
            const n = row.cost + this.bias + offset;
            return n * scale + (fee === undefined ? 0 : fee);
        };
    }
    const first = make(3), second = make(9);
    const box = { bias: 1, price: first }, data = { cost: 6 };
    const bound = first.bind(box);
    function order(row, route) {
        switch (route) {
        case 0: return box.price(row, 2);
        case 1: return second.call(box, row, 2, 3);
        case 2: return bound(row, 2, 3);
        default: return box.price(...[row, 2, 3, 4]);
        }
    }
    let cleanups = 0;
    function nested(n, row, route) {
        try {
            if (n) return nested(n - 1, row, route) + 1;
            return order(row, route);
        } finally {
            ++cleanups;
        }
    }
    const expected = [20, 35, 23, 23];
    for (let i = 0; i < 32768; ++i) {
        check(nested(i & 3, data, i & 3) === expected[i & 3] + (i & 3), "initial call");
    }

    const token = {}, marker = Symbol();
    let reads = 0, fail = false;
    const item = { get cost() {
        ++reads;
        // Replace the method and rebuild its call cell while the old closure runs.
        box.price = second;
        Object.defineProperty(first, marker, { value: reads, configurable: true });
        const prices = [1, 2].map(n => order(data, 0) + n);
        check(prices[0] === 33 && prices[1] === 34, "native reentry");
        if (typeof globalThis.gc === "function") globalThis.gc();
        if (fail) throw token;
        return 6;
    } };
    for (let i = 0; i < 8; ++i) {
        const depth = i < 4 ? 7 : 97, before = cleanups;
        box.price = first;
        fail = true;
        let caught;
        try { nested(depth, item, i & 3); } catch (e) { caught = e; }
        check(caught === token && cleanups - before === depth + 1, "throw through callers");
        box.price = first;
        fail = false;
        check(nested(depth, item, i & 3) === expected[i & 3] + depth, "preserve arguments and callee");
        check(cleanups - before === 2 * (depth + 1), "return through callers");
        check(order(data, 0) === 32, "replacement visible after return");
    }
    check(reads === 16 && first[marker] === 16, "getter count");
    box.price = function () { return this.bias + arguments.length; };
    check(order(data, 0) === 3 && order(data, 3) === 5, "argument header fallback");
    box.price = first;
    check(order(data, 0) === 20, "restored closure");
    return "lazy frames ok";
})()
