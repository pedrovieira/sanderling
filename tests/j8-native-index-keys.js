(() => {
    function equal(actual, expected) {
        if (actual !== expected) throw new Error(String(actual) + " differs from " + String(expected));
    }

    const proto = {get 1() { return this.suffix; }};
    const source = Object.assign(Object.create(proto), {0: "a", 2: "c", length: 4, suffix: "b"});
    const gets = [];
    const observed = new Proxy(source, {
        get(target, key, receiver) {
            if (typeof key === "string") gets.push(key);
            return Reflect.get(target, key, receiver);
        }
    });
    equal(Array.from(observed).join("|"), "a|b|c|");
    equal(gets.join(","), "length,0,1,suffix,2,3");

    const target = {1: "a", length: 3};
    Array.prototype.copyWithin.call(target, 1, 0, 2);
    equal(Object.prototype.hasOwnProperty.call(target, 1), false);
    equal(target[2], "a");

    const writes = [];
    function Container(length) {
        equal(length, 4);
        return new Proxy({}, {
            defineProperty(object, key, descriptor) {
                writes.push(key);
                return Reflect.defineProperty(object, key, descriptor);
            }
        });
    }
    const result = Array.from.call(Container, source);
    equal(writes.join(","), "0,1,2,3,length");
    equal(result[1], "b");

    const far = {length: 4294967298, 4294967296: "large"};
    equal(Array.prototype.at.call(far, -2), "large");
    const fixed = Object.defineProperty({length: 2}, "1", {value: "fixed"});
    let error;
    try { Array.prototype.pop.call(fixed); } catch (caught) { error = caught; }
    equal(error instanceof TypeError, true);
    equal(fixed[1], "fixed");
    return "index keys ok";
})()
