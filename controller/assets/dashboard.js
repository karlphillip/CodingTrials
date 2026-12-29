"use strict";
const $ = id => document.getElementById(id);
const data = JSON.parse($("data").textContent);
const multi = data.runs.length > 1;
const selected = multi ? [0, 1] : [0];
const active = () => selected.map(index => data.runs[index]);
const pageSize = 10;
const stages = {direct: "First attempt", assisted: "After policy"};
let stage = "assisted", page = 0;
const esc = v => String(v).replaceAll("&", "&amp;").replaceAll("<", "&lt;")
  .replaceAll(">", "&gt;").replaceAll('"', "&quot;").replaceAll("'", "&#39;");
const pct = n => n.toFixed(2) + "%";
const num = n => n == null ? "Unknown" : n.toLocaleString("en-US");
const letter = i => "AB"[i];
const badge = i => `<span class="badge c${i}">${letter(i)}</span>`;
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
const rowsFor = id => selected.map(i => byProject[i].get(id));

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
  const picker = data.runs.length <= 2 ? esc(run.model) :
    `<select aria-label="Run ${letter(i)}" data-picker="${i}">${data.runs.map((r, k) =>
      `<option value="${k}" ${selected[i] === k ? "selected" : ""}>${esc(r.model)} · ${esc(r.label)}</option>`
    ).join("")}</select>`;
  return `<article class="card panel c${i}">
    <div class="card-head">${badge(i)}<div class="run"><h2>${picker}</h2><p>${esc(run.label)}</p></div></div>
    <div class="card-data">
     <div class="principal">
      <svg viewBox="0 0 42 42" aria-hidden="true">
       <circle cx="21" cy="21" r="17" pathLength="100" />
       <circle cx="21" cy="21" r="17" pathLength="100" stroke-dasharray="${score.score} 100" transform="rotate(-90 21 21)" />
      </svg>
      <div><strong>${pct(score.score)}</strong><small>${ratio(score)} ${score.attempts === 1 ? "trial" : "trials"} passed</small></div>
     </div>
     <div><b>${pct(run[other].score)}</b><small>${stages[other]}</small></div>
     <div><b>${score.reliable_projects}/${data.projects.length}</b><small>${data.repeats === 1 ? "Projects passed" : "All repeats"}</small></div>
     <div><b>${duration(run.active_s)}</b><small>Active time</small></div>
    </div>
  </article>`;
}

function plotDomains(runs) {
  const series = multi ? runs.map(r => r[stage]) : [runs[0].direct, runs[0].assisted];
  const colors = multi ? [0, 1] : [2, 0];
  const names = multi ? ["A", "B"] : Object.values(stages);
  $("domain-caption").textContent = multi ? stages[stage] : "Both stages";
  const keys = names.map((name, i) => `<span class="key c${colors[i]}">${name}</span>`);
  const groups = data.domains.map(d => [d, series.map(s => s.domains[d])]);
  const focused = data.domains.length === 1 && !data.smoke;
  $("domain-title").textContent = focused ? "Scores by difficulty" : "Domain scores";
  if (focused) {
    groups.length = 0;
    for (const level of ["Intermediate", "Advanced", "Expert", "Challenge"]) {
      const tasks = data.projects.filter(p => p.difficulty === level);
      if (!tasks.length) continue;
      const byLevel = series.map((_, i) => {
        const key = multi ? stage : ["direct", "assisted"][i];
        const trials = tasks.flatMap(p => rowsFor(p.id)[multi ? i : 0]);
        const solved = trials.filter(t => t[key].status === "pass").length;
        return {solved, attempts: trials.length, score: 100 * solved / trials.length};
      });
      groups.push([level, byLevel]);
    }
  }
  const items = groups.map(([domain, values]) => {
    const bars = values.map((value, i) => `<div class="line c${colors[i]}" title="${names[i]} · ${ratio(value)}">
      <div class="track"><div style="width:${value.score}%"></div></div>
      <b>${pct(value.score)}</b></div>`).join("");
    return `<div class="pair"><b>${esc(domain)}</b><div>${bars}</div><span class="difference">${delta(rate(values[1]) - rate(values[0]))}</span></div>`;
  });
  const a = series[0], b = series[1];
  $("bars").innerHTML = `<div class="legend">${keys.join("")}<span>${multi ? "B − A" : "Change"}</span></div>` + items.join("");
  $("chart-note").textContent = multi
    ? rate(b) === rate(a) ? `Both runs have the same domain-weighted score.` : `Across ${a.attempts} trials, B scored ${Math.abs(rate(b) - rate(a)).toFixed(2)} percentage points ${rate(b) >= rate(a) ? "above" : "below"} A.`
    : `First attempt · ${ratio(a)} passed. After policy · ${ratio(b)} passed.`;
}

