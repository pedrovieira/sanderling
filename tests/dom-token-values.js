(() => {
  const root = document.createElement("section");
  document.body.appendChild(root);
  root.innerHTML = '<a class="focus" rel="alternate" part="badge">one</a>';
  const link = root.firstElementChild;
  const live = root.getElementsByClassName("focus");
  const states = [
    ["", []], [" \t\n\f\r", []], ["focus", ["focus"]],
    ["  focus\tfocus\t", ["focus"]], ["a\tB\na\f雪\rB", ["a", "B", "雪"]],
    ["a\u00a0b", ["a\u00a0b"]], ["\u000b", ["\u000b"]], ["undo-🦆", ["undo-🦆"]]
  ];
  const ordered = (list, expected) =>
    list.length === expected.length && expected.every((item, i) => list.item(i) === item && list.contains(item));
  for (const [attr, tokens] of [["class", link.classList], ["rel", link.relList], ["part", link.part]]) {
    const attrNode = link.getAttributeNode(attr);
    for (const [raw, expected] of states) {
      link.setAttribute(attr, raw);
      if (!ordered(tokens, expected) || attrNode.value !== raw || link.getAttribute(attr) !== raw)
        return "serialization " + attr + " " + raw;
      if (attr === "class" && (live.length !== Number(expected.includes("focus")) ||
          link.matches(".focus") !== expected.includes("focus"))) return "selector " + raw;
    }
    tokens.value = "red red\tblue";
    tokens.remove("blue");
    if (!ordered(tokens, ["red"]) || attrNode.value !== "red") return "normalized single " + attr;
    tokens.replace("red", "green");
    tokens.add("other");
    if (!ordered(tokens, ["green", "other"]) || attrNode.value !== "green other")
      return "back to multiple " + attr;
  }
  link.className = "focus";
  const observer = new MutationObserver(() => {});
  observer.observe(link, {attributes: true, attributeFilter: ["class"], attributeOldValue: true});
  link.classList.add("new");
  link.classList.remove("focus");
  const records = observer.takeRecords();
  if (records.length !== 2 || records[0].oldValue !== "focus" || records[1].oldValue !== "focus new" ||
      link.className !== "new" || live.length !== 0) return "mutation records";
  const clone = link.cloneNode(true);
  root.appendChild(clone);
  clone.classList.toggle("focus");
  if (live.length !== 1 || live[0] !== clone || link.matches(".focus")) return "clone independence";
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "g");
  svg.setAttribute("class", "shape");
  svg.setAttributeNS("urn:tokens", "x:class", "other");
  root.appendChild(svg);
  if (!svg.matches(".shape") || svg.matches(".other") || svg.getAttributeNS("urn:tokens", "class") !== "other")
    return "namespaces";
  const style = document.createElement("style");
  style.textContent = ".active-token { width: 19px } .idle-token { width: 23px }";
  document.head.appendChild(style);
  const box = document.createElement("div");
  root.appendChild(box);
  box.className = "active-token";
  if (getComputedStyle(box).width !== "19px") return "initial style";
  box.classList.replace("active-token", "idle-token");
  if (getComputedStyle(box).width !== "23px") return "restyle";
  return "token lists ok";
})()
