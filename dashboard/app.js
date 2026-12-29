"use strict";
// Draws the dashboard from window.VNAIR (dashboard/data.js). No libraries, no network calls.

const data = window.VNAIR;
const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
const RAMP = ["#cce3fd", "#b6d5f8", "#9dc8f7", "#84b9f3", "#6aabf1", "#519ced", "#338ced", "#257de0",
  "#2370cd", "#1b64be", "#1757ac", "#0f4a96", "#0e3d7e"];
const RANGES = { "90 days": 90, "1 year": 365, "All": Infinity };
const ISSUES = {
  valid: "Kept",
  sentinel: "Error code instead of a value (-999, -9999, 985)",
  before_move: "Sensor was still at its old address",
  stuck: "Same value for 8 hours or more",
  out_of_range: "Below -10 or above 900",
  spike: "One-hour jump above 250, over 4× its neighbours",
};
const state = { city: "Hanoi", range: "1 year" };
const $ = (id) => document.getElementById(id);
const byCity = (rows) => rows.filter((r) => r.city === state.city);
const pct = (x) => `${Math.round(x * 100)}%`;
const vnLimit = (day) => (day >= "2026-01-01" ? 45 : 50);
const longDate = (day) => {
  const [y, m, d] = day.split("-");
  return `${+d} ${MONTHS[m - 1]} ${y}`;
};

function el(tag, attrs = {}, ...children) {
  const svg = ["svg", "path", "rect", "text", "line", "circle", "g"].includes(tag);
  const node = svg ? document.createElementNS("http://www.w3.org/2000/svg", tag) : document.createElement(tag);
  for (const [key, value] of Object.entries(attrs)) node.setAttribute(key, value);
  node.append(...children);
  return node;
}

function show(id, ...nodes) { $(id).replaceChildren(...nodes); }

function hover(node, text) {
  const tip = $("tooltip");
  node.addEventListener("pointermove", (event) => {
    const content = typeof text === "function" ? text(event) : text;
    if (!content) return;
    tip.textContent = content;
    tip.hidden = false;
    const left = Math.min(event.clientX + 14, innerWidth - tip.offsetWidth - 8);
    tip.style.left = `${left}px`;
    tip.style.top = `${Math.max(8, event.clientY - tip.offsetHeight - 12)}px`;
  });
  node.addEventListener("pointerleave", () => { tip.hidden = true; });
}

function table(headers, rows, dim = () => false) {
  const cell = (tag, value, i) => el(tag, typeof rows[0]?.[i] === "number" ? { class: "num" } : {}, String(value ?? "–"));
  return el("table", {},
    el("thead", {}, el("tr", {}, ...headers.map((h, i) => cell("th", h, i)))),
    el("tbody", {}, ...rows.map((row) => el("tr", dim(row) ? { class: "dim" } : {}, ...row.map((v, i) => cell("td", v, i))))));
}

function legend(id, items) {
  show(id, ...items.map(([label, color, dash]) =>
    el("span", {}, el("i", { style: `border-color:var(--${color})`, class: dash ? "dash" : "" }), label)));
}

function switcher(id, options, key) {
  show(id, ...options.map((option) => {
    const button = el("button", { type: "button", "aria-pressed": state[key] === option }, option);
    button.addEventListener("click", () => { state[key] = option; render(); });
    return button;
  }));
}

