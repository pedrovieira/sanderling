// Load the exact same source on several HTTP navigation paths.
(function () {
    "use strict";
    const visit = Number(location.pathname.slice(-1));
    const sentinel = { visit };
    function equal(value, expected, label) {
        if (!Object.is(value, expected))
            throw Error(label + " on visit " + visit + " got " + String(value) + ", expected " + String(expected));
    }
    function thrown(action) {
        try { action(); } catch (e) { return e; }
        throw Error("missing exception");
    }
    function make37(add) {
        return function step37(x, y) { return x + y + add; };
    }
    const step = make37(visit);
    let reenter37;
    const row = {
        offset: visit + 3,
        read(x, y) {
            if (x === -100) return reenter37(this, x, y);
            return this.offset + x + y;
        }
    };
    const read = row.read;
    function plain37(fn, x, y) { return fn(x, y); }
    function named37(obj, x, y) { return obj.read(x, y); }
    function zero37(x) { return x + 7; }
    // Positions 0, 2 and 15 target scripts. Position 16 exceeds the mask.
    // A native parameter occupies all other call positions.
    function sparse37(fn, obj, abs, x) {
        x = fn(x, 1);
        x = abs(x);
        x = obj.read(x, 2);
        x = abs(x); x = abs(x); x = abs(x); x = abs(x);
        x = abs(x); x = abs(x); x = abs(x); x = abs(x);
        x = abs(x); x = abs(x); x = abs(x); x = abs(x);
        x = fn(x, 4);
        x = obj.read(x, 8);
        return x;
    }
    window.warm37 = function warm37(n) {
        let sum = 0;
        for (let i = 0; i < n; ++i) {
            const x = i & 7;
            sum += plain37(step, x, 2);
            sum += named37(row, x, 4);
            sum += zero37(x);
            sum += sparse37(step, row, Math.abs, x);
        }
        // Each group of eight cases covers x = 0 through 7.
        equal(sum, n * (51 + 6 * visit), "warm");
        return sum;
    };
    function deep37(n, fn) {
        return n ? 1 + deep37(n - 1, fn) : plain37(fn, 2, 3);
    }
    const ring = new Array(4096);
    window.pressure37 = function pressure37(count) {
        for (let i = 0; i < count; ++i)
            ring[i & 4095] = { value: i, pair: [i, visit], owner: row };
        equal(ring[(count - 1) & 4095].owner, row, "retained owner");
        return ring[(count - 1) & 4095].value;
    };
    window.cases37 = function cases37() {
        equal(plain37(make37(100), 7, 9), 116, "different closure");
        equal(plain37(step, 7, 9), 16 + visit, "restored closure");
        equal(plain37(function (x, y, missing) {
            return this === undefined && x === 5 && y === 8 && missing === undefined;
        }, 5, 8), true, "strict this and missing argument");
        equal(plain37(function () { return arguments.length; }, 3, 7), 2, "arguments");
        equal(plain37(read.bind({offset: 9}), 2, 5), 16, "bound receiver");
        equal(plain37(Object.is, -0, 0), false, "native");
        equal(plain37(Object.is, NaN, NaN), true, "NaN");
        const proxy = new Proxy(step, {apply(target, receiver, args) {
            equal(receiver, undefined, "proxy receiver");
            return args[0] * args[1];
        }});
        equal(plain37(proxy, 3, 7), 21, "proxy");
        equal(thrown(() => plain37(null, 1, 2)) instanceof TypeError, true, "non-callable");
        equal(thrown(() => plain37(class C {}, 1, 2)) instanceof TypeError, true, "class");
        let retained = sentinel, exits = 0, effects = 0;
        function fail37() { ++effects; throw sentinel; }
        equal(thrown(() => {
            try { retained = deep37(128, fail37); } finally { ++exits; }
        }), sentinel, "deep throw");
        equal(retained, sentinel, "failed assignment");
        equal(effects, 1, "throw count");
        equal(exits, 1, "finally");
        equal(deep37(128, step), 133 + visit, "deep recovery");

        // Re-enter the same outer frame with a changed target and enough
        // calls to let a pending optimized tier install while it is active.
        const nested = make37(50);
        let calls = 0;
        reenter37 = function reenter(receiver, x, y) {
            ++calls;
            equal(receiver, row, "outer receiver");
            row.read = nested;
            for (let i = 0; i < 8192; ++i)
                equal(named37(row, i, 5), i + 55, "nested receiver");
            window.pressure37(65536);
            equal(plain37(step, x, y), x + y + visit, "outer values");
            throw sentinel;
        };
        equal(thrown(() => named37(row, -100, 4)), sentinel, "reentry throw");
        equal(calls, 1, "reentry count");
        equal(named37(row, 1, 2), 53, "replacement");
        let gets = 0;
        Object.defineProperty(row, "read", {configurable: true, get() {
            if (++gets === 2) throw sentinel;
            return read;
        }});
        equal(named37(row, 1, 2), visit + 6, "getter");
        equal(thrown(() => named37(row, 1, 2)), sentinel, "getter throw");
        equal(gets, 2, "getter count");
        Object.defineProperty(row, "read", {configurable: true, writable: true, value: read});
        row.offset += 11;
        equal(sparse37(step, row, Math.abs, 9), 52 + 4 * visit, "mutated sparse");
        row.offset -= 11;
        equal(named37(row, 4, 8), visit + 15, "restored method");
        return "portable calls ok";
    };
    window.realm37 = function realm37() {
        const frame = document.createElement("iframe");
        document.body.append(frame);
        try {
            const other = frame.contentWindow;
            equal(other.Object === Object, false, "separate realm");
            const foreign = other.Function("x", "y", '"use strict"; if (x < 0) throw new TypeError("foreign"); return {receiver:this, sum:x+y};');
            row.read = foreign;
            for (let i = 0; i < 512; ++i) {
                const named = named37(row, i, 3);
                const plain = plain37(foreign, i, 5);
                equal(Object.getPrototypeOf(named), other.Object.prototype, "named realm");
                equal(Object.getPrototypeOf(plain), other.Object.prototype, "plain realm");
                equal(named.receiver, row, "foreign receiver");
                equal(plain.receiver, undefined, "foreign plain receiver");
                equal(named.sum + plain.sum, 2 * i + 8, "foreign arguments");
            }
            const error = thrown(() => named37(row, -1, 2));
            equal(error instanceof other.TypeError, true, "foreign throw");
            equal(error instanceof TypeError, false, "foreign prototype");
        } finally {
            row.read = read;
            frame.remove();
        }
        equal(named37(row, 1, 2), visit + 6, "after frame removal");
        return "realms ok";
    };
    document.title = "portable " + visit;
}());
