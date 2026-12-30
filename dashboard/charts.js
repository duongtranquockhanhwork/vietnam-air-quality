"use strict";
// Drawing helpers shared by every section. There is no chart library: line charts are SVG drawn at
// the real width of their box, so text keeps its size on a phone. Other charts are plain HTML.

const SVG_NS = "http://www.w3.org/2000/svg";

function fill(element, attributes, children) {
  for (const [name, value] of Object.entries(attributes)) {
    if (value === undefined || value === null || value === false) continue;
    if (typeof value === "function") element.addEventListener(name, value);
    else element.setAttribute(name, value);
  }
  element.append(...children.flat(Infinity).filter((child) => child || child === 0));
  return element;
}

const html = (tag, attributes = {}, ...children) =>
  fill(document.createElement(tag), attributes, children);
const svg = (tag, attributes = {}, ...children) =>
  fill(document.createElementNS(SVG_NS, tag), attributes, children);
const byId = (id) => document.getElementById(id);

const key = (kind, colour) => html("i", { class: `key ${kind}`, style: `--color: var(${colour})` });

/** items: [kind, colour variable, name] */
const legend = (items) => html("ul", { class: "legend" },
  items.map(([kind, colour, name]) => html("li", {}, key(kind, colour), name)));

const table = (head, rows) => html("div", { class: "scroll" }, html("table", { class: "numbers" },
  html("thead", {}, html("tr", {}, head.map((cell) => html("th", { scope: "col" }, cell)))),
  html("tbody", {}, rows.map(([first, ...rest]) => html("tr", {},
    html("th", { scope: "row" }, first), rest.map((cell) => html("td", {}, cell)))))));

/** One row per item: name, bar, value. The bars are plain boxes, so they resize by themselves. */
const barList = (rows, highest) => html("ul", { class: "bars" }, rows.map((row) =>
  html("li", { class: row.tone },
    html("span", { class: "bar-name" }, row.name, row.hint && html("small", {}, row.hint)),
    html("span", { class: "bar-track" }, row.value > 0 && html("i", { style: `width: ${(row.value / highest) * 100}%` })),
    html("span", { class: "bar-value" }, row.text))));

// ---- Tooltip: one for the whole page ----

const tooltip = {
  /** rows: [value, name, key] with the value first, because that is what people look for. */
  show(x, y, heading, rows) {
    const box = byId("tooltip");
    box.replaceChildren(html("p", {}, heading), ...rows.map(([value, name, mark]) =>
      html("div", {}, mark, value && html("strong", {}, value), html("span", {}, name))));
    box.hidden = false;
    const { width, height } = box.getBoundingClientRect();
    const left = x + 14 + width > innerWidth - 8 ? x - 14 - width : x + 14;
    box.style.left = `${Math.max(8, left)}px`;
    box.style.top = `${Math.min(Math.max(8, y - height / 2), innerHeight - height - 8)}px`;
  },
  hide() {
    byId("tooltip").hidden = true;
  },
};

/** Show a tooltip for the element under the mouse or finger. describe() returns [heading, rows]. */
function describeOnHover(container, selector, describe) {
  container.onpointermove = container.onpointerdown = (event) => {
    const target = event.target.closest(selector);
    const content = target && describe(target, event);
    if (content) tooltip.show(event.clientX, event.clientY, ...content);
    else tooltip.hide();
  };
  container.onpointerleave = tooltip.hide;
}

// ---- Line chart ----

/** Round steps from zero to just above the highest value. */
function steps(highest, wanted = 4) {
  const rough = highest / wanted;
  const power = 10 ** Math.floor(Math.log10(rough));
  const step = [1, 2, 5, 10].map((size) => size * power).find((size) => size >= rough);
  return Array.from({ length: Math.ceil(highest / step) + 1 }, (_, i) => i * step);
}

/** An SVG path through [x, y] points that lifts the pen at every null. */
function linePath(points) {
  return points.map((point, i) => {
    if (!point) return "";
    const spot = point.map((n) => n.toFixed(1)).join(" ");
    if (points[i - 1]) return `L${spot}`;
    return points[i + 1] ? `M${spot}` : `M${spot}L${spot}`; // a lone point becomes a dot
  }).join("");
}

/**
 * Lines that share one x axis, with one crosshair for all of them.
 *   series  [{ name, colour, values, dashFrom }], one value or null per x position
 *   band    { name, colour, low, high }
 *   xTicks  [{ at, label }]     limit { value, label }     mark { at, label }
 *   title   (index) => heading of the tooltip
 */
