(stage => {
    "use strict";
    document.documentElement.style.cssText = "background:white;scroll-behavior:auto;scrollbar-width:none";
    document.body.style.cssText = "margin:0;background:white;overflow-anchor:none";
    function add(parent, name, style) {
        const node = document.createElement("div");
        node.id = name;
        node.style.cssText = style;
        parent.appendChild(node);
        return node;
    }
    const paper = add(document.body, "paper", "position:relative;width:100%;height:1800px;background:white");
    const field = add(paper, "field", "position:absolute;inset:0 0 auto;height:690px;background:black");
    const cut = add(paper, "cut", "position:absolute;left:0;top:600px;width:100%;height:450px;background:red");
    const overlap = add(paper, "overlap", "position:absolute;left:31px;top:100px;width:420px;height:250px;background:white");
    const scroller = add(paper, "scroller", "position:absolute;left:75%;top:440px;width:190px;height:200px;overflow:auto;scrollbar-width:none;background:blue");
    const inside = add(scroller, "inside", "position:relative;width:150px;height:465px;background:linear-gradient(white,black)");
    const badge = add(document.body, "badge", "position:fixed;left:0;top:0;width:24px;height:24px;background:#00ff00");
    const nodes = [paper,field,cut,overlap,scroller,inside,badge];

    function measure() {
        return nodes.map(node => {
            const r = node.getBoundingClientRect(), s = getComputedStyle(node);
            return [node.id, [r.left,r.top,r.width,r.height], s.backgroundColor, s.opacity,
                s.borderRadius,s.transform,s.overflow,node.scrollLeft,node.scrollTop];
        });
    }

    const initial = measure();
    if (stage !== "initial") {
        overlap.style.cssText += ";border-radius:48px;transform:translate(20.5px,16.25px) rotate(3deg);background:rgba(64,128,192,.66)";
        cut.style.cssText += ";left:18.25px;width:calc(100% - 37.75px);transform:translateY(24.5px)";
        field.style.cssText += ";background:#0000ff";
        badge.style.background = "#ff0000";
        measure();
    }
    if (stage === "scrolled" || stage === "restored") {
        window.scrollTo(0,165);
        scroller.scrollTop = 86;
        overlap.style.opacity = ".42";
        badge.style.background = "#0000ff";
        measure();
    }
    if (stage === "restored") {
        window.scrollTo(0,0);
        scroller.scrollTop = 0;
        field.style.background = "black";
        cut.style.left = "0px";
        cut.style.width = "100%";
        cut.style.transform = "none";
        overlap.style.borderRadius = "0px";
        overlap.style.transform = "none";
        overlap.style.opacity = "1";
        overlap.style.background = "white";
        badge.style.background = "#00ff00";
    }
    return {stage,initial,now:measure(), scroll:[scrollX,scrollY], viewport:[innerWidth,innerHeight]};
})
