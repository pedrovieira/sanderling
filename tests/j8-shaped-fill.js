(() => {
    function equal(actual, expected) {
        if (actual !== expected) throw new Error(String(actual) + " differs from " + String(expected));
    }

    for (const count of [0, 1, 4, 5, 8, 9, 16, 31, 64, 129, 256, 257, 1029]) {
        const values = {};
        for (let i = 0; i < count; i++) values["p" + i] = {i};
        const text = JSON.stringify(values);
        for (let repetition = 0; repetition < 3; repetition++) {
            const parsed = JSON.parse(text);
            for (const copy of [Object.assign({}, parsed), {...parsed}]) {
                equal(Object.keys(copy).length, count);
                equal(JSON.stringify(copy), text);
                for (let i = 0; i < count; i++) equal(copy["p" + i], parsed["p" + i]);
                copy.extra = repetition;
                equal(copy.extra, repetition);
                equal(parsed.extra, undefined);
            }
        }
    }

    const events = [];
    const source = {a: 1, b: 2, c: 3, d: 4, e: 5, get f() { events.push("read"); delete this.g; return 6; }, g: 7};
    const target = Object.create({set f(value) { events.push(value); }});
    Object.assign(target, source);
    equal(events.join(","), "read,6");
    equal("g" in target, false);
    equal(target.f, undefined);
    const copy = {...source};
    equal(copy.f, 6);
    equal(Object.getOwnPropertyDescriptor(copy, "f").writable, true);
    return "shaped fill ok";
})()
