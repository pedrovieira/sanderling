(() => {
  const body = document.body;
  const box = document.createElement("div");
  const nodes = Array.from({length: 96}, () => document.createElement("span"));
  const marker = {};
  const throws = {
    toString() {
      if (document.body !== body) throw new Error("body changed");
      document.createElement("b").append("nested");
      throw marker;
    }
  };
  for (let round = 0; round < 8; round++) {
    // Converting the last argument reenters script with duplicate node roots live.
    try {
      box.append(...nodes, nodes[0], throws);
      return "missing exception";
    } catch (e) {
      if (e !== marker || box.firstChild) return "unexpected conversion";
    }
    // Conversion to a fragment moves the roots out of the argument vector in order.
    box.append(...nodes, nodes[0], "tail");
    if (box.childNodes.length !== 97 || box.lastChild.data !== "tail") return "count";
    for (let i = 0; i < nodes.length; i++) {
      if (box.childNodes[i] !== nodes[(i + 1) % nodes.length]) return "identity";
    }
    box.replaceChildren();
    nodes.reverse();
  }
  return "dom roots ok";
})()
