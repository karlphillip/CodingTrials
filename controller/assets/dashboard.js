"use strict";
const $ = id => document.getElementById(id);
const data = JSON.parse($("data").textContent);
const multi = data.runs.length > 1;
const pair = [0, 1];
const pageSize = 10;
const stages = {direct: "First attempt", assisted: "After policy"};
let stage = "assisted", page = 0;
// Only the renderer chooses tags and attribute names. append() places strings
// in text nodes, including inside SVG. Report values never become markup.
function build(node, attrs, children) {
  if (attrs) {
    for (const [name, value] of Object.entries(attrs)) node.setAttribute(name, value);
  }
  node.append(...children.flat());
  return node;
}
const el = (tag, attrs, ...children) => build(document.createElement(tag), attrs, children);
const svg = (tag, attrs, ...children) =>
  build(document.createElementNS("http://www.w3.org/2000/svg", tag), attrs, children);
const div = (cls, ...children) => el("div", cls ? {class: cls} : null, ...children);
const cell = (...children) => el("td", null, ...children);
const row = (...cells) => el("tr", null, ...cells);
const headerRow = labels => row(labels.map(label => el("th", null, label)));
function table(labels, rows, cls = "facts") {
  return el("table", {class: cls},
    el("thead", null, headerRow(labels)), el("tbody", null, rows));
}
function widthBar(node, width) {
  node.style.width = width + "%";
  return node;
}

const pct = n => n.toFixed(2) + "%";
const num = n => n == null ? "Unknown" : n.toLocaleString("en-US");
// IDs follow input order and never depend on the pair inspector or a filter.
function letter(i) {
  let label = "";
  for (let n = i + 1; n; n = Math.floor((n - 1) / 26))
    label = String.fromCharCode(65 + (n - 1) % 26) + label;
  return label;
}
const palette = ["#00786d", "#5058ce", "#b94c14", "#8b3ca8", "#186798", "#b0255a"];
const colors = document.createElement("style");
colors.textContent = data.runs.map((_, i) => {
  const color = palette[i] || `hsl(${(i * 137.508) % 360} 63% 34%)`;
  return `.c${i}{--color:${color};--tint:color-mix(in srgb,${color} 12%,white)}`;
}).join("");
document.head.append(colors);
const badge = i => el("span", {class: `badge c${i}`}, letter(i));
const ratio = g => `${g.solved}/${g.attempts}`;
const delta = n => `${n < 0 ? "−" : n > 0 ? "+" : ""}${Math.abs(n).toFixed(2)} pp`;
const rate = g => g.domains
  ? Object.values(g.domains).reduce((sum, d) => sum + 100 * d.solved / d.attempts, 0) / Object.keys(g.domains).length
  : 100 * g.solved / g.attempts;
const fixed = r => r.direct.status !== "pass" && r.assisted.status === "pass";
const byProject = data.runs.map(run => {
  const groups = new Map(data.projects.map(p => [p.id, []]));
  for (const trial of run.trials) groups.get(trial.id).push(trial);
  for (const rows of groups.values()) rows.sort((a, b) => a.trial - b.trial);
  return groups;
});
const rowsFor = id => byProject.map(groups => groups.get(id));

function duration(seconds) {
  const total = Math.round(seconds);
  if (total < 60) return seconds.toFixed(1) + " s";
  const minutes = Math.floor(total / 60);
  return minutes < 60 ? `${minutes}m ${total % 60}s`
    : `${Math.floor(minutes / 60)}h ${minutes % 60}m`;
}

function card(run, i) {
  const score = run[stage];
  const other = stage === "direct" ? "assisted" : "direct";
  const figure = (value, label) => div("", el("b", null, value), el("small", null, label));
  const circle = {cx: 21, cy: 21, r: 17, pathLength: 100};
  return el("article", {class: `card panel c${i}`},
    div("card-head", badge(i), div("run", el("h2", null, run.model), el("p", null, run.label))),
    div("card-data",
      div("principal",
        svg("svg", {viewBox: "0 0 42 42", "aria-hidden": true},
          svg("circle", circle),
          svg("circle", {...circle, "stroke-dasharray": `${score.score} 100`, transform: "rotate(-90 21 21)"})),
        div("", el("strong", null, pct(score.score)),
          el("small", null, `${ratio(score)} ${score.attempts === 1 ? "trial" : "trials"} passed`))),
      figure(pct(run[other].score), stages[other]),
      figure(`${score.reliable_projects}/${data.projects.length}`, data.repeats === 1 ? "Projects passed" : "All repeats"),
      figure(duration(run.active_s), "Active time")));
}