function lineChart(box, { label, height, series, band, xTicks, limit, mark, title, nameLines, digits = 0 }) {
  const count = series[0].values.length;
  const width = box.clientWidth;
  const showNames = nameLines && width > 640;
  const [left, right, top, bottom] = [34, width - (showNames ? 215 : 12), 22, height - 26];

  const every = [...series.flatMap((one) => one.values), ...(band?.high ?? []), limit?.value ?? 0];
  const marks = steps(Math.max(...every));
  const x = (index) => left + (index / (count - 1)) * (right - left);
  const y = (value) => bottom - (value / marks.at(-1)) * (bottom - top);
  const points = (values) => values.map((value, i) => (value === null ? null : [x(i), y(value)]));
  const line = (values, colour, dashed) => svg("path", {
    class: dashed ? "line dashed" : "line", d: linePath(points(values)), style: `--color: var(${colour})`,
  });

  const chart = svg("svg", { width, height, role: "img", "aria-label": label, tabindex: 0 },
    marks.map((value) => [
      svg("line", { class: value ? "grid" : "axis", x1: left, x2: right, y1: y(value), y2: y(value) }),
      svg("text", { x: left - 8, y: y(value) + 4, "text-anchor": "end" }, number(value)),
    ]),
    xTicks.map(({ at, label: name }) => svg("text", {
      x: x(at), y: height - 6,
      "text-anchor": x(at) > right - 14 ? "end" : x(at) < left + 14 ? "start" : "middle",
    }, name)),
    band && svg("path", {
      class: "band", style: `--color: var(${band.colour})`,
      d: `M${[...points(band.high), ...points(band.low).reverse()].map((p) => p.join(" ")).join("L")}Z`,
    }),
    mark && [
      svg("line", { class: "mark", x1: x(mark.at), x2: x(mark.at), y1: top, y2: bottom }),
      svg("text", { x: x(mark.at) - 5, y: top - 7, "text-anchor": "end" }, mark.label),
    ],
    limit && svg("line", { class: "limit", x1: left, x2: right, y1: y(limit.value), y2: y(limit.value) }),
    series.map(({ values, colour, dashFrom = count }) => [
      line(values.map((value, i) => (i <= dashFrom ? value : null)), colour),
      dashFrom < count && line(values.map((value, i) => (i >= dashFrom ? value : null)), colour, true),
    ]),
    limit && svg("text", { class: "halo", x: left + 6, y: y(limit.value) - 6 }, limit.label),
  );
  if (showNames) chart.append(...lineNames(series, x, y, right));
  box.replaceChildren(chart);
  addCrosshair(chart, { series, band, title, digits, x, y, top, bottom, count });
}

/** Names at the right end of the lines, moved apart where the lines end close together. */
function lineNames(series, x, y, right) {
  const names = series.map(({ name, values, colour }) => {
    const end = values.findLastIndex((value) => value !== null);
    return { name, colour, from: [x(end), y(values[end])], at: y(values[end]) };
  }).sort((a, b) => a.at - b.at);
  names.forEach((one, i) => { if (i) one.at = Math.max(one.at, names[i - 1].at + 18); });
  return names.map(({ name, colour, from, at }) => svg("g", { style: `--color: var(${colour})` },
    svg("circle", { class: "dot", cx: from[0], cy: from[1], r: 4 }),
    svg("text", { class: "line-name", x: right + 14, y: at + 4 }, name)));
}

function addCrosshair(chart, { series, band, title, digits, x, y, top, bottom, count }) {
  const line = svg("line", { class: "crosshair", y1: top, y2: bottom });
  const dots = series.map(({ colour }) =>
    svg("circle", { class: "dot", r: 4.5, style: `--color: var(${colour})` }));
  const layer = svg("g", { visibility: "hidden" }, line, dots);
  chart.append(layer);
  let index = count - 1;

  const show = (wanted) => {
    index = Math.min(Math.max(wanted, 0), count - 1);
    const found = series.map((one, i) => ({ ...one, value: one.values[index], dot: dots[i] }));
    line.setAttribute("x1", x(index));
    line.setAttribute("x2", x(index));
    for (const { value, dot } of found) {
      dot.setAttribute("visibility", value === null ? "hidden" : "inherit");
      if (value !== null) { dot.setAttribute("cx", x(index)); dot.setAttribute("cy", y(value)); }
    }
    layer.setAttribute("visibility", "visible");
    const rows = found.filter(({ value }) => value !== null)
      .map(({ value, name, colour }) => [number(value, digits), name, key("line", colour)]);
    if (band) rows.push([`${number(band.low[index])} – ${number(band.high[index])}`, band.name, key("area", band.colour)]);
    const frame = chart.getBoundingClientRect();
    tooltip.show(frame.left + x(index), frame.top + (top + bottom) / 2, title(index), rows);
  };
  const hide = () => { layer.setAttribute("visibility", "hidden"); tooltip.hide(); };

  chart.onpointermove = chart.onpointerdown = (event) => {
    const offset = event.clientX - chart.getBoundingClientRect().left;
    show(Math.round(((offset - x(0)) / (x(count - 1) - x(0))) * (count - 1)));
  };
  chart.onpointerleave = chart.onblur = hide;
  chart.onkeydown = (event) => {
    const move = { ArrowLeft: -1, ArrowRight: 1 }[event.key];
    if (!move) return;
    event.preventDefault();
    show(index + move);
  };
}

/** First days of months, thinned out so that their labels fit. */
function monthTicks(from, to, width) {
  const ticks = [];
  const spots = Math.max(2, Math.floor(width / 64));
  const gap = [1, 2, 3, 6, 12, 24].find((size) => (to - from) / 30.4 / size <= spots) ?? 36;
  for (let day = from; day <= to; day++) {
    const [year, month, dayOfMonth] = toIso(day).split("-").map(Number);
    if (dayOfMonth !== 1 || (month - 1) % Math.min(gap, 12) || (gap > 12 && year % (gap / 12))) continue;
    ticks.push({ at: day - from, label: month === 1 ? `${year}` : date(toIso(day), "monthName") });
  }
  return ticks;
}