function plotRepairs(runs) {
  const chart = runs.map((r, i) => {
    const {attempted, accepted, fixes} = r.repairs;
    if (!attempted) return `<div class="repair-line none">${badge(i)} No repairs attempted</div>`;
    const segments = [fixes, accepted - fixes, attempted - accepted];
    const widths = segments.map((count, k) =>
      `<span class="part p${k}" style="width:${100 * count / (attempted || 1)}%"></span>`);
    return `<div class="repair-line">${badge(i)}<div class="track">${widths.join("")}</div>
            <strong>${fixes}/${attempted} fixed</strong></div>`;
  });
  if (!multi && data.projects.length === 1 && !runs[0].repairs.attempted) {
    $("repair-chart").innerHTML = chart[0] +
      '<p class="note">The first answer passed development checks, so it was used for the final score.</p>';
    return;
  }
  const facts = [
    ["Repairs accepted", r => `${r.repairs.accepted} of ${r.repairs.attempted}`],
    ["Strict fixes", r => r.repairs.fixes],
    ["Regressions", r => r.repairs.regressions],
    ["Score change", r => delta(rate(r.assisted) - rate(r.direct))]
  ];
  $("repair-chart").innerHTML = `<div class="legend">${["Fixed", "Accepted, still failed", "Rejected"].map(
    (name, i) => `<span class="key p${i}">${name}</span>`).join("")}</div>${chart.join("")}
    <table class="facts"><thead><tr><th>Outcome</th>${runs.map((_, i) => `<th>${badge(i)}</th>`).join("")}</tr></thead>
    <tbody>${facts.map(([name, get]) => `<tr><td>${name}</td>${runs.map(r => `<td>${get(r)}</td>`).join("")}</tr>`).join("")}</tbody></table>`;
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
  $("observations").innerHTML = '<table class="facts"><thead><tr><th>Metric</th>' +
    runs.map((r, i) => '<th>' + badge(i) + ' ' + esc(r.label) + '</th>').join("") +
    '</tr></thead><tbody>' + names.map(([name, get]) => '<tr><td>' + name + '</td>' +
      runs.map(r => '<td>' + esc(get(r)) + '</td>').join("") + '</tr>').join("") + '</tbody></table>';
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
    return `<span class="${g.status === "pass" ? "good" : "bad"}">${esc(detail)}</span> · ${g.passed}/${g.total}`;
  }
  const lines = rowsFor(id).flatMap((trials, i) => trials.map(r => {
    const decision = !r.attempted ? "No repair" : r.selected === "repair" ? "Accepted" : "Rejected";
    const change = r.attempted ? esc(identical(r.same_reply)) + " / " + esc(identical(r.same_source)) : "—";
    const repair = r.attempted ? decision + " · " + esc(statusName(r.repair_status)) : decision;
    const counts = r.calls ? Object.values(r.calls).map(c => num(c.completion_tokens)).join(" / ") : "—";
    const seeds = Object.entries(r.requested_seeds || {}).map(([leg, seed]) =>
      `${leg} ${seed ?? "omitted"} / ${r.sampling[leg]?.seed ?? "unknown"}`).join(" · ");
    return `<tr><td>${badge(i)} Trial ${r.trial}</td><td>${grade(r.direct)}</td>
      <td>${repair}</td><td>${change}</td><td>${grade(r.assisted)}</td><td>${duration(r[stage].seconds)}</td><td>${esc(counts)}</td><td>${esc(seeds || "—")}</td></tr>`;
  }));
  const repeats = active().map((r, i) => {
    const group = r.repetition.projects[id];
    const label = v => v.distinct + " distinct / " + v.observed + " observed of " + v.requests;
    return badge(i) + " First replies · " + label(group.direct) + " · Repairs · " + label(group.repair);
  });
  return repeats.join("<br>") + `<table class="trials"><thead><tr><th>Run</th><th>First attempt</th><th>Repair · development</th><th>Reply / source</th>
    <th>After policy</th><th>Trial time</th><th>Tokens · first / repair</th><th>Seed · requested / reported</th></tr></thead><tbody>${lines.join("")}</tbody></table>`;
}