function levelScore(tasks, index, key) {
  const domains = {};
  let solved = 0, attempts = 0;
  for (const p of tasks) {
    const trials = byProject[index].get(p.id);
    const hits = trials.filter(t => t[key].status === "pass").length;
    const d = domains[p.domain] ??= {solved: 0, attempts: 0};
    d.solved += hits;
    d.attempts += trials.length;
    solved += hits;
    attempts += trials.length;
  }
  return {solved, attempts, score: rate({domains})};
}

function plotDomains(runs) {
  const series = multi ? runs.map((_, i) => [i, stage]) : [[0, "direct"], [0, "assisted"]];
  const group = (name, values) => {
    const bars = values.map((value, i) => {
      const key = series[i][1];
      const id = multi ? badge(i) : stages[key];
      const color = multi ? "c" + i : i ? "c0" : "neutral";
      return el("div", {class: `line ${color}`, title: `${ratio(value)} trials passed`}, id,
        div("track", widthBar(div(""), value.score)), el("b", null, pct(value.score)));
    });
    return div("pair", el("b", null, name), div("", bars));
  };
  const levels = ["Intermediate", "Advanced", "Expert", "Challenge"]
    .filter(level => data.projects.some(p => p.difficulty === level));
  const split = levels.length > 1;
  const showDomains = data.domains.length > 1 || !split;
  const groups = showDomains ? data.domains.map(d =>
    group(d, series.map(([i, k]) => runs[i][k].domains[d]))) : [];
  $("domain-title").textContent = showDomains ? "Domain scores" : "Scores by difficulty";
  if (split) {
    if (showDomains) groups.push(el("h3", null, "Scores by difficulty"));
    for (const level of levels) {
      const tasks = data.projects.filter(p => p.difficulty === level);
      groups.push(group(level, series.map(([i, k]) => levelScore(tasks, i, k))));
    }
  }
  $("bars").classList.toggle("two-stages", !multi);
  $("bars").replaceChildren(...groups);
  $("domain-caption").textContent = multi ? stages[stage] : "Both stages";
  $("chart-note").textContent = split
    ? "Difficulty scores weight each represented domain equally."
    : `${levels[0] || "All levels"} · Each project contributes equally within its domain.`;
}

