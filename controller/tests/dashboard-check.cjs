/* Exercise the checked-in renderer with parsed fixture data, without npm or a browser. */
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const fixture = JSON.parse(fs.readFileSync(0, "utf8"));
const script = fs.readFileSync(path.join(__dirname, "../assets/dashboard.js"), "utf8");

class Element {
  constructor(tag, namespace) {
    this.tag = tag;
    this.namespace = namespace;
    this.value = "";
    this.attrs = {};
    this.children = [];
    this.style = {setProperty() {}};
    this.classList = {toggle() {}};
  }
  set innerHTML(_) { assert.fail("Dashboard must not parse report values as HTML"); }
  set textContent(value) { this.replaceChildren(value); }
  get textContent() { return this.children.map(c => c instanceof Element ? c.textContent : c).join(""); }
  setAttribute(name, value) { this.attrs[name] = String(value); }
  append(...items) {
    for (const item of items) {
      assert.ok(item instanceof Element || ["string", "number"].includes(typeof item), this.tag);
      this.children.push(item);
    }
  }
  replaceChildren(...items) { this.children = []; this.append(...items); }
  add() {}
  remove() {}
  *nodes() {
    yield this;
    for (const child of this.children) if (child instanceof Element) yield* child.nodes();
  }
}
const ids = Object.fromEntries(fixture.ids.map(id => [id, new Element(id)]));
const selectors = [new Element("select"), new Element("select")];
ids.data.textContent = JSON.stringify(fixture.data);
const direct = {dataset: {stage: "direct"}, setAttribute() {}};
const document = {
  head: new Element("head"),
  createElement: tag => new Element(tag),
  createElementNS: (namespace, tag) => new Element(tag, namespace),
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
    const classes = [...ids[key].nodes()].flatMap(n => (n.attrs.class || "").split(" "));
    for (let i = 0; i < 3; i++)
      assert.ok(classes.includes("c" + i), key + " omits index " + i);
  }
  assert.ok(ids["resource-bars"].textContent.includes("Unknown"));
  assert.equal(ids.radar.children[0].namespace, "http://www.w3.org/2000/svg");
  const model = fixture.data.runs[0].model;
  const title = fixture.data.projects[0].title;
  assert.ok(ids.cards.textContent.includes(model));
  assert.ok(ids["project-body"].textContent.includes(title));
  assert.ok([...ids.heat.nodes()].some(n => n.attrs.title === title));
  assert.ok([...ids.radar.nodes()].some(n => n.attrs.title === model));
  const [project, detail, , otherDetail] = ids["project-body"].children;
  const toggle = [...project.nodes()].find(n => n.tag === "button");
  assert.equal(toggle.attrs["aria-controls"], detail.attrs.id);
  assert.ok(detail.hidden);
  toggle.onclick();
  assert.equal(toggle.attrs["aria-expanded"], "true");
  assert.ok(!detail.hidden && otherDetail.hidden);
  assert.match(detail.textContent, /First replies/);
  toggle.onclick();
  assert.ok(detail.hidden);
  assert.equal(toggle.attrs["aria-expanded"], "false");
  assert.equal(ids.cards.children.length, 3);
}
checkOverview();
selectors[0].value = "2";
selectors[0].onchange();
assert.match(ids.paired.textContent, /^B − C/);
direct.onclick();
assert.match(ids.analysis.textContent, /\+100\.00 pp/);
assert.match(ids.analysis.textContent, /4 \/ 0 \/ 0/);
assert.match(ids.analysis.textContent, /Only one project in a domain/);
ids.filter.value = "diff";
ids.filter.oninput();
assert.equal(ids["match-count"].textContent, "4"); // A and B agree, only C differs.
checkOverview();
selectors[1].value = "2";
selectors[1].onchange();
assert.match(ids.paired.textContent, /^C − B/); // Selecting the same run swaps the pair.
assert.match(ids.analysis.textContent, /−100\.00 pp/);
assert.match(ids.analysis.textContent, /0 \/ 0 \/ 4/);