function projectRow(project) {
  const results = rowsFor(project.id).map(group => {
    const dots = group.map(row => {
      const label = `Trial ${row.trial} · ${statusName(row[stage].status)}`;
      return `<span title="${esc(label)}" class="dot ${passed(row) ? "ok" : "failed"}">${passed(row) ? "✓" : "×"}</span>`;
    });
    return `<td class="outcome"><span>${dots.join("")}</span> ${group.filter(passed).length}/${group.length}</td>`;
  });
  const id = esc(project.id);
  return `<tr><td><button class="toggle" aria-expanded="false" aria-controls="detail-${id}" data-project="${id}">
    <span class="arrow" aria-hidden="true">›</span><code>${id}</code><span>${esc(project.title)}</span>
    </button></td><td>${esc(project.domain)}</td><td>${language(project)}</td>
    <td>${esc(project.difficulty)}${(flags.get(project.id) || []).map(k => "<br><small>" + esc(statusName(k)) + "</small>").join("")}</td>${results.join("")}</tr>
    <tr id="detail-${id}" hidden><td colspan="${4 + results.length}"></td></tr>`;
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
    if (filter === "diff" && !groups[0].some((t, i) => passed(t) !== passed(groups[1][i]))) continue;
    if (filter === "budget" && !all.some(t => ["truncated","generation_timeout"].includes(t[stage].status))) continue;
    if (filter === "unchanged" && !all.some(t => t.same_reply)) continue;
    if (filter === "flagged" && !flags.get(p.id)?.length) continue;
    if (filter === "duplicate" && !active().some(r => {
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
  $("project-head").innerHTML = `<tr><th>Project</th><th>Domain</th><th>Language</th><th>Difficulty</th>
    ${selected.map((_, i) => `<th>${badge(i)} Passed</th>`).join("")}</tr>`;
  $("project-body").innerHTML = show.map(row => projectRow(row.p)).join("") ||
    `<tr><td colspan="${4 + selected.length}" class="empty">No projects match these filters.</td></tr>`;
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
  $("metrics").innerHTML = `<table class="facts"><thead><tr><th>Metric</th>${runs.map((_, i) =>
    `<th>${badge(i)}</th>`).join("")}</tr></thead><tbody>${rows.map(([name, get]) =>
      get ? `<tr><td>${esc(name)}</td>${runs.map(r => `<td>${esc(get(r))}</td>`).join("")}</tr>` :
      `<tr><th colspan="${1 + runs.length}">${name}</th></tr>`).join("")}</tbody></table>`;
  $("protocol").textContent = "Protocol " + data.protocol_id;
}

function comparisonOverview() {
  if (!multi) return;
  $("overview").hidden = false;
  $("overview-stage").textContent = stages[stage];
  const cell = g => `<td><span class="bar-score" title="${ratio(g)}" style="--score:${pct(g.score)}">${pct(g.score)}</span></td>`;
  const combined = data.domains.length > 1;
  const header = ["Run", ...data.domains, ...(combined ? ["Score"] : []), "All repeats", "Active time", "Tokens/s"];
  const rows = data.runs.map((r,k) => {
    const score = r[stage], slot = selected.indexOf(k);
    return `<tr><td>${slot < 0 ? "" : badge(slot)} ${esc(r.model)}<br><small>${esc(r.label)}</small></td>
      ${data.domains.map(d => cell(score.domains[d])).join("")}${combined ? cell(score) : ""}
      <td>${score.reliable_projects}/${data.projects.length}</td><td>${duration(r.active_s)}</td>
      <td>${metric(r.efficiency.completion_tokens_per_request_second)}</td></tr>`;
  });
  $("overview-table").innerHTML = '<table class="facts"><thead><tr>' +
    header.map(k => "<th>" + esc(k) + "</th>").join("") +
    "</tr></thead><tbody>" + rows.join("") + "</tbody></table>";
  const counts = [0,0,0,0];
  for (const project of data.projects) {
    const [a,b] = rowsFor(project.id);
    a.forEach((v,i) => counts[Number(passed(v)) + 2*Number(passed(b[i]))]++);
  }
  $("paired").textContent = `Matched trial positions · Both passed ${counts[3]} · A only ${counts[1]} · B only ${counts[2]} · Neither ${counts[0]}. Repeats share project inputs.`;
}

function redraw() {
  comparisonOverview();
  const runs = active();
  $("cards").innerHTML = runs.map(card).join("");
  plotDomains(runs);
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
$("cards").onchange = e => {
  const slot = Number(e.target.dataset.picker);
  const index = Number(e.target.value);
  if (index === selected[1 - slot]) selected[1 - slot] = selected[slot];
  selected[slot] = index;
  redraw();
  document.querySelector(`[data-picker="${slot}"]`).focus();
};
$("project-body").onclick = e => {
  const button = e.target.closest("[data-project]");
  if (!button) return;
  const row = $(button.getAttribute("aria-controls"));
  const opening = row.hidden;
  if (opening) row.cells[0].innerHTML = trialView(button.dataset.project);
  row.hidden = !opening;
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
