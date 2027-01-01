(() => {
    function check(actual, expected) {
        if (actual !== expected) throw new Error(String(actual) + ' != ' + String(expected));
    }
    function make(offset) {
        return function apply(x) { return this.base + offset + x; };
    }
    const receivers = [
        {base: 2, apply: make(1)},
        {base: 19, apply: make(-2)}
    ];
    function callAt(depth, x) {
        const receiver = receivers[depth % 2];
        const adjusted = receiver.apply(x);
        if (depth === 0) return adjusted;
        if (depth === 3 && x < 0) throw adjusted;
        return callAt(depth - 1, adjusted);
    }
    for (let i = 0; i < 400; i++) {
        check(callAt(6, i), i + 63);
        const fn = receivers[0].apply;
        check(fn.call(receivers[1], i), i + 20);
    }
    let caught;
    try { callAt(3, -20); } catch (e) { caught = e; }
    check(caught, -3);
    receivers[0].apply = make(5);
    check(callAt(2, 4), 35);
    return 'nested dispatch ok';
})()
