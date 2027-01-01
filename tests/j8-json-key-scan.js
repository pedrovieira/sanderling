(() => {
  function check(value, label) {
    if (!value) throw new Error(label);
  }

  function checkRecord(text, keys, values) {
    for (let visit = 0; visit < 3; ++visit) {
      const record = JSON.parse(text);
      check(JSON.stringify(Object.keys(record)) === JSON.stringify(keys), "key order: " + text);
      for (let i = 0; i < keys.length; ++i) {
        check(record[keys[i]] === values[i], "value: " + keys[i]);
      }
      check(Object.getPrototypeOf(record) === Object.prototype, "prototype");
    }
  }

  const keys = ["", "a", "ab", "é", "🐦", "__proto__"];
  checkRecord('{"":0, "a":1, "ab":2,"é":3,"🐦":4,"__proto__":5}', keys, [0,1,2,3,4,5]);
  checkRecord('{"":0,"a":7}', ["", "a"], [0,7]);
  checkRecord('{"":0,"a":1,"a":2,"ab":3,"07":4,"7":5}', ["7","","a","ab","07"], [5,0,2,3,4]);
  checkRecord('{"xy":1,"x":2}', ["xy","x"], [1,2]);
  checkRecord('{"xy":3,"\\u0078":4,"extra":5}', ["xy","x","extra"], [3,4,5]);
  checkRecord('{"x":2,"xy":1}', ["x","xy"], [2,1]);

  // Previously decoded names can contain JSON syntax or a literal control byte.
  for (const key of ['a":0,"b', 'a\\b', 'a\nb', '\u0001', 'a"broken']) {
    checkRecord("{" + JSON.stringify(key) + ":4}", [key], [4]);
    const raw = '{"' + key + '":9}';
    if (key === 'a":0,"b') checkRecord(raw, ["a","b"], [0,9]);
    else if (key === 'a\\b') checkRecord(raw, ["a\b"], [9]);
    else {
      let rejected = false;
      try { JSON.parse(raw); } catch (error) { rejected = error instanceof SyntaxError; }
      check(rejected, "invalid literal name");
    }
  }
  const nested = JSON.parse('{"a":{"q":1},"b":2}');
  const next = JSON.parse('{"a":{"other":[0,1]},"b":7}', (k,v) => k === "b" ? v + 1 : v);
  check(nested.a.q === 1 && next.b === 8 && next.a.other[1] === 1, "nested or revived");
  return "json key scan ok";
})()
