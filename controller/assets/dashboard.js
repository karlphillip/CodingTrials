"use strict";
const $ = id => document.getElementById(id);
const data = JSON.parse($("data").textContent);
const multi = data.runs.length > 1;
const pair = [0, 1];
const pageSize = 10;
const stages = {direct: "First attempt", assisted: "After policy"};
let stage = "assisted", page = 0;
const esc = v => String(v).replaceAll("&", "&amp;").replaceAll("<", "&lt;")
  .replaceAll(">", "&gt;").replaceAll('"', "&quot;").replaceAll("'", "&#39;");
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
  return `<article class="card panel c${i}">
    <div class="card-head">${badge(i)}<div class="run"><h2>${esc(run.model)}</h2><p>${esc(run.label)}</p></div></div>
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
      return `<div class="line ${color}" title="${ratio(value)} trials passed">${id}
        <div class="track"><div style="width:${value.score}%"></div></div>
        <b>${pct(value.score)}</b></div>`;
    });
    return `<div class="pair"><b>${esc(name)}</b><div>${bars.join("")}</div></div>`;
  };
  const levels = ["Intermediate", "Advanced", "Expert", "Challenge"]
    .filter(level => data.projects.some(p => p.difficulty === level));
  const split = levels.length > 1;
  const showDomains = data.domains.length > 1 || !split;
  const groups = showDomains ? data.domains.map(d =>
    group(d, series.map(([i, k]) => runs[i][k].domains[d]))) : [];
  $("domain-title").textContent = showDomains ? "Domain scores" : "Scores by difficulty";
  if (split) {
    if (showDomains) groups.push("<h3>Scores by difficulty</h3>");
    for (const level of levels) {
      const tasks = data.projects.filter(p => p.difficulty === level);
      groups.push(group(level, series.map(([i, k]) => levelScore(tasks, i, k))));
    }
  }
  $("bars").classList.toggle("two-stages", !multi);
  $("bars").innerHTML = groups.join("");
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
  const legend = label => `<div class="plot-key">${runs.map((r, i) =>
    `<span title="${esc(r.model)}">${badge(i)} ${label(r)}</span>`).join("")}</div>`;
  if (axes >= 3) {
    const xy = (i, radius) => {
      const a = i * 2 * Math.PI / axes;
      return [220 + radius * Math.sin(a), 128 - radius * Math.cos(a)];
    };
    const points = score => data.domains.map((d, i) => xy(i, score(d))).join(" ");
    const rings = [25, 50, 75, 100].map(level =>
      `<polygon class="gridline" points="${points(() => level)}"/>`);
    const labels = data.domains.map((d, i) => {
      const [x, y] = xy(i, 100), [tx, ty] = xy(i, i % 2 && axes === 4 ? 143 : 117);
      return `<line class="gridline" x1="220" y1="128" x2="${x}" y2="${y}"/>
        <text x="${tx}" y="${ty + 4}" text-anchor="middle">${esc(d)}</text>`;
    });
    const layers = runs.map((r, i) => {
      const domain = r[stage].domains;
      const title = data.domains.map(d => d + " " + pct(domain[d].score)).join(" · ");
      return `<polygon class="series c${i}" points="${points(d => domain[d].score)}">
        <title>${letter(i)} · ${esc(title)}</title></polygon>`;
    });
    $("radar").innerHTML = `<svg viewBox="0 0 440 256" role="img" aria-label="Domain scores from 0 to 100 percent in 25 point steps">
      ${rings.join("")}${labels.join("")}${layers.join("")}</svg>` + legend(r => pct(r[stage].score) + " overall");
  }

  const speed = r => r.efficiency.completion_tokens_per_request_second;
  const known = runs.map(speed).filter(Number.isFinite);
  const top = Math.ceil(Math.max(1, ...known) / 4) * 4;
  const grid = [0, 1, 2, 3, 4].map(t => {
    const x = 52 + t * 88, y = 214 - t * 48;
    return `<line class="gridline" x1="52" x2="404" y1="${y}" y2="${y}"/>
      <text x="44" y="${y + 4}" text-anchor="end">${t * 25}%</text>
      <text x="${x}" y="232" text-anchor="middle">${num(top * t / 4)}</text>`;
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
    return `<g class="point c${i}">
      <title>${letter(i)} · ${pct(r[stage].score)} · ${metric(speed(r))} tokens/s</title>
      <line x1="${x}" y1="${y}" x2="${lx}" y2="${ly}" stroke="var(--color)"/>
      <circle cx="${x}" cy="${y}" r="3.5"/>
      <circle cx="${lx}" cy="${ly}" r="10"/><text x="${lx}" y="${ly + 4}" text-anchor="middle">${letter(i)}</text></g>`;
  });
  $("scatter").innerHTML = (known.length
    ? `<svg viewBox="0 0 440 256" role="img" aria-label="Score against whole-run throughput">
       ${grid.join("")}${marks.join("")}<text x="228" y="253" text-anchor="middle">Completion tokens / request second</text></svg>`
    : "<p>Throughput unavailable for all runs.</p>") +
    legend(r => `${pct(r[stage].score)} · ${Number.isFinite(speed(r)) ? metric(speed(r)) + " tok/s" : "Unknown speed"}`);
}

function heatmap(runs) {
  $("matrix").hidden = false;
  const head = data.projects.map(p => `<th scope="col" title="${esc(p.title)}">${esc(p.id)}</th>`);
  const rows = runs.map((r, i) => {
    const cells = data.projects.map(p => {
      const group = byProject[i].get(p.id);
      const n = group.filter(passed).length;
      return `<td title="${esc(r.model)} · ${esc(p.id)} · ${n}/${group.length}"
        class="${!n ? "failed" : n === group.length ? "ok" : "partial"}">${n}</td>`;
    });
    return `<tr><th scope="row">${badge(i)}</th>${cells.join("")}</tr>`;
  });
  $("heat").innerHTML = `<table><thead><tr><th>Run</th>${head.join("")}</tr></thead><tbody>${rows.join("")}</tbody></table>`;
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
  $("resource-bars").innerHTML = metrics.map(([label, get, format]) => {
    const values = runs.map(get);
    const peak = Math.max(0, ...values.filter(Number.isFinite));
    const lines = values.map((v, i) => {
      const known = Number.isFinite(v);
      return `<div class="line c${i}">${badge(i)}
        <div class="track" ${known ? "" : 'style="visibility:hidden"'}><div style="width:${peak && known ? 100 * v / peak : 0}%"></div></div>
        <b>${known ? format(v) : "Unknown"}</b></div>`;
    });
    return `<div><h3>${label}</h3>${lines.join("")}</div>`;
  }).join("");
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
  const repeats = data.runs.map((r, i) => {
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
  $("project-head").innerHTML = `<tr><th>Project</th><th>Domain</th><th>Language</th><th>Difficulty</th>
    ${data.runs.map((_, i) => `<th>${badge(i)} Passed</th>`).join("")}</tr>`;
  $("project-body").innerHTML = show.map(row => projectRow(row.p)).join("") ||
    `<tr><td colspan="${4 + data.runs.length}" class="empty">No projects match these filters.</td></tr>`;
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
    const score = r[stage];
    return `<tr><td>${badge(k)} ${esc(r.model)}<br><small>${esc(r.label)}</small></td>
      ${data.domains.map(d => cell(score.domains[d])).join("")}${combined ? cell(score) : ""}
      <td>${score.reliable_projects}/${data.projects.length}</td><td>${duration(r.active_s)}</td>
      <td>${metric(r.efficiency.completion_tokens_per_request_second)}</td></tr>`;
  });
  $("overview-table").innerHTML = '<table class="facts"><thead><tr>' +
    header.map(k => "<th>" + esc(k) + "</th>").join("") +
    "</tr></thead><tbody>" + rows.join("") + "</tbody></table>";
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
  return `<div class="scroll"><table class="facts"><thead><tr>
    <th>Comparison</th><th>Gap</th><th>95% exploratory interval</th>
    <th>Project W / T / L</th><th>Evidence limits</th>
    </tr></thead><tbody>${rows.join("")}</tbody></table></div>`;
}

function statRow(label, result, sign = 1) {
  const wins = sign === 1 ? result.wins : result.losses;
  const losses = sign === 1 ? result.losses : result.wins;
  const warnings = result.warnings.map(key => esc(limits[key] || key));
  return `<tr><td>${label}</td><td>${delta(result.delta_pp * sign)}</td>
    <td>${ppRange(result.interval95_pp, sign)}</td><td>${wins} / ${result.ties} / ${losses}</td>
    <td>${warnings.join(" · ") || "—"}</td></tr>`;
}

function pairStats() {
  const stats = data.statistics;
  if (!stats) return;
  const [a, b] = pair;
  const p = stats.stages[stage].pairs.find(x => x.a === Math.min(a, b) && x.b === Math.max(a, b));
  const sign = a === p.a ? 1 : -1;
  const rows = data.domains.length === 1
    ? [statRow(esc(data.domains[0]), p.overall, sign)]
    : [statRow("All domains", p.overall, sign),
       ...data.domains.map(d => statRow(esc(d), p.domains[d], sign))];
  const o = p.leave_one_out;
  const notes = [`Omitting one project at a time · ${o.evaluated}/${data.projects.length} omissions evaluated.`];
  if (o.evaluated) notes.push(`Gap range ${ppRange(o.delta_range_pp, sign)}.`);
  if (o.reversals.length) notes.push(`Omitting any one of these reverses the lead — ${o.reversals.map(esc).join(", ")}.`);
  if (o.ties.length) notes.push(`Omitting any one of these creates a tie — ${o.ties.map(esc).join(", ")}.`);
  $("analysis").innerHTML = statTable(rows) + `<p class="note">${notes.join(" ")}</p>`;
}

function distribution() {
  if (!data.statistics) return;
  $("variation").hidden = false;
  const stats = data.statistics.stages[stage];
  const scores = stats.runs.map((r, i) => {
    const range = r.rank_range_without_one;
    return `<tr><td>${badge(i)}</td><td>${r.repeat_scores.map(pct).join(" · ")}</td>
      <td>${r.passed_repeats_histogram.join(" / ")}</td>
      <td>${r.reliable_projects}/${data.projects.length}</td><td>${r.rank}</td>
      <td>${range ? range.join("–") : "Unavailable"}</td></tr>`;
  });
  const bins = Array.from({length: data.repeats + 1}, (_, i) => i).join(" / ");
  $("distribution").innerHTML = `<table class="facts"><thead><tr>
    <th>Run</th><th>Score per repeat</th><th>Projects passing ${bins}</th>
    <th>All repeats</th><th>Rank</th><th>Rank after one omission</th></tr></thead>
    <tbody>${scores.join("")}</tbody></table>`;
  $("all-pairs").innerHTML = stats.pairs.length < 2 ? "" :
    statTable(stats.pairs.map(p => statRow(badge(p.b) + " − " + badge(p.a), p.overall)));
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
  $("cards").innerHTML = runs.map(card).join("");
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