function plotProfiles(runs) {
  $("plots").hidden = false;
  const axes = data.domains.length;
  $("profile").hidden = axes < 3;
  $("plots").classList.toggle("single", axes < 3);
  const legend = label => div("plot-key", runs.map((r, i) =>
    el("span", {title: r.model}, badge(i), " ", label(r))));
  const plot = (label, ...children) =>
    svg("svg", {viewBox: "0 0 440 256", role: "img", "aria-label": label}, ...children);
  if (axes >= 3) {
    const xy = (i, radius) => {
      const a = i * 2 * Math.PI / axes;
      return [220 + radius * Math.sin(a), 128 - radius * Math.cos(a)];
    };
    const points = score => data.domains.map((d, i) => xy(i, score(d))).join(" ");
    const rings = [25, 50, 75, 100].map(level =>
      svg("polygon", {class: "gridline", points: points(() => level)}));
    const labels = data.domains.flatMap((d, i) => {
      const [x, y] = xy(i, 100), [tx, ty] = xy(i, i % 2 && axes === 4 ? 143 : 117);
      return [svg("line", {class: "gridline", x1: 220, y1: 128, x2: x, y2: y}),
        svg("text", {x: tx, y: ty + 4, "text-anchor": "middle"}, d)];
    });
    const layers = runs.map((r, i) => {
      const domain = r[stage].domains;
      const title = data.domains.map(d => d + " " + pct(domain[d].score)).join(" · ");
      return svg("polygon", {class: `series c${i}`, points: points(d => domain[d].score)},
        svg("title", null, `${letter(i)} · ${title}`));
    });
    $("radar").replaceChildren(plot("Domain scores from 0 to 100 percent in 25 point steps",
      rings, labels, layers), legend(r => pct(r[stage].score) + " overall"));
  }

  const speed = r => r.efficiency.completion_tokens_per_request_second;
  const known = runs.map(speed).filter(Number.isFinite);
  const top = Math.ceil(Math.max(1, ...known) / 4) * 4;
  const grid = [0, 1, 2, 3, 4].flatMap(t => {
    const x = 52 + t * 88, y = 214 - t * 48;
    return [svg("line", {class: "gridline", x1: 52, x2: 404, y1: y, y2: y}),
      svg("text", {x: 44, y: y + 4, "text-anchor": "end"}, t * 25 + "%"),
      svg("text", {x, y: 232, "text-anchor": "middle"}, num(top * t / 4))];
  });
  // Keep the true coordinates. Offset only labels, including for coincident runs.
  const positions = runs.map(r => Number.isFinite(speed(r))
    ? [52 + 352 * speed(r) / top, 214 - 1.92 * r[stage].score] : null);
  const hits = (x, y, xy, radius) => xy && Math.hypot(x - xy[0], y - xy[1]) < radius;
  const labels = [];
  const marks = positions.map((point, i) => {
    if (!point) return "";
    const [x, y] = point;
    const r = runs[i];
    let lx = x, ly = y;
    if (positions.some((p, k) => k !== i && hits(x, y, p, 22)) ||
        labels.some(p => hits(x, y, p, 22))) {
      outer: for (let radius = 20; radius <= 100; radius += 20) {
        for (const step of [0, 4, 6, 2, 1, 5, 3, 7]) {
          const u = x + radius * Math.cos(step * Math.PI / 4);
          const v = y + radius * Math.sin(step * Math.PI / 4);
          if (u < 53 || u > 423 || v < 11 || v > 211 ||
              labels.some(p => hits(u, v, p, 22)) || positions.some(p => hits(u, v, p, 14))) continue;
          lx = u;
          ly = v;
          break outer;
        }
      }
    }
    labels.push([lx, ly]);
    return svg("g", {class: `point c${i}`},
      svg("title", null, `${letter(i)} · ${pct(r[stage].score)} · ${metric(speed(r))} tokens/s`),
      svg("line", {x1: x, y1: y, x2: lx, y2: ly, stroke: "var(--color)"}),
      svg("circle", {cx: x, cy: y, r: 3.5}), svg("circle", {cx: lx, cy: ly, r: 10}),
      svg("text", {x: lx, y: ly + 4, "text-anchor": "middle"}, letter(i)));
  });
  const scatter = known.length
    ? plot("Score against whole-run throughput", grid, marks,
      svg("text", {x: 228, y: 253, "text-anchor": "middle"}, "Completion tokens / request second"))
    : el("p", null, "Throughput unavailable for all runs.");
  $("scatter").replaceChildren(scatter,
    legend(r => `${pct(r[stage].score)} · ${Number.isFinite(speed(r)) ? metric(speed(r)) + " tok/s" : "Unknown speed"}`));
}

function heatmap(runs) {
  $("matrix").hidden = false;
  const head = data.projects.map(p => el("th", {scope: "col", title: p.title}, p.id));
  const rows = runs.map((r, i) => {
    const cells = data.projects.map(p => {
      const group = byProject[i].get(p.id);
      const n = group.filter(passed).length;
      return el("td", {title: `${r.model} · ${p.id} · ${n}/${group.length}`,
        class: !n ? "failed" : n === group.length ? "ok" : "partial"}, n);
    });
    return row(el("th", {scope: "row"}, badge(i)), cells);
  });
  $("heat").replaceChildren(el("table", null,
    el("thead", null, row(el("th", null, "Run"), head)), el("tbody", null, rows)));
  $("heat-note").textContent = `Passes out of ${data.repeats} per project. Green means every repeat passed, amber some and red none.`;
}

function resources(runs) {
  $("costs").hidden = false;
  const metrics = [
    ["Active time", r => r.active_s, duration],
    ["Peak GPU memory", r => r.peak_mib, v => num(v) + " MiB"],
    ["Lowest available RAM", r => r.device?.min_available_ram_mib, v => num(v) + " MiB"],
    ["Estimated GPU energy", r => r.device?.estimated_gpu_wh, v => metric(v) + " Wh"],
    ["Active seconds / assisted solve", r => r.efficiency.active_seconds_per_assisted_solve, metric],
    ["Projects with identical first replies", r => r.repetition.direct.comparable
      ? 100 * r.repetition.direct.identical / r.repetition.direct.comparable : null, pct]
  ];
  const charts = metrics.map(([label, get, format]) => {
    const values = runs.map(get);
    const peak = Math.max(0, ...values.filter(Number.isFinite));
    const lines = values.map((v, i) => {
      const known = Number.isFinite(v);
      const track = div("track", widthBar(div(""), peak && known ? 100 * v / peak : 0));
      if (!known) track.style.visibility = "hidden";
      return div(`line c${i}`, badge(i), track, el("b", null, known ? format(v) : "Unknown"));
    });
    return div("", el("h3", null, label), lines);
  });
  $("resource-bars").replaceChildren(...charts);
}

