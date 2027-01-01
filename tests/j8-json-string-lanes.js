(() => {
    function equal(actual, expected) {
        if (actual !== expected) throw new Error(JSON.stringify([actual, expected]));
    }
    const tails = ['"', '\\', '\u0000', '\t', '\n', '\ud800', '\udfff', 'é', '🐦', '尾'];
    for (let length = 0; length <= 65; length++) {
        for (const tail of tails) {
            const text = 'x'.repeat(length) + tail + 'y'.repeat(32);
            const encoded = JSON.stringify({[text]: [text, 17]});
            const value = JSON.parse(encoded);
            equal(Object.keys(value)[0], text);
            equal(value[text][0], text);
            equal(value[text][1], 17);
        }
        for (let control = 0; control < 32; control++) {
            let name;
            try { JSON.parse('"' + 'a'.repeat(length) + String.fromCharCode(control) + 'z"'); }
            catch (e) { name = e.name; }
            equal(name, 'SyntaxError');
        }
    }
    return 'string lanes ok';
})()
