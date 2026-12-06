"use strict";

const COLORS = { smart: "#5FB3B3", lru: "#8FB8DE", lfu: "#DA7B93", grid: "#2F4454", muted: "rgba(248,250,252,.55)" };
const API = "";
const state = { workload: "mixed_phases", race: null, playground: null, toastTimer: null };
const $ = (selector, root = document) => root.querySelector(selector);
const $$ = (selector, root = document) => [...root.querySelectorAll(selector)];
const svgNode = (name, attrs = {}) => {
  const node = document.createElementNS("http://www.w3.org/2000/svg", name);
  for (const [key, value] of Object.entries(attrs)) node.setAttribute(key, String(value));
  return node;
};
const percent = value => `${(Number(value || 0) * 100).toFixed(1)}%`;
const shortPercent = value => `${Math.round(Number(value || 0) * 100)}%`;

async function api(path, options = {}) {
  const response = await fetch(`${API}${path}`, { cache: "no-store", ...options,
    headers: { "Content-Type": "application/json", ...(options.headers || {}) } });
  const data = await response.json();
  if (!response.ok) throw new Error(data.error || "The request could not be completed.");
  return data;
}
function showToast(message) {
  const toast = $("#toast");
  toast.textContent = message;
  toast.classList.add("show");
  clearTimeout(state.toastTimer);
  state.toastTimer = setTimeout(() => toast.classList.remove("show"), 2600);
}
function setBusy(button, busy, label) {
  if (!button) return;
  if (busy) {
    button.dataset.label = button.textContent;
    button.textContent = label;
    button.disabled = true;
  } else {
    button.textContent = button.dataset.label || button.textContent;
    button.disabled = false;
  }
}

function setupTabs() {
  $$(".tab").forEach(button => button.addEventListener("click", () => {
    $$(".tab").forEach(tab => tab.classList.toggle("active", tab === button));
    $$(".tab-panel").forEach(panel => {
      const active = panel.id === `panel-${button.dataset.tab}`;
      panel.classList.toggle("active", active);
      panel.hidden = !active;
    });
  }));
}

async function loadWorkloads() {
  const result = await api("/api/workloads");
  const root = $("#presets");
  root.replaceChildren();
  result.workloads.forEach(item => {
    const button = document.createElement("button");
    button.type = "button";
    button.className = "chip";
    button.textContent = item.title;
    button.dataset.workload = item.id;
    button.title = item.description;
    button.setAttribute("aria-pressed", "false");
    button.addEventListener("click", () => selectWorkload(item.id));
    root.append(button);
  });
  selectWorkload(state.workload);
}
function selectWorkload(name) {
  state.workload = name;
  $$(".chip", $("#presets")).forEach(chip => {
    const match = chip.dataset.workload === name;
    chip.classList.toggle("selected", match);
    chip.setAttribute("aria-pressed", String(match));
  });
}

