(() => {
  function make(offset) {
    return function read(row, mode) {
      if (mode === "rare") return row.fee + offset;
      if (mode === "throw") throw row;
      return row.value + offset;
    };
  }
  const readers = [make(1), make(3)];
  const ordinary = { value: 4, fee: 7 };
  let count = 0;
  for (let i = 0; i < 12000; i++) count += readers[i & 1](ordinary, "normal");
  if (count !== 72000) throw Error("common path");
  let gets = 0;
  const inherited = Object.create({ get fee() { gets++; return 11; } });
  for (let i = 0; i < 300; i++) {
    if (readers[i & 1](inherited, "rare") !== (i & 1 ? 14 : 12)) throw Error("new path");
    try {
      readers[i & 1](inherited, "throw");
      throw Error("missing throw");
    } catch (e) {
      if (e !== inherited) throw e;
    }
  }
  function* suspended() {
    yield readers[0](ordinary, "normal");
    return readers[1](ordinary, "rare");
  }
  const gen = suspended();
  if (gen.next().value !== 5 || gen.next().value !== 10 || gets !== 300) throw Error("resumption");
  return "handler transitions ok";
})()
