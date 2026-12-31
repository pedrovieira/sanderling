// Exercise host strings on both sides of the short ASCII cache limit.
(() => {
  const node = document.createElement("span");
  const values = [
    "", "\0", "a\0b", "\x7f", "\x80", "\u00e9", "e\u0301", "\ud83d\udca1",
    "x".repeat(63), "x".repeat(64), "x".repeat(65),
  ];
  const saved = [];
  for (let i = 0; i < 4096; i++) {
    const value = values[i % values.length];
    const key = "data-v" + (i % 17);
    node.setAttribute(key, value);
    node.textContent = value + i;
    const attr = node.getAttribute(key);
    if (attr !== value || node.textContent !== value + i) throw Error("changed host string");
    if ({ [attr]: i }[value] !== i) throw Error("changed key");
    // Keep earlier strings across cache collisions and later DOM mutations.
    saved.push(attr);
  }
  for (let i = 0; i < saved.length; i++) {
    if (saved[i] !== values[i % values.length]) throw Error("changed earlier string");
  }
  // Place two-, three- and four-byte scalars on either side of a block edge.
  const units = [0x80, 0x800, 0xd83d, 0xdca1, 0xdbff, 0xdfff];
  for (let n = 0; n <= 33; n++) {
    const value = "a".repeat(n) + String.fromCharCode(...units) + "z".repeat(64);
    node.textContent = value;
    const json = JSON.stringify([value, "\ud800", "\udfff"]);
    const parsed = JSON.parse(json);
    for (const text of [node.textContent, parsed[0]]) {
      if (text.length !== n + units.length + 64 || text !== value) throw Error("mixed string");
      for (let k = 0; k < units.length; k++) {
        if (text.charCodeAt(n + k) !== units[k] || json.charCodeAt(2 + n + k) !== units[k])
          throw Error("mixed code units");
      }
    }
    if (parsed[1].charCodeAt(0) !== 0xd800 || parsed[2].charCodeAt(0) !== 0xdfff)
      throw Error("lone surrogate");
  }
  return "strings ok";
})()