function animateCount(node, target) {
  const start = performance.now(), duration = 720;
  const frame = now => {
    const progress = Math.min(1, (now - start) / duration);
    const eased = 1 - (1 - progress) ** 3;
    node.textContent = `${(target * eased).toFixed(1)}%`;
    if (progress < 1) requestAnimationFrame(frame);
  };
  requestAnimationFrame(frame);
}
function scoreCard(name, color, stats, note, winner) {
  const card = document.createElement("article");
  card.className = "card score-card";
  card.style.setProperty("--accent", color);
  const head = document.createElement("div"); head.className = "score-head";
  const title = document.createElement("h2"); title.textContent = name; head.append(title);
  if (winner) { const badge = document.createElement("span"); badge.className = "winner"; badge.textContent = "Winner"; head.append(badge); }
  const rate = document.createElement("div"); rate.className = "score-rate"; rate.textContent = "0.0%"; rate.style.color = color;
  animateCount(rate, Number(stats.hit_rate || 0) * 100);
  const meta = document.createElement("div"); meta.className = "score-meta"; meta.textContent = `${stats.hits.toLocaleString()} hits · ${stats.misses.toLocaleString()} misses`;
  const helper = document.createElement("p"); helper.className = "score-note"; helper.textContent = note;
  card.append(head, rate, meta, helper);
  return card;
}
function clearSvg(svg) { while (svg.firstChild) svg.removeChild(svg.firstChild); }
function tooltipRows(element, step, rows, clientX, wrap) {
  element.replaceChildren();
  const heading = document.createElement("span"); heading.className = "tooltip-step"; heading.textContent = `Request ${Number(step).toLocaleString()}`; element.append(heading);
  rows.forEach(([label, value, color]) => {
    const row = document.createElement("span"); row.className = "tooltip-row";
    const name = document.createElement("span"); name.textContent = label;
    const amount = document.createElement("strong"); amount.textContent = value; if (color) amount.style.color = color;
    row.append(name, amount); element.append(row);
  });
  const wrapRect = wrap.getBoundingClientRect();
  element.style.left = `${Math.max(4, Math.min(wrapRect.width - 165, clientX - wrapRect.left + 12))}px`;
  element.style.top = "9px"; element.classList.add("visible");
}
function drawChart(svg, series, options = {}) {
  clearSvg(svg);
  const width = 720, height = options.height || 250;
  const pad = { left: 38, right: 18, top: 15, bottom: 22 };
  const plotW = width - pad.left - pad.right, plotH = height - pad.top - pad.bottom;
  [0, .5, 1].forEach(tick => {
    const y = pad.top + plotH * (1 - tick);
    svg.append(svgNode("line", { x1: pad.left, y1: y, x2: width - pad.right, y2: y, stroke: COLORS.grid, "stroke-width": 1 }));
    const label = svgNode("text", { x: pad.left - 8, y: y + 3, "text-anchor": "end", class: "chart-label" });
    label.textContent = `${Math.round(tick * 100)}%`; svg.append(label);
  });
  const defs = svgNode("defs");
  series.forEach((item, index) => {
    if (!item.fillArea) return;
    const gradient = svgNode("linearGradient", { id: `${svg.id}-area-${index}`, x1: "0", x2: "0", y1: "0", y2: "1" });
    gradient.append(svgNode("stop", { offset: "0%", "stop-color": item.color, "stop-opacity": ".27" }));
    gradient.append(svgNode("stop", { offset: "100%", "stop-color": item.color, "stop-opacity": ".01" }));
    defs.append(gradient);
  });
  svg.append(defs);
  const maxIndex = Math.max(1, ...series.map(item => item.values.length - 1));
  if (options.phases) options.phases.forEach(phase => {
    const x = pad.left + (phase.start / Math.max(1, options.total - 1)) * plotW;
    if (phase.start > 0) svg.append(svgNode("line", { x1: x, y1: pad.top, x2: x, y2: height - pad.bottom,
      stroke: "#64748b", "stroke-width": 1, "stroke-dasharray": "3 5", opacity: .45 }));
  });
  series.forEach(item => {
    if (!item.values.length) return;
    const points = item.values.map((value, index) => {
      const x = pad.left + (index / maxIndex) * plotW;
      const y = pad.top + (1 - Math.max(0, Math.min(1, value))) * plotH;
      return [x, y];
    });
    const d = points.map((point, index) => `${index ? "L" : "M"}${point[0].toFixed(1)},${point[1].toFixed(1)}`).join(" ");
    if (item.fillArea && points.length > 1) {
      const areaD = `${d} L${points[points.length - 1][0]},${height - pad.bottom} L${points[0][0]},${height - pad.bottom} Z`;
      svg.append(svgNode("path", { d: areaD, fill: `url(#${svg.id}-area-${series.indexOf(item)})`, stroke: "none" }));
    }
    const line = svgNode("path", { d, fill: "none", stroke: item.color, "stroke-width": 2.5,
      "stroke-linejoin": "round", "stroke-linecap": "round", opacity: .95 });
    const length = line.getTotalLength(); line.style.strokeDasharray = `${length}`; line.style.strokeDashoffset = `${length}`;
    svg.append(line); requestAnimationFrame(() => { line.style.strokeDashoffset = "0"; });
    if (points.length) { const [x, y] = points[points.length - 1]; svg.append(svgNode("circle", { cx: x, cy: y, r: 3.5, fill: item.color, stroke: "#2F4454", "stroke-width": 2 })); }
  });
  if (options.tooltip && options.checkpoints?.length) {
    const crosshair = svgNode("line", { x1: pad.left, y1: pad.top, x2: pad.left, y2: height - pad.bottom,
      stroke: "#F8FAFC", "stroke-width": 1, "stroke-dasharray": "3 4", opacity: .65, visibility: "hidden" });
    svg.append(crosshair);
    const tip = $(options.tooltip), wrap = svg.parentElement;
    svg.onpointermove = event => {
      const rect = svg.getBoundingClientRect();
      const plotX = ((event.clientX - rect.left) / rect.width) * width;
      const ratio = Math.max(0, Math.min(1, (plotX - pad.left) / plotW));
      const index = Math.min(options.checkpoints.length - 1, Math.round(ratio * (options.checkpoints.length - 1)));
      const x = pad.left + (index / Math.max(1, options.checkpoints.length - 1)) * plotW;
      crosshair.setAttribute("x1", String(x)); crosshair.setAttribute("x2", String(x)); crosshair.setAttribute("visibility", "visible");
      tooltipRows(tip, options.checkpoints[index].step, options.tooltipRows(index), event.clientX, wrap);
    };
    svg.onpointerleave = () => { crosshair.setAttribute("visibility", "hidden"); tip.classList.remove("visible"); };
  }
}
function drawPhases(phases) {
  const root = $("#phase-labels"); root.replaceChildren();
  phases.forEach(phase => {
    const label = document.createElement("span"); label.textContent = phase.name; root.append(label);
  });
}
function updateTrust(smart, checkpoints) {
  const lru = Number(smart.w_lru || .5), lfu = Number(smart.w_lfu || .5);
  $("#trust-lru-label").textContent = shortPercent(lru); $("#trust-lfu-label").textContent = shortPercent(lfu);
  $("#trust-lru-bar").style.width = `${lru * 100}%`; $("#trust-lfu-bar").style.width = `${lfu * 100}%`;
  $("#lru-regrets").textContent = Number(smart.lru_regrets || 0).toLocaleString();
  $("#lfu-regrets").textContent = Number(smart.lfu_regrets || 0).toLocaleString();
  drawChart($("#trust-chart"), [
    { label: "Recent (LRU)", color: COLORS.lru, values: checkpoints.map(point => point.w_lru), fillArea: true },
    { label: "Popular (LFU)", color: COLORS.lfu, values: checkpoints.map(point => point.w_lfu), fillArea: true },
  ], { height: 190, checkpoints, tooltip: "#trust-tooltip", tooltipRows: index => [
    ["Recent (LRU)", percent(checkpoints[index].w_lru), COLORS.lru],
    ["Popular (LFU)", percent(checkpoints[index].w_lfu), COLORS.lfu],
    ["SmartCache hits", percent(checkpoints[index].smart_hit_rate), COLORS.smart],
  ] });
}
function renderRace(result) {
  state.race = result;
  const stats = result.final_stats, smart = stats.smart;
  const winner = smart.hit_rate > stats.lru.hit_rate && smart.hit_rate > stats.lfu.hit_rate;
  const board = $("#scoreboard"); board.replaceChildren(
    scoreCard("SmartCache (AI)", COLORS.smart, smart, "Learns which rule fits the traffic", winner),
    scoreCard("Recent Rule (LRU)", COLORS.lru, stats.lru, "Keeps recently used items", false),
    scoreCard("Popular Rule (LFU)", COLORS.lfu, stats.lfu, "Keeps most-used items", false));
  drawChart($("#hit-chart"), [
    { label: "SmartCache", color: COLORS.smart, values: result.checkpoints.map(point => point.smart_hit_rate), fillArea: true },
    { label: "Recent Rule", color: COLORS.lru, values: result.checkpoints.map(point => point.lru_hit_rate) },
    { label: "Popular Rule", color: COLORS.lfu, values: result.checkpoints.map(point => point.lfu_hit_rate) },
  ], { phases: result.phases, total: result.total_requests, checkpoints: result.checkpoints,
    tooltip: "#hit-tooltip", tooltipRows: index => [
      ["SmartCache", percent(result.checkpoints[index].smart_hit_rate), COLORS.smart],
      ["Recent Rule", percent(result.checkpoints[index].lru_hit_rate), COLORS.lru],
      ["Popular Rule", percent(result.checkpoints[index].lfu_hit_rate), COLORS.lfu],
    ] });
  drawPhases(result.phases);
  updateTrust(smart, result.checkpoints);
}
async function runRace() {
  const button = $("#run-race"); setBusy(button, true, "Running…");
  try {
    const result = await api("/api/simulate", { method: "POST", body: JSON.stringify({
      workload: state.workload, capacity: Number($("#capacity-slider").value), total_requests: 3000, seed: 42 }) });
    renderRace(result);
  } catch (error) { showToast(error.message); }
  finally { setBusy(button, false); }
}

