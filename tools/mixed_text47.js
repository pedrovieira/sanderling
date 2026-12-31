// One independent cell. Construction and complete content checks stay outside each timer.
(() => {
  const names = ["data-a", "data-b"];
  const node = document.createElement("span");
  function identical(a, b) {
    if (a !== b || a.length !== b.length) throw Error("string length or bytes changed");
    for (let i = 0; i < a.length; ++i)
      if (a.charCodeAt(i) !== b.charCodeAt(i)) throw Error("changed code unit " + i);
  }
  function digest(a) {
    let h = 2166136261;
    for (let i = 0; i < a.length; ++i) h = Math.imul(h ^ a.charCodeAt(i), 16777619);
    return h >>> 0;
  }
  window.text47 = (op, n, seed, count) => {
    if (n % seed.length || count % 2) throw Error("inexact workload");
    const tail = seed.repeat(n / seed.length).slice(1);
    const values = ["A" + tail, "B" + tail];
    const objects = values.map(text => ({text}));
    const encoded = values.map(text => '{"text":"' + text + '"}');
    for (let j = 0; j < 2; ++j) {
      node.setAttribute(names[j], values[j]);
      identical(node.getAttribute(names[j]), values[j]);
      identical(JSON.stringify(objects[j]), encoded[j]);
      identical(JSON.parse(encoded[j]).text, values[j]);
    }
    function batch(times) {
      let check = 0, out;
      node.setAttribute("data-out", "");
      const start = performance.now();
      if (op === "dom-get") {
        for (let i = 0; i < times; ++i) {
          out = node.getAttribute(names[i & 1]);
          check += out.length + out.charCodeAt(0);
        }
      } else if (op === "dom-set") {
        for (let i = 0; i < times; ++i)
          node.setAttribute("data-out", values[i & 1]);
      } else if (op === "json-parse") {
        for (let i = 0; i < times; ++i) {
          out = JSON.parse(encoded[i & 1]).text;
          check += out.length + out.charCodeAt(0);
        }
      } else if (op === "json-stringify") {
        for (let i = 0; i < times; ++i) {
          out = JSON.stringify(objects[i & 1]);
          check += out.length + out.charCodeAt(9);
        }
      } else throw Error("unknown operation");
      const elapsed = performance.now() - start;
      if (op === "dom-set") out = node.getAttribute("data-out");
      identical(out, (op === "json-stringify" ? encoded : values)[1]);
      return [elapsed, check, digest(out)];
    }
    const warm = batch(Math.max(8, count / 8));
    return [warm, batch(count), batch(count), batch(count)];
  };
  return "mixed text ready";
})()
