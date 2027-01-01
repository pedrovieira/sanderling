(() => {
    function build(size) {
        const names = Array.from({length: size}, (_, i) => 'v' + i);
        const setup = names.map((name, i) => 'let ' + name + '=x+' + i + ';').join('');
        const body = setup + 'if (x & 1) v0 += ' + names[size - 1] + '; else v1 -= v0;' +
            'for (const delta of [3,4]) v2 += delta;' +
            'for (const key in {a:1,b:2}) if (key === "a") v0++;' +
            'return ' + names.join('+') + ';';
        return new Function('x', body);
    }
    for (const n of [3, 29, 61, 62, 63, 64, 65, 125, 128, 129]) {
        const f = build(n);
        for (let i = 0; i < 900; i++) {
            const expected = n * i + n * (n - 1) / 2 + 8 + ((i & 1) ? i + n - 1 : -i);
            if (f(i) !== expected) throw new Error('registers ' + n + ' iteration ' + i);
        }
    }
    return 'register masks ok';
})()
