(() => {
    "use strict";
    function box(parent, id, style) {
        const child = document.createElement("div");
        child.id = id;
        child.style.cssText = style;
        parent.appendChild(child);
        return child;
    }
    const host = box(document.body, "stack", "position:fixed;left:32px;top:24px;width:200px;height:160px;z-index:99");
    const branch = box(host, "branch", "position:relative;width:100px;height:80px");
    const leaf = box(branch, "leaf", "position:absolute;inset:0;background:red;z-index:3");
    const cover = box(host, "cover", "position:absolute;left:0;top:0;width:60px;height:60px;background:blue;z-index:2");
    const fixed = box(branch, "fixed", "position:fixed;left:115px;top:93px;width:18px;height:16px;background:green");
    const rows = [];
    function read(name, expected) {
        const hit = document.elementFromPoint(50, 40);
        if (hit !== expected) throw new Error(name + " hit " + (hit && hit.id));
        const bounds = element => {
            const r = element.getBoundingClientRect();
            return [r.left, r.top, r.width, r.height];
        };
        rows.push([name, hit.id, bounds(branch), bounds(leaf), bounds(fixed)]);
        if (document.elementFromPoint(50, 40) !== expected) throw new Error(name + " changed after bounds");
    }
    // The leaf outranks the cover until its parent creates a stacking context.
    read("initial", leaf);
    for (const [property, value] of [
        ["zIndex", "0"], ["opacity", "0.75"], ["isolation", "isolate"],
        ["transform", "translateX(8px)"], ["perspective", "350px"],
    ]) {
        branch.style[property] = value;
        read(property, cover);
        branch.style[property] = "";
        read("clear " + property, leaf);
    }
    branch.style.transform = "translateX(120px)";
    read("moved", cover);
    host.style.left = "35px";
    read("ancestor moved", cover);
    branch.style.transform = "";
    read("restored", leaf);
    branch.style.display = "none";
    read("hidden", cover);
    branch.style.display = "";
    read("recreated", leaf);
    branch.remove();
    read("detached", cover);
    host.appendChild(branch);
    read("reattached", leaf);
    return JSON.stringify({ result: "stacking mutations ok", rows });
})()
