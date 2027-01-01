(() => {
    function equal(actual, expected) {
        if (actual !== expected) throw new Error(String(actual) + " differs from " + String(expected));
    }
    const owns = (object, key) => Object.prototype.hasOwnProperty.call(object, key);
    const inherited = {
        get inheritedValue() { return this.marker; },
        set inheritedValue(value) { this.marker = value; }
    };
    const keys = ["", "q", "a".repeat(17), "b".repeat(33), "é", "😄", "1a", "__proto__"];
    for (let attempt = 0; attempt < 32; attempt++) {
        const object = Object.create(inherited);
        for (const [i, key] of keys.entries()) {
            Object.defineProperty(object, key, {value: i, configurable: true, enumerable: true});
        }
        object.inheritedValue = 12;
        equal(object.inheritedValue, 12);
        equal(owns(object, "inheritedValue"), false);
        for (const [i, key] of keys.entries()) equal(object[key], i);
        equal(owns(object, "z"), false);
        equal(owns(object, "x".repeat(17)), false);
        equal(owns(object, "never read before"), false);
        delete object[keys[2]];
        Object.defineProperty(object, keys[2], {get() { return this.marker + 4; }});
        Object.freeze(object);
        equal(object[keys[2]], 16);
        equal(Object.getOwnPropertyDescriptor(object, "").value, 0);
    }
    const wide = Object.create(null);
    for (let i = 0; i < 150; i++) wide["item" + i] = i;
    for (let i = 0; i < 150; i += 2) delete wide["item" + i];
    Object.seal(wide);
    for (let i = 0; i < 150; i++) equal(wide["item" + i], i % 2 ? i : undefined);
    equal(Object.keys(wide).length, 75);
    return "shape lengths ok";
})()