/** Line chart with a crosshair. `series` holds { key, color }; gaps in the data stay gaps. */
function lineChart(id, rows, series, { width, height, xLabel, tip, limit }) {
  const box = { left: 34, right: 12, top: 10, bottom: 24 };
  const values = rows.flatMap((r) => series.map((s) => r[s.key])).filter((v) => v != null);
  const step = Math.max(...values) > 100 ? 50 : Math.max(...values) > 50 ? 20 : 10;
  const top = Math.ceil(Math.max(...values, limit ? 50 : 0) / step) * step;
  const x = (i) => box.left + (i / (rows.length - 1)) * (width - box.left - box.right);
  const y = (v) => height - box.bottom - (v / top) * (height - box.top - box.bottom);
  const svg = el("svg", { viewBox: `0 0 ${width} ${height}`, role: "img", "aria-label": $(id).parentElement.querySelector("h2").textContent });

  for (let v = 0; v <= top; v += step) {
    svg.append(el("line", { x1: box.left, x2: width - box.right, y1: y(v), y2: y(v), stroke: v ? "var(--grid)" : "var(--axis)" }),
      el("text", { x: box.left - 6, y: y(v) + 4, "text-anchor": "end" }, String(v)));
  }
  rows.forEach((row, i) => {
    const label = xLabel(row, i);
    if (label) svg.append(el("text", { x: x(i), y: height - 6, "text-anchor": "middle" }, label));
  });
  const path = (value) => {
    let d = "", pen = false;
    rows.forEach((row, i) => {
      const v = value(row);
      if (v == null) { pen = false; return; }
      d += `${pen ? "L" : "M"}${x(i).toFixed(1)} ${y(v).toFixed(1)}`;
      pen = true;
    });
    return d;
  };
  if (limit) svg.append(el("path", { d: path(limit), fill: "none", stroke: "var(--limit)", "stroke-width": 1.5, "stroke-dasharray": "5 4" }));
  for (const s of series) {
    svg.append(el("path", { d: path((r) => r[s.key]), fill: "none", stroke: `var(--${s.color})`, "stroke-width": 2, "stroke-linejoin": "round", "stroke-linecap": "round" }));
  }

  const cross = el("line", { y1: box.top, y2: height - box.bottom, stroke: "var(--axis)", visibility: "hidden" });
  const dots = series.map((s) => el("circle", { r: 4, fill: `var(--${s.color})`, stroke: "var(--surface)", "stroke-width": 2, visibility: "hidden" }));
  svg.append(cross, ...dots);
  hover(svg, (event) => {
    const bounds = svg.getBoundingClientRect();
    const px = ((event.clientX - bounds.left) / bounds.width) * width;
    const i = Math.round(((px - box.left) / (width - box.left - box.right)) * (rows.length - 1));
    const row = rows[Math.min(rows.length - 1, Math.max(0, i))];
    const cx = x(rows.indexOf(row));
    cross.setAttribute("x1", cx); cross.setAttribute("x2", cx); cross.setAttribute("visibility", "visible");
    dots.forEach((dot, k) => {
      const v = row[series[k].key];
      dot.setAttribute("visibility", v == null ? "hidden" : "visible");
      if (v != null) { dot.setAttribute("cx", cx); dot.setAttribute("cy", y(v)); }
    });
    return tip(row);
  });
  svg.addEventListener("pointerleave", () => [cross, ...dots].forEach((n) => n.setAttribute("visibility", "hidden")));
  show(id, svg);
}

function barChart(id, rows, { labelWidth, color, tip, format = (v) => v.toFixed(1), selected }) {
  const width = 540, rowHeight = 30, max = Math.max(...rows.map((r) => r.value));
  const svg = el("svg", { viewBox: `0 0 ${width} ${rows.length * rowHeight + 4}`, role: "img", "aria-label": $(id).parentElement.querySelector("h2").textContent });
  rows.forEach((row, i) => {
    const y = i * rowHeight + 5, length = (row.value / max) * (width - labelWidth - 50), x = labelWidth;
    const group = el("g", {},
      el("rect", { x: 0, y: y - 5, width, height: rowHeight, fill: "transparent" }),
      el("text", { x: x - 10, y: y + 14, "text-anchor": "end", class: selected?.(row) ? "ink" : "" }, row.label),
      el("path", { d: `M${x} ${y}h${length - 4}q4 0 4 4v12q0 4 -4 4h${4 - length}z`, fill: `var(--${color(row)})` }),
      el("text", { x: x + length + 8, y: y + 14, class: "ink" }, format(row.value)));
    if (tip) hover(group, tip(row));
    svg.append(group);
  });
  svg.append(el("line", { x1: labelWidth, x2: labelWidth, y1: 0, y2: rows.length * rowHeight, stroke: "var(--axis)" }));
  show(id, svg);
}