function plotRepairs(runs) {
  const chart = runs.map((r, i) => {
    const {attempted, accepted, fixes} = r.repairs;
    if (!attempted) return div("repair-line none", badge(i), " No repairs attempted");
    const segments = [fixes, accepted - fixes, attempted - accepted];
    const widths = segments.map((count, k) =>
      widthBar(el("span", {class: `part p${k}`}), 100 * count / attempted));
    return div("repair-line", badge(i), div("track", widths),
      el("strong", null, `${fixes}/${attempted} fixed`));
  });
  if (!multi && data.projects.length === 1 && !runs[0].repairs.attempted) {
    $("repair-chart").replaceChildren(chart[0], el("p", {class: "note"},
      "The first answer passed development checks, so it was used for the final score."));
    return;
  }
  const facts = [
    ["Repairs accepted", r => `${r.repairs.accepted} of ${r.repairs.attempted}`],
    ["Strict fixes", r => r.repairs.fixes],
    ["Regressions", r => r.repairs.regressions],
    ["Score change", r => delta(rate(r.assisted) - rate(r.direct))]
  ];
  const legend = div("legend", ["Fixed", "Accepted, still failed", "Rejected"].map(
    (name, i) => el("span", {class: `key p${i}`}, name)));
  $("repair-chart").replaceChildren(legend, ...chart,
    metricsTable("Outcome", runs, facts));
}

const statusName = value => value === "pass" ? "Passed" :
  value.replaceAll("_", " ").replace(/^./, c => c.toUpperCase());
const language = p => p.lang === "py" ? "Python" : "C++";
const passed = r => r[stage].status === "pass";

const flags = new Map((data.calibration?.results || []).map(p => [p.id, p.flags]));
const share = v => v.comparable ? v.identical + "/" + v.comparable +
  " (" + (100 * v.identical / v.comparable).toFixed(1) + "%)" : "No comparable pairs";
const metric = n => n == null ? "Unknown" : num(Number(n.toFixed(2)));
const identical = value => value == null ? "Unknown" : value ? "Same" : "Changed";
function metricsTable(title, runs, metrics, showLabels = false) {
  const headers = runs.map((r, i) => showLabels ? [badge(i), " ", r.label] : badge(i));
  const rows = metrics.map(([name, get]) => get
    ? row(cell(name), runs.map(r => cell(get(r))))
    : row(el("th", {colspan: 1 + runs.length}, name)));
  return table([title, ...headers], rows);
}

function observations(runs) {
  const names = [
    ["Completion tokens / request second", r => metric(r.efficiency.completion_tokens_per_request_second)],
    ["Active seconds / assisted solve", r => metric(r.efficiency.active_seconds_per_assisted_solve)],
    ["Completion tokens / assisted solve", r => metric(r.efficiency.completion_tokens_per_assisted_solve)],
    ["Projects with identical first replies", r => share(r.repetition.direct)],
    ["Projects with identical repair replies", r => share(r.repetition.repair)],
    ["Unchanged reply among attempted repairs", r => share(r.repairs.same_reply_attempted)],
    ["Unchanged source among attempted repairs", r => share(r.repairs.same_source_attempted)],
    ["Unchanged reply among accepted repairs", r => share(r.repairs.same_reply_accepted)],
    ["Repair requests over budget", r => r.repairs.budget_misses]
  ];
  $("observations").replaceChildren(metricsTable("Metric", runs, names, true));
  const warnings = runs.flatMap((r, i) => (r.sampling.warnings || []).map(w => letter(i) + " · " + w));
  $("seed-warnings").textContent = warnings.join(" ");
  $("seed-warnings").hidden = !warnings.length;
  const c = data.calibration;
  $("calibration").hidden = !c;
  if (c) $("calibration").textContent = "Calibration across all " + c.models.length + " models · " +
    (Object.entries(c.totals).map(([k, v]) => statusName(k) + " " + v).join(" · ") || "No flags") +
    ". " + c.caution;
}

