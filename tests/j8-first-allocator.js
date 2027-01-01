(() => {
    function check(value, message) {
        if (!value) throw new Error(message);
    }
    function mix(x, y, shift) {
        const a = Math.imul(x, 1234567);
        const b = Math.imul(y, -76543);
        return ((a + b) ^ (x << shift)) | 0;
    }
    function divide(x, y) {
        return [(x / y) | 0, (x % y) | 0];
    }
    function pressure(a, b, c, d, e, f, g, h, i, j, k, l, m, n, o, p) {
        const first = a * p + b * o + c * n + d * m;
        const last = e * l + f * k + g * j + h * i;
        return first + last;
    }
    function select(values, swap) {
        let a = values[0], b = values[1], c = values[2], d = values[3];
        for (let i = 0; i < 9; i++) {
            if ((i + swap) & 1) [a,b,c,d] = [b,c,d,a];
            else [a,b,c,d] = [d,a,b,c];
        }
        return [a,b,c,d];
    }
    function preserve(value, callback) {
        try { callback(); } catch (caught) { if (caught !== value) throw caught; }
        return value;
    }
    const native = Math.sqrt;
    let sentinel = {};
    for (let i = 0; i < 4096; i++) {
        const x = (Math.imul(i, 0x9e3779b9) ^ (-1 << (i & 15))) | 0;
        const y = ((i * 19) % 65521 - 32760) || -1;
        const shift = i & 31;
        const bx = BigInt(x), by = BigInt(y);
        const expected = Number(BigInt.asIntN(32, (bx * 1234567n - by * 76543n) ^ (bx << BigInt(shift))));
        check(mix(x, y, shift) === expected, "integer ties and shifts");
        const qr = divide(x, y);
        check(qr[0] === Number(BigInt.asIntN(32, bx / by)) && qr[1] === Number(bx % by), "fixed-register division");
        const base = i / 8;
        const values = Array.from({length:16}, (_, k) => base + k);
        let sum = 0;
        for (let k = 0; k < 8; k++) sum += values[k] * values[15-k];
        check(pressure(...values) === sum, "floating arguments across calls");
        const shifted = select(values, i);
        const result = i & 1 ? [1,2,3,0] : [3,0,1,2];
        for (let k = 0; k < 4; k++) check(shifted[k] === values[result[k]], "branch values");
        if ((i & 63) === 0) {
            check(Object.is(native(-0), -0) && Number.isNaN(native(-1)), "floating corner cases");
            check(preserve(sentinel, () => { throw sentinel; }) === sentinel, "throw across a call");
        }
    }
    return "register allocation ok";
})()