function renderTiles() {
  const measured = byCity(data.daily).filter((r) => r.measured != null);
  const year = measured.slice(-365);
  const last = measured.at(-1);
  const mean = year.reduce((sum, r) => sum + r.measured, 0) / year.length;
  const overVn = year.filter((r) => r.measured > vnLimit(r.day)).length;
  const overWho = year.filter((r) => r.measured > 15).length;
  const tile = (value, unit, label) => el("div", { class: "tile" }, el("b", {}, value, el("small", {}, unit)), el("span", {}, label));
  show("tiles",
    tile(last.measured.toFixed(1), " µg/m³", `Measured on ${longDate(last.day)}, ${last.stations} station${last.stations > 1 ? "s" : ""}`),
    tile(mean.toFixed(1), " µg/m³", `Mean of the last ${year.length} measured days`),
    tile(pct(overVn / year.length), " of those days", "Above Vietnam's 24-hour limit (45, or 50 before 2026)"),
    tile(pct(overWho / year.length), " of those days", "Above the WHO 24-hour guideline (15)"));
}

function renderTimeline() {
  const all = byCity(data.daily);
  const rows = all.slice(-Math.min(RANGES[state.range], all.length));
  const spacing = rows.length > 400 ? 3 : 1;
  const label = (row) => {
    const [y, m, d] = row.day.split("-").map(Number);
    if (rows.length < 100) return d === 1 || d === 15 ? `${d} ${MONTHS[m - 1]}` : "";
    return d === 1 && (m - 1) % spacing === 0 ? (m === 1 ? String(y) : MONTHS[m - 1]) : "";
  };
  const value = (v) => (v == null ? "no valid data" : `${v.toFixed(1)} µg/m³`);
  lineChart("timeline", rows, [{ key: "model", color: "orange" }, { key: "measured", color: "blue" }], {
    width: 1100, height: 300, xLabel: label, limit: (r) => vnLimit(r.day),
    tip: (r) => `${longDate(r.day)}\nMeasured: ${value(r.measured)}\nCAMS model: ${value(r.model)}`,
  });
  legend("timeline-legend", [["Measured, median of stations", "blue"], ["CAMS model", "orange"], ["Vietnam 24-hour limit", "limit", true]]);
  const m = byCity(data.model).find((r) => r.source === "local");
  $("timeline-note").textContent = `Over ${m.days} shared days the model averages ${m.model_mean.toFixed(1)} and the stations ${m.measured_mean.toFixed(1)} µg/m³; correlation ${m.correlation.toFixed(2)}. The last days of the model line are its own forecast.`;
  show("timeline-table", table(["Day", "Measured", "Model", "Stations"],
    all.slice(-30).reverse().map((r) => [longDate(r.day), r.measured?.toFixed(1), r.model.toFixed(1), r.stations])));
}

function renderHeatmap() {
  const rows = byCity(data.months);
  const names = { reference: "US monitor", local: "Local stations" };
  const width = 1100, left = 145, cw = (width - left) / 12, ch = 26;
  const svg = el("svg", { role: "img", "aria-label": "Monthly mean PM2.5 by year" });
  MONTHS.forEach((m, i) => svg.append(el("text", { x: left + cw * (i + 0.5), y: 12, "text-anchor": "middle" }, m)));
  let y = 20;
  for (const source of ["reference", "local"]) {
    svg.append(el("text", { x: 0, y: y + 17, class: "ink" }, names[source]));
    for (const year of [...new Set(rows.filter((r) => r.source === source).map((r) => r.year))]) {
      svg.append(el("text", { x: left - 10, y: y + 17, "text-anchor": "end" }, String(year)));
      for (const r of rows.filter((r) => r.source === source && r.year === year)) {
        const level = Math.min(RAMP.length - 1, Math.floor(r.pm25 / 7));
        const x = left + (r.month - 1) * cw;
        const cell = el("g", {},
          el("rect", { x: x + 1, y: y + 1, width: cw - 2, height: ch - 2, rx: 3, fill: RAMP[level] }),
          el("text", { x: x + cw / 2, y: y + 17, "text-anchor": "middle", style: `fill:${level > 6 ? "#fff" : "#191919"}` }, r.pm25.toFixed(0)));
        hover(cell, `${MONTHS[r.month - 1]} ${r.year}, ${names[source]}\n${r.pm25} µg/m³ over ${r.days} valid days`);
        svg.append(cell);
      }
      y += ch;
    }
    y += 12;
  }
  svg.setAttribute("viewBox", `0 0 ${width} ${y - 8}`);
  show("heatmap", svg);
}