function trialView(id) {
  function grade(g) {
    const detail = g.status === "wrong_answer" && g.stress_failed && g.total - g.passed === g.stress_failed
      ? "Stress miss" : statusName(g.status);
    return [el("span", {class: g.status === "pass" ? "good" : "bad"}, detail), ` · ${g.passed}/${g.total}`];
  }
  const lines = rowsFor(id).flatMap((trials, i) => trials.map(r => {
    const decision = !r.attempted ? "No repair" : r.selected === "repair" ? "Accepted" : "Rejected";
    const change = r.attempted ? identical(r.same_reply) + " / " + identical(r.same_source) : "—";
    const repair = r.attempted ? decision + " · " + statusName(r.repair_status) : decision;
    const counts = r.calls ? Object.values(r.calls).map(c => num(c.completion_tokens)).join(" / ") : "—";
    const seeds = Object.entries(r.requested_seeds || {}).map(([leg, seed]) =>
      `${leg} ${seed ?? "omitted"} / ${r.sampling[leg]?.seed ?? "unknown"}`).join(" · ");
    return row(cell(badge(i), ` Trial ${r.trial}`), cell(grade(r.direct)), cell(repair), cell(change),
      cell(grade(r.assisted)), cell(duration(r[stage].seconds)), cell(counts), cell(seeds || "—"));
  }));
  const repeats = data.runs.flatMap((r, i) => {
    const group = r.repetition.projects[id];
    const label = v => v.distinct + " distinct / " + v.observed + " observed of " + v.requests;
    return [...(i ? [el("br")] : []), badge(i), " First replies · ", label(group.direct), " · Repairs · ", label(group.repair)];
  });
  return [...repeats, table(["Run", "First attempt", "Repair · development", "Reply / source",
    "After policy", "Trial time", "Tokens · first / repair", "Seed · requested / reported"], lines, "trials")];
}

function projectRow(project) {
  const results = rowsFor(project.id).map(group => {
    const dots = group.map(row => {
      const label = `Trial ${row.trial} · ${statusName(row[stage].status)}`;
      return el("span", {title: label, class: `dot ${passed(row) ? "ok" : "failed"}`}, passed(row) ? "✓" : "×");
    });
    return el("td", {class: "outcome"}, el("span", null, dots), ` ${group.filter(passed).length}/${group.length}`);
  });
  const detail = `detail-${project.id}`;
  const toggle = el("button", {class: "toggle", "aria-expanded": false, "aria-controls": detail,
    "data-project": project.id}, el("span", {class: "arrow", "aria-hidden": true}, "›"),
    el("code", null, project.id), el("span", null, project.title));
  const warnings = (flags.get(project.id) || []).flatMap(k => [el("br"), el("small", null, statusName(k))]);
  return [
    row(cell(toggle), cell(project.domain), cell(language(project)), cell(project.difficulty, warnings), results),
    el("tr", {id: detail, hidden: ""}, el("td", {colspan: 4 + results.length}))
  ];
}

function projects() {
  const term = $("query").value.trim().toLowerCase();
  const filter = $("filter").value;
  const domain = $("domain").value;
  const found = [];
  for (const p of data.projects) {
    if (domain && p.domain !== domain) continue;
    if (![p.id, p.title, p.domain, language(p)].join(" ").toLowerCase().includes(term)) continue;
    const groups = rowsFor(p.id);
    const all = groups.flat();
    const misses = all.filter(t => !passed(t)).length;
    if (filter === "miss" && !misses || filter === "stable" && misses) continue;
    if (filter === "fixed" && !all.some(fixed)) continue;
    if (filter === "diff" && !groups.slice(1).some(group => group.some((t, i) => passed(t) !== passed(groups[0][i])))) continue;
    if (filter === "budget" && !all.some(t => ["truncated","generation_timeout"].includes(t[stage].status))) continue;
    if (filter === "unchanged" && !all.some(t => t.same_reply)) continue;
    if (filter === "flagged" && !flags.get(p.id)?.length) continue;
    if (filter === "duplicate" && !data.runs.some(r => {
      const group = r.repetition.projects[p.id];
      return group.direct.duplicates || group.repair.duplicates;
    })) continue;
    const slow = all.reduce((sum, t) => sum + t[stage].seconds, 0);
    found.push({p, miss: misses, slow});
  }
  const order = $("sort").value;
  found.sort((a, b) => (order === "id" ? 0 : b[order] - a[order]) || a.p.id.localeCompare(b.p.id));
  const start = page * pageSize;
  const show = found.slice(start, start + pageSize);
  $("match-count").textContent = found.length;
  $("result-stage").textContent = stages[stage] + " · Select a project for trial details";
  $("project-head").replaceChildren(headerRow(["Project", "Domain", "Language", "Difficulty",
    ...data.runs.map((_, i) => [badge(i), " Passed"])]));
  const rows = show.flatMap(item => projectRow(item.p));
  if (!rows.length) rows.push(row(el("td", {colspan: 4 + data.runs.length, class: "empty"},
    "No projects match these filters.")));
  $("project-body").replaceChildren(...rows);
  $("count").textContent = found.length ? `${start + 1}–${start + show.length} of ${found.length}` : "0 projects";
  $("prev").disabled = page === 0;
  $("next").disabled = start + pageSize >= found.length;
}

