(() => {
    function check(value, expected) {
        if (!Object.is(value, expected)) throw new Error(String(value) + ' != ' + String(expected));
    }
    function total(first = 4, ...tail) {
        return [this.base, first, arguments.length, tail.reduce((sum, x) => sum + x, 0)].join('/');
    }
    const receiver = {base: 7, total};
    const bound = total.bind(receiver, 8);
    const trace = [];
    const wrapped = new Proxy(total, {
        apply(target, self, args) {
            trace.push(args.length);
            return Reflect.apply(target, self, args);
        }
    });
    class Reading {
        constructor(...args) { this.answer = total.apply(receiver, args); }
    }
    for (let i = 0; i < 48; i++) {
        check(receiver.total(), '7/4/0/0');
        check(receiver.total(undefined, 2, 3), '7/4/3/5');
        check(bound(1, 5), '7/8/3/6');
        check(wrapped.call(receiver, 3, 6), '7/3/2/6');
        check(new Reading(9).answer, '7/9/1/0');
    }
    check(trace.length, 48);
    check(trace.every(n => n === 2), true);
    return 'call arguments ok';
})()
