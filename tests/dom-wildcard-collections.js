(() => {
    const html = "http://www.w3.org/1999/xhtml";
    const svg = "http://www.w3.org/2000/svg";
    function check(value, message) {
        if (!value) throw new Error(message);
    }
    function compare(collection, expected, label) {
        const length = expected.length;
        check(collection.length === length, label + " length");
        for (const i of [length - 1, 0, Math.floor(length / 2), 1, 0, length - 1]) {
            if (i >= 0 && i < length) {
                check(collection[i] === expected[i] && collection.item(i) === expected[i], label + " jump " + i);
            }
        }
        for (let i = 0; i < length; i++) check(collection[i] === expected[i], label + " forward " + i);
        for (let i = length - 1; i >= 0; i--) check(collection.item(i) === expected[i], label + " reverse " + i);
        check(collection[length] === undefined && collection.item(length) === null, label + " past end");
    }
    const root = document.createElement("section");
    const a = document.createElement("div");
    const b = document.createElement("span");
    const drawing = document.createElementNS(svg, "svg");
    const path = document.createElementNS(svg, "path");
    a.id = "match";
    b.setAttribute("name", "match");
    const all = root.getElementsByTagName("*");
    const universal = root.getElementsByTagNameNS("*", "*");
    const onlyHTML = root.getElementsByTagNameNS(html, "*");
    const onlySVG = root.getElementsByTagNameNS(svg, "*");
    function state(elements, label) {
        compare(all, elements, label + " tags");
        compare(universal, elements, label + " namespaces");
        compare(onlyHTML, elements.filter(e => e.namespaceURI === html), label + " HTML");
        compare(onlySVG, elements.filter(e => e.namespaceURI === svg), label + " SVG");
    }
    state([], "detached");
    root.appendChild(a);
    root.appendChild(document.createTextNode("outside"));
    a.appendChild(document.createComment("skip"));
    a.appendChild(drawing);
    drawing.appendChild(path);
    root.appendChild(b);
    state([a, drawing, path, b], "mixed");
    check(all.namedItem("match") === a, "named order");
    a.removeAttribute("id");
    check(all.namedItem("match") === b, "live name");
    document.body.appendChild(root);
    root.insertBefore(b, a);
    b.appendChild(path);
    state([b, path, a, drawing], "moved");
    a.removeChild(drawing);
    state([b, path, a], "removed");
    const host = document.createElement("div");
    const shadow = host.attachShadow({mode: "open"});
    shadow.appendChild(document.createElement("strong"));
    b.appendChild(host);
    state([b, path, host, a], "shadow boundary");
    const block = document.createElement("article");
    const expected = [block];
    const fragment = document.createDocumentFragment();
    for (let i = 0; i < 48; ++i) {
        const item = document.createElement("p");
        const nested = document.createElement("i");
        fragment.appendChild(item);
        item.appendChild(nested);
        expected.push(item, nested);
    }
    block.appendChild(fragment);
    root.insertBefore(block, b);
    state(expected.concat([b, path, host, a]), "random indexing");
    const second = document.implementation.createHTMLDocument("other");
    second.adoptNode(block);
    second.body.appendChild(block);
    state([b, path, host, a], "adoption");
    compare(block.getElementsByTagName("*"), expected.slice(1), "adopted subtree");
    root.remove();
    state([b, path, host, a], "detached again");

    const xml = new DOMParser().parseFromString(
        '<r xmlns="urn:one" xmlns:k="urn:two"><n/><k:n><z xmlns=""/></k:n></r>', "application/xml");
    const r = xml.documentElement;
    const first = r.firstElementChild;
    const secondN = r.lastElementChild;
    const z = secondN.firstElementChild;
    const xmlTags = xml.getElementsByTagName("*");
    const xmlNS = xml.getElementsByTagNameNS("*", "*");
    compare(xmlTags, [r, first, secondN, z], "XML document");
    compare(xmlNS, [r, first, secondN, z], "XML namespaces");
    compare(r.getElementsByTagName("*"), [first, secondN, z], "XML element");
    compare(r.getElementsByTagNameNS("urn:two", "*"), [secondN], "one namespace");
    compare(r.getElementsByTagNameNS(null, "*"), [z], "empty namespace");
    compare(r.getElementsByTagNameNS("*", "n"), [first, secondN], "one local name");
    r.insertBefore(secondN, first);
    compare(xmlTags, [r, secondN, z, first], "XML reorder");
    r.removeChild(secondN);
    compare(xmlNS, [r, first], "XML removal");
    return "wildcard collections ok";
})()