function details(runs) {
  const counts = new Set(runs.flatMap(r => Object.keys(r[stage].status_counts)));
  counts.delete("pass");
  const rows = [
    ["Model", r => r.model], ["Quantization", r => r.quantization],
    ["Median trial time", r => r[stage].median_s.toFixed(2) + " s"],
    ["P95 trial time", r => r[stage].p95_s.toFixed(2) + " s"],
    ["Core passes retained under stress", r => `${r[stage].solved} of ${r[stage].core_solved}`],
    ["Generation budget misses", r => r[stage].budget_misses],
    ["Wrong answers", r => r[stage].wrong_answers],
    ["Other failures", r => r[stage].other_failures],
    ...Array.from(counts).filter(k => k !== "wrong_answer").sort().map(k => [statusName(k), r => r[stage].status_counts[k] || 0]),
    ["Sampling across all requests"],
    ["Requested temperature / token limit", r => r.sampling.requested.temperature + " / " + num(r.sampling.requested.max_tokens)],
    ["Schedule seed", r => r.sampling.case_seed],
    ["Generation seed policy", r => r.sampling.requested.seed ?? "Not sent"],
    ["Reported seeds · matched / mismatched / unknown", r => {
      const c = r.sampling.seed_check;
      return !c || c.omitted ? "—" : [c.matched, c.mismatched, c.unreported].join(" / ");
    }],
    ...Object.keys(runs[0].sampling.provider).map(k => ["Provider " + k.replaceAll("_", " "), r => {
      const info = r.sampling.provider[k];
      const summary = info.constant == null ? info.distinct + " distinct" : String(info.constant);
      return (info.coverage ? summary : "Unknown") + " · " + info.coverage + "/" + r.requests + " reported";
    }]),
    ...(runs[0].drafting ? [
      ["Draft counters reported", r => r.drafting.coverage + "/" + r.requests],
      ["Drafts accepted / offered", r => num(r.drafting.accepted) + " / " + num(r.drafting.offered)],
      ["Draft acceptance", r => r.drafting.acceptance == null ? "Unknown" : pct(100*r.drafting.acceptance)],
      ["Truncated responses including repairs", r => r.truncations],
      ["Request timeouts including repairs", r => r.generation_timeouts]
    ] : []),
    ...(runs[0].device ? [
      ["Device samples"],
      ["Lowest available RAM (MiB)", r => num(r.device.min_available_ram_mib)],
      ["Peak GPU temperature (°C)", r => metric(r.device.peak_gpu_c)],
      ["Peak GPU power (W)", r => metric(r.device.peak_gpu_w)],
      ["Estimated GPU energy (Wh) over sampled intervals", r => num(r.device.estimated_gpu_wh)],
      ["Seconds covered by power estimates", r => metric(r.device.observed_s)],
      ["RAM / temperature / power observations", r => [r.device.ram_samples,r.device.temperature_samples,r.device.power_samples].join(" / ")]
    ] : []),
    ["Entire run"],
    ["Requests", r => r.requests], ["Model request time", r => duration(r.request_s)],
    ["Measured active time", r => duration(r.active_s)],
    ["Sessions", r => r.sessions > 1 ? `${r.sessions} · resumed` : "1"],
    ["Peak sampled GPU memory", r => r.peak_mib == null ? "Unknown" : num(r.peak_mib) + " MiB"],
    ["Prompt tokens", r => num(r.prompt_tokens)],
    ["Completion tokens", r => num(r.completion_tokens)]
  ];
  $("details-stage").textContent = stages[stage];
  $("metrics").replaceChildren(metricsTable("Metric", runs, rows));
  $("protocol").textContent = "Protocol " + data.protocol_id;
}

function comparisonOverview() {
  if (!multi) return;
  $("overview").hidden = false;
  $("overview-stage").textContent = stages[stage];
  const scoreCell = g => {
    const bar = el("span", {class: "bar-score", title: ratio(g)}, pct(g.score));
    bar.style.setProperty("--score", pct(g.score));
    return cell(bar);
  };
  const combined = data.domains.length > 1;
  const header = ["Run", ...data.domains, ...(combined ? ["Score"] : []), "All repeats", "Active time", "Tokens/s"];
  const rows = data.runs.map((r, k) => {
    const score = r[stage];
    const scores = data.domains.map(d => scoreCell(score.domains[d]));
    if (combined) scores.push(scoreCell(score));
    return row(cell(badge(k), " ", r.model, el("br"), el("small", null, r.label)), scores,
      cell(`${score.reliable_projects}/${data.projects.length}`), cell(duration(r.active_s)),
      cell(metric(r.efficiency.completion_tokens_per_request_second)));
  });
  $("overview-table").replaceChildren(table(header, rows));
  renderPair();
}

