(() => {
  const ledger = document.createElement("main");
  document.body.append(ledger);
  ledger.innerHTML = '<section><p class="due">A &amp; B</p><p>C</p></section><aside></aside>';
  const [list, archive] = ledger.children;
  const due = list.getElementsByClassName("due");
  const archived = archive.getElementsByTagName("p");
  const matches = (live, root, selector) => {
    const expected = root.querySelectorAll(selector);
    return live.length === expected.length && Array.from(live).every((item, i) => item === expected[i]);
  };
  const valid = () => matches(due, list, ".due") && matches(archived, archive, "p");
  if (!valid() || due[0].textContent !== "A & B") return "initial";
  list.lastChild.classList.add("due");
  if (!valid() || due.length !== 2) return "class addition";
  archive.append(list.firstChild);
  if (!valid() || due.length !== 1 || archived.length !== 1) return "reparent";
  const row = archived[0];
  list.prepend(row);
  row.classList.remove("due");
  if (!valid() || due[0] !== list.lastChild || archived.length !== 0) return "class removal";
  list.innerHTML = '<p>D</p><div><p class="due">E</p></div>';
  if (!valid() || due.length !== 1 || due[0].textContent !== "E") return "replacement";
  return "live ledger ok";
})()
