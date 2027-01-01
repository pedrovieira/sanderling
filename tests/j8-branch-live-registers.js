(() => {
    function transform(record, pairs, step) {
        let sum = 3;
        for (const key in record) {
            if (key === "skip") continue;
            for (const [x, y] of pairs) {
                const before = sum;
                if (x === 2 && step === undefined) {
                    sum = before - y;
                } else {
                    const adjusted = step === undefined ? x : step(x);
                    sum = before + record[key] * adjusted + y;
                }
            }
        }
        return sum;
    }
    const record = Object.assign(Object.create({extra: 3}), {a: 1, skip: 14, b: 2});
    const pairs = [[1, 2], [2, 3], [3, 4]];
    for (let i = 0; i < 500; i++) {
        if (transform(record, pairs) !== 36 || transform(record, pairs, x => x + 1) !== 84) {
            throw new Error("branch or iterator lost a live value");
        }
    }
    return "branch liveness ok";
})()