function renderPlayground(data) {
  state.playground = data;
  const smart = data.smart;
  $("#pg-trust-lru").textContent = shortPercent(smart.w_lru); $("#pg-trust-lfu").textContent = shortPercent(smart.w_lfu);
  $("#pg-lru-regrets").textContent = Number(data.lru_regrets || 0).toLocaleString();
  $("#pg-lfu-regrets").textContent = Number(data.lfu_regrets || 0).toLocaleString();
  $("#pg-lru-bar").style.width = `${smart.w_lru * 100}%`; $("#pg-lfu-bar").style.width = `${smart.w_lfu * 100}%`;
  const grid = $("#slot-grid"); grid.replaceChildren();
  const configs = [
    ["smart", "SmartCache", COLORS.smart], ["lru", "Recent Rule (LRU)", COLORS.lru], ["lfu", "Popular Rule (LFU)", COLORS.lfu],
  ];
  configs.forEach(([key, label, color]) => {
    const info = data.caches[key], card = document.createElement("article");
    card.className = "card slot-card"; card.style.setProperty("--accent", color);
    const top = document.createElement("div"); top.className = "slot-top";
    const title = document.createElement("span"); title.className = "slot-title"; title.textContent = label;
    const rate = document.createElement("span"); rate.className = "slot-rate";
    const strong = document.createElement("strong"); strong.textContent = percent(info.hit_rate); rate.append(strong, document.createTextNode(" hit rate")); top.append(title, rate);
    const tiles = document.createElement("div"); tiles.className = "tiles";
    for (let i = 0; i < data.capacity; i++) {
      const item = info.items[i], changed = (data.last_changed_keys?.[key] || []).includes(item?.key);
      const removed = !item && (data.evicted?.[key] || []).length > 0;
      const tile = document.createElement("div"); tile.className = `tile${item ? " filled" : ""}${changed ? " changed" : ""}${removed ? " evicted" : ""}`;
      const num = document.createElement("span"); num.className = "tile-num"; num.textContent = String(i + 1); tile.append(num);
      if (item) {
        const value = document.createElement("span"); value.className = "tile-key"; value.textContent = item.key; value.title = item.key; tile.append(value);
        if (key !== "lru") { const freq = document.createElement("span"); freq.className = "frequency"; freq.textContent = `×${item.frequency}`; tile.append(freq); }
      } else { tile.setAttribute("aria-label", `Empty slot ${i + 1}`); }
      tiles.append(tile);
    }
    card.append(top, tiles); grid.append(card);
  });
  const strip = $("#request-strip"); strip.replaceChildren();
  if (!data.events.length) { const note = document.createElement("span"); note.className = "empty-state"; note.textContent = "No requests yet. Send a burst to get started."; strip.append(note); }
  data.events.forEach(event => {
    const entry = document.createElement("div"); entry.className = "request-event";
    const key = document.createElement("span"); key.className = "event-key"; key.textContent = event.key; key.title = event.key;
    const results = document.createElement("div"); results.className = "event-results";
    [["smart", "AI"], ["lru", "LRU"], ["lfu", "LFU"]].forEach(([engine, label]) => {
      const mark = document.createElement("span"); mark.className = event[`${engine}_hit`] ? "hit" : "miss";
      const dot = document.createElement("i"); dot.setAttribute("aria-hidden", "true");
      mark.append(dot, document.createTextNode(`${label} ${event[`${engine}_hit`] ? "HIT" : "MISS"}`)); results.append(mark);
    });
    entry.append(key, results); strip.append(entry);
  });
}
async function sendAction(action, extra = {}) {
  try {
    const data = await api("/api/playground/action", { method: "POST", body: JSON.stringify({ action, ...extra }) });
    renderPlayground(data);
  } catch (error) { showToast(error.message); }
}
async function resetPlayground() { await sendAction("reset", { capacity: 8 }); }

