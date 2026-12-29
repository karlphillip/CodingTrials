/* Exercise the embedded renderer with fixture JSON, without npm or a browser. */
const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");
const html = fs.readFileSync(0, "utf8");
const json = html.match(/<script type="application\/json" id="data">(.+?)<\/script>/s)[1];
const script = html.match(/<script>(.+?)<\/script>/s)[1];
const element = () => ({
  value: "", innerHTML: "", add() {}, remove() {}, classList: {toggle() {}}
});
const ids = Object.fromEntries([...html.matchAll(/ id="([^"]+)"/g)].map(m => [m[1], element()]));
const selectors = [element(), element()];
ids.data.textContent = json;
const direct = {dataset: {stage: "direct"}, setAttribute() {}};
const document = {
  head: {append() {}}, createElement: element,
  getElementById: key => ids[key],
  querySelectorAll: key => ({"[data-picker]": selectors, "[data-stage]": [direct]})[key] || []
};
const context = vm.createContext({document, Option: function() {}});
vm.runInContext(script, context);
assert.equal(vm.runInContext("letter(26)", context), "AA");
assert.equal(vm.runInContext("letter(701)", context), "ZZ");
function checkOverview() {
  for (const key of ["overview-table", "cards", "bars", "radar", "scatter", "resource-bars",
    "distribution", "all-pairs", "heat", "repair-chart", "metrics", "observations", "project-head"]) {
    for (let i = 0; i < 3; i++)
      assert.ok(ids[key].innerHTML.includes("c" + i + '"'), key + " omits index " + i);
  }
  assert.ok(ids["resource-bars"].innerHTML.includes("Unknown"));
}
checkOverview();
selectors[0].value = "2";
selectors[0].onchange();
assert.match(ids.paired.textContent, /^B − C/);
direct.onclick();
assert.match(ids.analysis.innerHTML, /\+100\.00 pp/);
assert.match(ids.analysis.innerHTML, /4 \/ 0 \/ 0/);
assert.match(ids.analysis.innerHTML, /Only one project in a domain/);
ids.filter.value = "diff";
ids.filter.oninput();
assert.equal(ids["match-count"].textContent, 4); // A and B agree, only C differs.
checkOverview();
selectors[1].value = "2";
selectors[1].onchange();
assert.match(ids.paired.textContent, /^C − B/); // Selecting the same run swaps the pair.
assert.match(ids.analysis.innerHTML, /−100\.00 pp/);
assert.match(ids.analysis.innerHTML, /0 \/ 0 \/ 4/);