function renderHours() {
  const rows = Array.from({ length: 24 }, (_, hour) => {
    const pick = (season) => byCity(data.hours).find((r) => r.hour === hour && r.season === season).pm25;
    return { hour, cool: pick("Nov-Apr"), warm: pick("May-Oct") };
  });
  const clock = (h) => `${String(h).padStart(2, "0")}:00`;
  lineChart("hours", rows, [{ key: "cool", color: "blue" }, { key: "warm", color: "aqua" }], {
    width: 540, height: 230, xLabel: (r) => (r.hour % 6 === 0 ? clock(r.hour) : ""),
    tip: (r) => `${clock(r.hour)}–${clock((r.hour + 1) % 24)}\nNov–Apr: ${r.cool.toFixed(1)}\nMay–Oct: ${r.warm.toFixed(1)} µg/m³`,
  });
  legend("hours-legend", [["November to April", "blue"], ["May to October", "aqua"]]);
}

function renderForecast() {
  const test = data.forecast.backtest[state.city];
  const years = test.by_year.map((r) => r.year);
  $("forecast-note").textContent = `Mean absolute error in µg/m³ at the US monitor, ${test.days} test days, ${years[0]}–${years.at(-1)}. Lower is better. Grey: baselines. Green: cannot be used live, because it is given tomorrow's real weather.`;
  const baselines = ["persistence", "mean7", "climatology"];
  barChart("scores", test.scores.map((s) => ({ ...s, value: s.mae })), {
    labelWidth: 255,
    color: (r) => (baselines.includes(r.model) ? "neutral" : r.model === "ridge_oracle" ? "aqua" : "blue"),
    tip: (r) => `${r.label}\nMAE ${r.mae.toFixed(2)}, RMSE ${r.rmse.toFixed(2)} µg/m³` +
      (r.model === "persistence" ? "" : `\n${pct(Math.abs(r.skill))} ${r.skill > 0 ? "less" : "more"} error than "tomorrow equals today"`) +
      (r.model === "ridge_oracle" ? "\nNot usable live: it sees tomorrow's weather" : ""),
  });
  show("latest", table(["Station", "Day", "Forecast", "80% range"],
    byCity(data.forecast.latest).map((r) => [r.station, longDate(r.for_day), +r.forecast.toFixed(0), `${r.low.toFixed(0)}–${r.high.toFixed(0)}`])));
}

function renderShared() {
  barChart("cities", data.cities.map((r) => ({ ...r, label: r.city, value: r.model })), {
    labelWidth: 130, color: () => "orange", selected: (r) => r.city === state.city,
    tip: (r) => `${r.city}\n${r.model} µg/m³, CAMS model`,
  });
  show("issues", table(["Result", "Hours"], data.issues.map((r) => [ISSUES[r.issue], r.hours.toLocaleString("en")])));
  show("stations", table(["Station", "Type", "First day", "Last day", "Valid days"],
    byCity(data.stations).map((r) => [r.name, r.kind, r.first_day, r.last_day, r.valid_days]), (row) => row[4] < 90));
  $("built").textContent = `${data.readings.n.toLocaleString("en")} PM2.5 readings in the warehouse. Page built ${data.generated_at}.`;
}

function render() {
  switcher("city-switch", ["Hanoi", "Ho Chi Minh City"], "city");
  switcher("range-switch", Object.keys(RANGES), "range");
  renderTiles();
  renderTimeline();
  renderHeatmap();
  renderHours();
  renderForecast();
  renderShared();
}

for (const id of ["timeline", "heatmap"]) $(id).classList.add("pan");
render();
