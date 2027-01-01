(() => {
    const functions = Array.from({length: 48}, (_, n) => Function("helper", "end",
        "let sum = 0; for (let i = 0; i < end; i++) sum += helper(i) + " + n + "; return sum;"));
    const identity = x => x;
    const twice = x => x * 2;
    for (let round = 0; round < 12; round++) {
        for (let n = 0; n < functions.length; n++) {
            const scale = (n + round) % 3 === 0 ? 2 : 1;
            const count = 80 + n;
            const sum = functions[n](scale === 1 ? identity : twice, count);
            if (sum !== scale * count * (count - 1) / 2 + n * count) return "bad sum";
        }
    }
    const marker = {};
    for (const body of functions) {
        let calls = 0;
        try {
            body(i => { calls++; if (i === 9) throw marker; return i; }, 20);
            return "missing throw";
        } catch (error) {
            if (error !== marker || calls !== 10) return "bad throw";
        }
    }
    return "compile queue ok";
})()