const limits = {
  singleton_domain: "Only one project in a domain",
  includes_zero: "Interval includes zero",
  no_resampled_spread: "No variation across draws",
  fewer_than_five_projects: "Fewer than five projects",
  fewer_than_two_differing_projects: "Fewer than two projects differ",
  lead_changes_on_omission: "Lead can change",
  tie_breaks_on_omission: "Tie can break"
};
const ppRange = (range, sign = 1) => {
  if (!range) return "Unavailable";
  const [lo, hi] = range;
  return (sign === 1 ? [lo, hi] : [-hi, -lo]).map(delta).join(" to ");
};

function statTable(rows) {
  return div("scroll", table(["Comparison", "Gap", "95% exploratory interval",
    "Project W / T / L", "Evidence limits"], rows));
}

function statRow(label, result, sign = 1) {
  const wins = sign === 1 ? result.wins : result.losses;
  const losses = sign === 1 ? result.losses : result.wins;
  const warnings = result.warnings.map(key => limits[key] || key);
  return row(cell(label), cell(delta(result.delta_pp * sign)), cell(ppRange(result.interval95_pp, sign)),
    cell(`${wins} / ${result.ties} / ${losses}`), cell(warnings.join(" · ") || "—"));
}

function pairStats() {
  const stats = data.statistics;
  if (!stats) return;
  const [a, b] = pair;
  const p = stats.stages[stage].pairs.find(x => x.a === Math.min(a, b) && x.b === Math.max(a, b));
  const sign = a === p.a ? 1 : -1;
  const rows = data.domains.length === 1
    ? [statRow(data.domains[0], p.overall, sign)]
    : [statRow("All domains", p.overall, sign),
       ...data.domains.map(d => statRow(d, p.domains[d], sign))];
  const o = p.leave_one_out;
  const notes = [`Omitting one project at a time · ${o.evaluated}/${data.projects.length} omissions evaluated.`];
  if (o.evaluated) notes.push(`Gap range ${ppRange(o.delta_range_pp, sign)}.`);
  if (o.reversals.length) notes.push(`Omitting any one of these reverses the lead — ${o.reversals.join(", ")}.`);
  if (o.ties.length) notes.push(`Omitting any one of these creates a tie — ${o.ties.join(", ")}.`);
  $("analysis").replaceChildren(statTable(rows), el("p", {class: "note"}, notes.join(" ")));
}

function distribution() {
  if (!data.statistics) return;
  $("variation").hidden = false;
  const stats = data.statistics.stages[stage];
  const scores = stats.runs.map((r, i) => {
    const range = r.rank_range_without_one;
    return row(cell(badge(i)), cell(r.repeat_scores.map(pct).join(" · ")),
      cell(r.passed_repeats_histogram.join(" / ")), cell(`${r.reliable_projects}/${data.projects.length}`),
      cell(r.rank), cell(range ? range.join("–") : "Unavailable"));
  });
  const bins = Array.from({length: data.repeats + 1}, (_, i) => i).join(" / ");
  $("distribution").replaceChildren(table(["Run", "Score per repeat", `Projects passing ${bins}`,
    "All repeats", "Rank", "Rank after one omission"], scores));
  const pairs = stats.pairs.map(p => statRow([badge(p.b), " − ", badge(p.a)], p.overall));
  $("all-pairs").replaceChildren(...(pairs.length < 2 ? [] : [statTable(pairs)]));
  $("method").textContent = `Positive gaps and wins favor the first run in each subtraction. W / T / L counts projects won, tied and lost. ${num(data.statistics.draws)} bootstrap draws resample whole projects within each domain, keeping repeats together. Each domain has equal weight. Intervals describe sensitivity to this project mix. They are exploratory, with no adjustment for multiple comparisons. A range including zero leaves the direction uncertain. Tied scores share a rank. Omissions preserve all domains.`;
}

