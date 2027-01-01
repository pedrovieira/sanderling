(stage => {
    "use strict";
    const cases = [
        ["word", ["ab12CD"], ""],
        ["break-all", ["ab12CD"], "word-break:break-all"],
        ["anywhere", ["ab12CD"], "line-break:anywhere"],
        ["space", ["ab cd"], ""],
        ["double-space", ["ab  cd"], ""],
        ["across-spans", ["a ", " b"], ""],
        ["preserved", ["a  ", " b "], "white-space:pre-wrap"],
        ["tab", ["a\tb"], "tab-size:2;white-space:pre-wrap"],
        ["newline", ["a\nb"], "white-space:pre"],
        ["upper", ["ab", "c9"], "text-transform:uppercase"],
        ["capital", ["one ", "two"], "text-transform:capitalize"],
        ["mixed-bidi", ["ab ", "\u05d0\u05d112"], "direction:rtl"],
        ["combining", ["e\u0301", "a\ud83d\ude42"], ""],
        ["punctuation", ["12.50", " A-B"], "line-break:strict"],
        ["break-spaces", ["   ", "  "], "white-space:break-spaces"],
        ["no-wrap", ["ab cd"], "white-space:nowrap"],
    ];
    const host = document.createElement("div");
    host.style.cssText = "position:absolute;left:12px;top:12px;width:780px;height:560px;background:#f4f5f7;color:#17202d";
    document.body.appendChild(host);
    const rows = [];
    for (let i = 0; i < cases.length; i++) {
        const [name, parts, style] = cases[i];
        const cell = document.createElement("div");
        cell.style.cssText = "position:absolute;font:16px/20px monospace;font-kerning:none;width:3.25ch;border:0;" +
            "left:" + (14 + 180 * (i % 4)) + "px;top:" + (9 + 125 * Math.floor(i / 4)) + "px;" + style;
        host.appendChild(cell);
        const spans = parts.map(part => {
            const span = document.createElement("span");
            span.textContent = part;
            cell.appendChild(span);
            return span;
        });
        // Force the initial geometry before changing the node or cascading style.
        const initial = cell.getBoundingClientRect().height / 20;
        if (stage !== "initial") {
            spans[0].firstChild.appendData(i % 2 === 0 ? "Z9" : "  y");
            if (spans.length > 1) cell.insertBefore(spans[1], spans[0]);
            cell.style.width = "5.25ch";
            cell.getBoundingClientRect();
        }
        if (stage === "restyled") {
            cell.style.width = "2.25ch";
            cell.style.textTransform = i % 2 === 0 ? "uppercase" : "none";
            cell.style.whiteSpace = i % 3 === 0 ? "pre-wrap" : "normal";
            cell.style.wordBreak = i % 2 === 0 ? "break-all" : "normal";
            cell.style.direction = i % 3 === 0 ? "rtl" : "ltr";
        }
        function rectangle(r) { return [r.x, r.y, r.width, r.height]; }
        const fragments = [];
        for (const span of spans) {
            const node = span.firstChild;
            const units = [];
            const range = document.createRange();
            for (let index = 0; index < node.length; index++) {
                range.setStart(node, index);
                range.setEnd(node, index + 1);
                const rects = range.getClientRects();
                const boxes = [];
                for (let j = 0; j < rects.length; j++) boxes.push(rectangle(rects[j]));
                units.push([index, rectangle(range.getBoundingClientRect()), boxes]);
            }
            range.selectNodeContents(span);
            const selected = getSelection();
            selected.removeAllRanges();
            selected.addRange(range);
            const text = selected.toString();
            selected.removeAllRanges();
            fragments.push([node.data, text, rectangle(span.getBoundingClientRect()), units]);
        }
        const css = getComputedStyle(cell);
        rows.push({name, initial, box:rectangle(cell.getBoundingClientRect()),
            css:[css.whiteSpace, css.wordBreak, css.lineBreak, css.textTransform, css.direction],
            fragments});
    }
    return {stage, rows};
})
