// Exercise the same branch and property sites before and after the getter throws.
(() => {
    "use strict";
    function check(ok, label) {
        if (!ok) throw new Error(label);
    }

    const marker = {}, row = { value: 5 }, log = [];
    function add(x, amount) {
        const y = x + amount;
        return y < 0 ? -y : y;
    }
    function visit(item, positive) {
        const offset = positive ? 3 : -8;
        let value = marker;
        try {
            value = item.value + offset;
            return Math.abs(value);
        } catch (error) {
            check(value === marker, "throw assigned the result");
            if (error !== marker) throw error;
            log.push("catch");
            return 17;
        } finally {
            if (item !== row) log.push("finally");
        }
    }
    let fail = false;
    const changing = {
        get value() {
            log.push("get");
            const nested = visit(row, true);
            if (fail) throw marker;
            return add(nested, 1);
        }
    };
    for (const n of [8, 256, 8192]) {
        for (let i = 0; i < n; ++i) {
            check(visit(row, i & 1) === (i & 1 ? 8 : 3), "branch or native return");
        }
        fail = true;
        check(visit(changing, true) === 17, "catch target");
        fail = false;
        check(visit(changing, false) === 1, "return after throw");
        check(log.join(",") === "get,catch,finally,get,finally", "duplicated continuation");
        log.length = 0;
    }

    function* sequence() {
        let total = 1;
        try {
            for (let i = 0; i < 5; ++i) {
                if (i === 2) continue;
                total += yield (i & 1 ? -i : i);
            }
        } finally {
            log.push(total);
        }
    }
    const task = sequence();
    check(task.next().value === 0 && task.next(2).value === -1, "first resume");
    check(task.next(4).value === -3 && task.next(8).value === 4, "resume past continue");
    check(task.next(16).done && log.join() === "31", "generator finally");
    return "cursor ok";
})()