const pickers = Array.from(document.querySelectorAll("[data-picker]"));
function renderPair() {
  const [a, b] = pair;
  pairStats();
  pickers.forEach((el, slot) => { el.value = String(pair[slot]); });
  const counts = [0, 0, 0, 0];
  for (const project of data.projects) {
    const rows = rowsFor(project.id);
    rows[a].forEach((v, i) => counts[Number(passed(v)) + 2 * Number(passed(rows[b][i]))]++);
  }
  const gap = rate(data.runs[b][stage]) - rate(data.runs[a][stage]);
  $("paired").textContent = `${letter(b)} − ${letter(a)} · ${delta(gap)} · Matched trial positions · Both passed ${counts[3]} · ${letter(a)} only ${counts[1]} · ${letter(b)} only ${counts[2]} · Neither ${counts[0]}. Repeats share project inputs.`;
}

function redraw() {
  comparisonOverview();
  const runs = data.runs;
  $("cards").replaceChildren(...runs.map(card));
  plotDomains(runs);
  if (multi) {
    for (const el of document.querySelectorAll(".stage-label")) el.textContent = stages[stage];
    plotProfiles(runs);
    heatmap(runs);
    distribution();
    resources(runs);
  }
  plotRepairs(runs);
  observations(runs);
  details(runs);
  page = 0;
  projects();
  for (const el of document.querySelectorAll("[data-stage]"))
    el.setAttribute("aria-pressed", String(el.dataset.stage === stage));
}

for (const el of document.querySelectorAll("[data-stage]"))
  el.onclick = () => { stage = el.dataset.stage; redraw(); };
if (multi) {
  $("comparison").hidden = false;
  pickers.forEach((el, slot) => {
    data.runs.forEach((r, i) => el.add(new Option(`${letter(i)} · ${r.model} · ${r.label}`, i)));
    el.onchange = () => {
      const index = Number(el.value);
      if (index === pair[1 - slot]) pair[1 - slot] = pair[slot];
      pair[slot] = index;
      renderPair();
    };
  });
}
$("project-body").onclick = e => {
  const button = e.target.closest("[data-project]");
  if (!button) return;
  const detail = $(button.getAttribute("aria-controls"));
  const opening = detail.hidden;
  if (opening) detail.cells[0].replaceChildren(...trialView(button.dataset.project));
  detail.hidden = !opening;
  button.setAttribute("aria-expanded", String(opening));
};
for (const id of ["query", "domain", "filter", "sort"])
  $(id).oninput = () => { page = 0; projects(); };
for (const id of ["prev", "next"])
  $(id).onclick = () => { page += id === "prev" ? -1 : 1; projects(); $("projects").scrollIntoView(); };

$("export").onclick = () => {
  const file = new Blob([JSON.stringify(data, null, 2) + "\n"], {type: "application/json"});
  const link = document.createElement("a");
  link.download = "CodingTrials-" + data.protocol_id.slice(0, 10) + ".json";
  link.href = URL.createObjectURL(file);
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 5000);
};
const challenge = data.pack === "challenge-1";
$("version").textContent = data.pack === "complete" ? "Complete" : data.pack === "challenge-3" ? "v4 Challenge 3" : data.pack === "challenge-2" ? "v4 Challenge 2" : challenge ? "v4 Challenge" : data.version.startsWith("4.") ? "v4 preview" : "v3";
$("heading").textContent = multi ? "Model comparison" : data.study ? "Unranked budget study" : data.smoke ? "Smoke test" : "Benchmark results";
const scope = data.domain === "all" ? (challenge ? "C++ and Graphics" : "All domains") : data.domains[0] + " only";
const count = data.projects.length;
if (count === 1) {
  document.querySelector(".charts").classList.add("tiny");
  document.querySelector(".filters").hidden = document.querySelector(".pages").hidden = true;
}
$("subtitle").textContent = (data.study ? num(data.max_tokens) + " tokens · " + data.timeout_s + "s deadline · " : data.smoke ? "Unranked · " : data.repeats === 5 ? "Confirmation · " : "") +
  `${scope}  ·  ${data.difficulty ? data.difficulty + "  ·  " : ""}${count} project${count === 1 ? "" : "s"} × ${data.repeats} trial${data.repeats === 1 ? "" : "s"}  ·  ${num(data.context)} context`;
for (const d of data.domains) $("domain").add(new Option(d, d));
if (data.domains.length === 1) $("domain").hidden = true;
if (!multi) $("diff").remove();
if (!data.calibration) $("flagged").remove();
redraw();
if (count === 1) document.querySelector(".toggle").click();
$("fallback").hidden = true;
$("cards").classList.toggle("single", !multi);
$("app").hidden = $("export").hidden = false;