function renderChecks(report) {
  const grid = $("#checks-grid"); grid.replaceChildren();
  report.scenarios.forEach(item => {
    const card = document.createElement("article"); card.className = "card check-card";
    const head = document.createElement("div"); head.className = "check-head";
    const title = document.createElement("h3"); title.textContent = item.name;
    const badge = document.createElement("span"); badge.className = `badge ${item.passed ? "pass" : "fail"}`; badge.textContent = item.passed ? "PASS" : "FAIL";
    head.append(title, badge);
    const summary = document.createElement("p"); summary.textContent = item.summary;
    const time = document.createElement("span"); time.className = "check-time"; time.textContent = `${Number(item.latency_ms).toFixed(2)} ms`;
    card.append(head, summary, time); grid.append(card);
  });
  if (!report.passed) showToast(`${report.passed_count} of ${report.total} checks passed.`);
}
async function runChecks() {
  const button = $("#run-checks"); setBusy(button, true, "Checking…");
  try { renderChecks(await api("/api/verify", { method: "POST", body: "{}" })); }
  catch (error) { showToast(error.message); }
  finally { setBusy(button, false); }
}

function wireControls() {
  $("#run-race").addEventListener("click", runRace);
  $("#capacity-slider").addEventListener("input", event => { $("#capacity-value").textContent = `${event.target.value} slots`; });
  $$(".play-actions [data-action]").forEach(button => button.addEventListener("click", () => sendAction(button.dataset.action)));
  $("#reset-playground").addEventListener("click", resetPlayground);
  $("#custom-form").addEventListener("submit", event => {
    event.preventDefault(); const input = $("#custom-key");
    const key = input.value; input.value = ""; input.focus(); sendAction("custom_key", { key });
  });
  $("#run-checks").addEventListener("click", runChecks);
}

async function start() {
  setupTabs(); wireControls();
  try { await loadWorkloads(); await runRace(); }
  catch (error) { showToast(error.message); }
  try { renderPlayground(await api("/api/playground/state")); }
  catch (error) { showToast(error.message); }
}
document.addEventListener("DOMContentLoaded", start);
