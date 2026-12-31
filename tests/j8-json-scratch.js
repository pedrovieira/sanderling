(() => {
  function check(condition, description) {
    if (!condition) throw new Error(description);
  }

  for (const tail of ["", " ", "\r\n\t"]) {
    const value = JSON.parse('{"b":0,"a":2,"b":3,"__proto__":4,"1":"one"}' + tail);
    check(Object.keys(value).join("|") === "1|b|a|__proto__", "own-key order");
    check(value.b === 3 && Object.hasOwn(value, "__proto__") && value.__proto__ === 4, "duplicate and prototype keys");
    check(Object.getPrototypeOf(value) === Object.prototype, "ordinary object prototype");

    const rows = JSON.parse('[{"a":[1,{"b":2}]},{"a":[3,{"b":4}]}]' + tail);
    rows[0].a[1].b = 99;
    check(rows[1].a[1].b === 4, "siblings own their nested values");
    check(Object.is(JSON.parse("-0" + tail), -0), "primitive number");
    check(JSON.parse('"\\ud800"' + tail).charCodeAt(0) === 0xd800, "lone surrogate");
  }

  const input = '{"left":{"n":1},"right":{"n":2}}';
  const revived = JSON.parse(input, function (key, value) {
    if (key === "left") return JSON.parse('{"n":7}');
    if (key === "n") return value + 10;
    return value;
  });
  check(revived.left.n === 7 && revived.right.n === 12, "recursive reviver");
  for (const invalid of ["[1,]", '{"a":1}x', '{"a":{', '[{"x":0}] [0]']) {
    let caught = false;
    try { JSON.parse(invalid); } catch (error) { caught = error instanceof SyntaxError; }
    check(caught, "invalid input");
  }
  return "json scratch ok";
})()
