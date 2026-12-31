// Evaluate on an empty standards-mode page in each browser. Every dimension is in CSS px.
(() => {
    "use strict";
    function add(parent, tag) {
        return parent.appendChild(document.createElement(tag));
    }
    function expect(value, wanted, label) {
        if (value !== wanted) throw new Error(label + " expected " + wanted + ", got " + value);
    }
    function size(node, width, height, label) {
        const box = node.getBoundingClientRect();
        expect(box.width, width, label + " width");
        expect(box.height, height, label + " height");
        const css = getComputedStyle(node);
        expect(css.width, width + "px", label + " computed width");
        expect(css.height, height + "px", label + " computed height");
    }
    const style = add(document.head, "style");
    const root = add(document.body, "section");
    try {
        style.textContent = "span { display:block; width:11px; height:7px }";
        const a = add(root, "div");
        const b = add(root, "div");
        a.setAttribute("data-path", "on");
        const left = add(a, "div");
        const right = add(b, "div");
        const classes = ["", "a", "b", "a b", "b a", "a b c d e", "e d c b a",
                         "a b c d e f", "f e d c b a", "a b", "a b"];
        const nodes = classes.map(name => {
            const item = add(left, "span");
            if (name) item.className = name;
            return item;
        });
        const cousin = add(right, "span");
        size(nodes[3], 11, 7, "sparse sheet");
        style.textContent += `
            .a { width:13px }
            .b { width:17px }
            .a.b { width:19px }
            .b[class="b a"] { width:23px }
            .a.b.c.d.e { width:29px }
            .a.b.c.d.e.f { width:31px }
            #selected { width:37px }
            [data-selected] { width:41px !important }
            :root div[data-path="on"] div span { height:43px }
            #branch div span { height:47px }
            a { display:block; width:11px; height:7px }
            :any-link { width:53px }
            #host::part(tile) { width:59px }
        `;
        const widths = [11, 13, 17, 19, 23, 29, 29, 31, 31, 19, 19];
        nodes.forEach((n, i) => size(n, widths[i], 43, "class " + i));
        size(cousin, 11, 7, "other branch");
        const leaf = nodes[3];
        leaf.className = "b a";
        size(leaf, 23, 43, "class order attribute selector");
        leaf.id = "selected";
        size(leaf, 37, 43, "id");
        leaf.setAttribute("data-selected", "");
        size(leaf, 41, 43, "attribute");
        leaf.removeAttribute("data-selected");
        leaf.removeAttribute("id");
        right.appendChild(leaf);
        size(leaf, 23, 7, "reparent");
        b.id = "branch";
        size(leaf, 23, 47, "ancestor id");
        size(cousin, 11, 47, "sibling");
        let deep = left;
        for (let i = 0; i < 42; i++) {
            deep = add(deep, "div");
            if (i % 2) deep.className = "inner path layer repeated";
        }
        deep.appendChild(leaf);
        size(leaf, 23, 43, "deep repeated names");
        a.removeAttribute("data-path");
        size(leaf, 23, 7, "remove ancestor attribute");
        b.appendChild(left);
        size(leaf, 23, 47, "move entire branch");
        size(nodes[4], 23, 47, "shallow sibling branch");
        const link = add(root, "a");
        link.setAttribute("href", "#target");
        size(link, 53, 7, "link state");
        link.removeAttribute("href");
        size(link, 11, 7, "absent link state");

        const host = add(root, "div");
        host.id = "host";
        const shadow = host.attachShadow({mode: "open"});
        const inner = add(shadow, "style");
        inner.textContent = "span { display:block; width:61px; height:13px }";
        const tile = add(shadow, "span");
        tile.setAttribute("part", "tile");
        size(tile, 59, 13, "shadow part");
        tile.setAttribute("part", "other");
        size(tile, 61, 13, "rename part");

        style.textContent = `
            @namespace h url("http://www.w3.org/1999/xhtml");
            @namespace s url("http://www.w3.org/2000/svg");
            h|* { outline-offset: 3px }
            s|* { outline-offset: 5px }
            :root { outline-offset: 7px }
            span { display:block; width:67px; height:17px }
        `;
        const svg = root.appendChild(document.createElementNS("http://www.w3.org/2000/svg", "svg"));
        size(leaf, 67, 17, "replace sheet");
        expect(getComputedStyle(document.documentElement).outlineOffset, "7px", "root");
        expect(getComputedStyle(leaf).outlineOffset, "3px", "HTML namespace");
        expect(getComputedStyle(svg).outlineOffset, "5px", "SVG namespace");
        return "ok";
    } finally {
        root.remove();
        style.remove();
    }
})()
