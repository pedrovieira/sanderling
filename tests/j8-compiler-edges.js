(() => {
  function walk(limit, lane, extra) {
    let sum = 0;
    for (let i = 0; i < limit; i++) {
      if ((i & 7) === 5) continue;
      let v = i & 15;
      switch ((i + lane) & 3) {
        case 0: v += extra; break;
        case 1: v = v * 2 - lane; break;
        case 2: v ^= lane; break;
        default: v -= extra;
      }
      sum += v;
      if (lane === 20 && sum > 280) break;
    }
    return sum;
  }
  function reference(n, lane, extra) {
    let pieces = [];
    for (let i = 0; i < n; i++) {
      if (i % 8 === 5) continue;
      const base = i % 16, branch = (i + lane) % 4;
      pieces.push([base + extra, base * 2 - lane, base ^ lane, base - extra][branch]);
      if (lane === 20 && pieces.reduce((a, b) => a + b, 0) > 280) break;
    }
    return pieces.reduce((a, b) => a + b, 0);
  }
  for (let round = 0; round < 1200; round++) {
    const lane = round % 31, n = 35 + (round % 80), extra = round < 800 ? 3 : 0.125;
    if (walk(n, lane, extra) !== reference(n, lane, extra)) throw Error("branch values differ");
  }
  return "compiler edges ok";
})()
