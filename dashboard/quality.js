"use strict";
// Data quality: what the checks rejected, what that changes, and which stations reported when.

function drawChecks() {
  const total = DATA.issues.reduce((sum, one) => sum + one.hours, 0);
  byId("checks").replaceChildren(table(
    [text("check"), text("hours"), text("share")],
    DATA.issues.map(({ issue, hours }) => {
      const [name, meaning] = words("checks")[issue];
      const share = hours / total;
      return [[name, html("small", {}, meaning)], number(hours), share < 0.001 ? `< ${percent(0.001, 1)}` : percent(share, 1)];
    }),
  ));
}

function drawCleaning(city) {
  const rows = DATA.cleaning.filter((one) => one.city === city && one.clean_mean !== null);
  const change = (row) => Math.abs(row.naive_mean - row.clean_mean);
  const worst = rows.reduce((a, b) => (change(b) > change(a) ? b : a));
  byId("cleaning-note").textContent = change(worst) > 5
    ? text("cleaningNote", { year: worst.year, clean: number(worst.clean_mean), naive: number(worst.naive_mean) })
    : text("cleaningNoteSmall", { city: placeName(city) });
  byId("cleaning-legend").replaceChildren(legend([
    ["ring", "--faint", text("naive")], ["dot", "--reference", text("clean")],
  ]));
  const highest = Math.max(...rows.map((row) => Math.max(row.naive_mean, row.clean_mean)));
  const at = (value) => `${(value / highest) * 100}%`;
  byId("cleaning").replaceChildren(html("ul", { class: "bars pairs" }, rows.map((row) => {
    const [low, high] = [row.naive_mean, row.clean_mean].sort((a, b) => a - b);
    return html("li", {},
      html("span", { class: "bar-name" }, row.year),
      html("span", { class: "bar-track" },
        html("i", { class: "link", style: `left: ${at(low)}; width: ${at(high - low)}` }),
        html("i", { class: "ring", style: `left: ${at(row.naive_mean)}` }),
        html("i", { class: "point", style: `left: ${at(row.clean_mean)}` })),
      html("span", { class: "bar-value" }, change(row) < 0.5
        ? number(row.clean_mean)
        : `${number(row.naive_mean)} → ${number(row.clean_mean)}`));
  })));
}

const monthIndex = (iso) => Number(iso.slice(0, 4)) * 12 + Number(iso.slice(5, 7)) - 1;
const monthIso = (index) => `${Math.floor(index / 12)}-${twoDigits((index % 12) + 1)}-01`;

function drawCoverage(city) {
  const stations = DATA.stations.filter((one) => one.city === city);
  const history = (id) => DATA.station_months.find((one) => one.id === id);
  const reported = stations.filter((one) => history(one.id)).sort((a, b) =>
    history(a.id).start.localeCompare(history(b.id).start) || b.valid_days - a.valid_days);
  const from = Math.min(...reported.map((one) => monthIndex(history(one.id).start)));
  const to = Math.max(...reported.map((one) => monthIndex(history(one.id).start) + history(one.id).days.length - 1));
  const width = to - from + 1;

  byId("coverage-note").textContent = text("coverageNote", {
    count: stations.filter((one) => one.usable).length, total: stations.length,
  });
  byId("coverage-legend").replaceChildren(legend(
    words("coverageDays").map((name, i) => ["solid", `--days-${i + 1}`, name]),
  ));
  const cells = ({ start, days }) => days.map((count, i) => count > 0 && svg("rect", {
    class: `days-${count < 10 ? 1 : count < 20 ? 2 : 3}`,
    x: monthIndex(start) - from + i, width: 0.86, height: 1,
  }));
  const years = Array.from({ length: width }, (_, i) => from + i).filter((index) => index % 12 === 0);
  const list = html("ul", { class: "bars coverage" },
    html("li", { class: "years", "aria-hidden": "true" }, html("span", { class: "bar-name" }),
      html("span", { class: "bar-track" }, years.map((index) =>
        html("span", { style: `left: ${((index - from) / width) * 100}%` }, index / 12))),
      html("span", { class: "bar-value" })),
    reported.map((one) => html("li", { "data-station": one.id, class: one.usable ? "" : "unused" },
      html("span", { class: "bar-name" }, placeName(one.name), !one.usable && html("small", {}, text("notUsed"))),
      svg("svg", { class: "bar-track", viewBox: `0 0 ${width} 1`, preserveAspectRatio: "none" }, cells(history(one.id))),
      html("span", { class: "bar-value" }, text("totalDays", { days: number(one.valid_days) })))));
  byId("coverage").replaceChildren(list);
  describeOnHover(list, "svg.bar-track", (track, event) => {
    const { start, days } = history(Number(track.parentElement.dataset.station));
    const frame = track.getBoundingClientRect();
    const index = from + Math.floor(((event.clientX - frame.left) / frame.width) * width);
    const count = days[index - monthIndex(start)] ?? 0;
    return [date(monthIso(index), "month"), [[text("totalDays", { days: count ?? 0 }), ""]]];
  });
}

function drawSources() {
  byId("limits-note").textContent = text("limitsNote", LIMITS);
  byId("sources").replaceChildren(...words("sources").map(([kind, name, link, detail]) =>
    html("li", {}, html("strong", {}, `${kind}: `), html("a", { href: link }, name), ` (${detail})`)));
  byId("built").textContent = text("built", { built: DATA.built_at, count: number(DATA.readings.count) });
}
