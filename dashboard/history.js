"use strict";
// Day by day: the calendar of one year, the line chart, the months and the hours.

const MONTHS = Array.from({ length: 12 }, (_, i) => i + 1);
const twoDigits = (n) => String(n).padStart(2, "0");

// ---- Calendar ----

/** For each year, the series with the most valid days: city stations or the US monitor. */
function calendarYears(city) {
  const years = new Map();
  for (const source of ["reference", "local"]) {
    const series = seriesOf(city, source);
    if (!series) continue;
    const days = new Map();
    series.pm25.forEach((value, i) => {
      if (value === null) return;
      const year = toIso(firstDay(series) + i).slice(0, 4);
      days.set(year, (days.get(year) ?? 0) + 1);
    });
    for (const [year, count] of days) {
      if (count >= 60 && count >= (years.get(year)?.count ?? 0)) years.set(year, { count, series });
    }
  }
  return new Map([...years].sort().reverse());
}

function drawCalendar(city, year) {
  const { series } = calendarYears(city).get(year);
  const byMonth = MONTHS.map((month) => {
    const from = toDay(`${year}-${twoDigits(month)}-01`);
    const length = new Date(Date.UTC(year, month, 0)).getUTCDate();
    return { from, values: valuesBetween(series, from, from + length - 1) };
  });
  byId("calendar-note").textContent = text("yearNote", {
    source: text(series.source === "local" ? "yearLocal" : "yearReference"),
  });

  const rows = byMonth.map(({ from, values }) => {
    const average = values.filter((v) => v !== null).length >= 15 ? mean(values) : null;
    return html("tr", {},
      html("th", {}, date(toIso(from), "monthName").replace("Tháng ", "Th ")),
      Array.from({ length: 31 }, (_, i) => {
        if (i >= values.length) return html("td", {});
        const value = values[i];
        return html("td", {
          class: value === null ? "empty" : "filled", "data-day": from + i,
          style: value === null ? "" : levelColour(value),
        });
      }),
      html("td", { class: "month-mean" }, average === null ? "" : number(average)));
  });
  const head = html("tr", {}, html("th", {}),
    Array.from({ length: 31 }, (_, i) => html("th", {}, i === 0 || (i + 1) % 5 === 0 ? i + 1 : "")),
    html("th", {}, text("monthMean")));
  const calendar = html("table", { class: "calendar", role: "img", "aria-label": `${text("yearTitle")}, ${year}` },
    html("thead", {}, head), html("tbody", {}, rows));
  byId("calendar").replaceChildren(calendar);
  describeOnHover(calendar, "[data-day]", ({ dataset }) => {
    const value = valueOn(series, Number(dataset.day));
    const row = value === null ? ["", text("empty")] : [
      number(value, 1), words("levels")[levelOf(value)], html("i", { class: "key dot", style: levelColour(value) }),
    ];
    return [longDate(Number(dataset.day)), [row]];
  });

  const valid = byMonth.flatMap(({ values }) => values).filter((value) => value !== null);
  const counts = words("levels").map((name, i) => ({
    name, value: valid.filter((value) => levelOf(value) === i).length, tone: `level level-${i + 1}`,
  }));
  byId("levels-title").textContent = text("daysPerLevel", { year });
  byId("levels").replaceChildren(barList(
    counts.map((row) => ({ ...row, text: number(row.value) })), Math.max(...counts.map((row) => row.value)),
  ));
  byId("calendar-table").replaceChildren(table(
    [text("month"), text("monthMean"), text("daysOver", { limit: LIMITS.day }), text("validDays")],
    byMonth.map(({ from, values }) => [
      date(toIso(from), "month"), mean(values) === null ? "–" : number(mean(values), 1),
      values.filter((value) => value > LIMITS.day).length, values.filter((value) => value !== null).length,
    ]),
  ));
}

// ---- Measured and modelled ----

const SOURCES = [["model", "--model"], ["reference", "--reference"], ["local", "--measured"]];

/** Means of seven days, empty when fewer than four of them have a value. */
const weekly = (values) => Array.from({ length: Math.ceil(values.length / 7) }, (_, i) => {
  const week = values.slice(i * 7, i * 7 + 7);
  return week.filter((value) => value !== null).length >= 4 ? mean(week) : null;
});

function drawTrend(city, range) {
  const everything = range === "all";
  const used = SOURCES.map(([source, colour]) => ({ source, colour, series: seriesOf(city, source) }))
    .filter(({ source, series }) => series && (everything || source !== "reference"));
  const local = seriesOf(city, "local");
  const from = everything
    ? Math.min(...used.map(({ series }) => firstDay(series)))
    : lastDay(local) - Number(range) + 1;
  const to = Math.max(...used.map(({ series }) => lastDay(series)));
  const today = toDay(DATA.built_at.slice(0, 10));

  const lines = used.map(({ source, colour, series }) => {
    const values = valuesBetween(series, from, to);
    return {
      name: text(source), colour, values: everything ? weekly(values) : values,
      dashFrom: source === "model" && !everything ? today - from : undefined,
    };
  });
  const box = byId("trend");
  const ticks = monthTicks(from, to, box.clientWidth - 50);
  lineChart(box, {
    label: text("trendTitle"), height: 300, series: lines,
    xTicks: everything ? ticks.map((tick) => ({ ...tick, at: tick.at / 7 })) : ticks,
    limit: { value: LIMITS.day, label: text("limitShort", { limit: LIMITS.day }) },
    mark: everything ? null : { at: today - from, label: text("today") },
    title: (i) => (everything
      ? text("weekOf", { day: date(toIso(from + i * 7)) })
      : longDate(from + i)),
  });
  byId("trend-legend").replaceChildren(
    legend(lines.map(({ name, colour }) => ["line", colour, name]).reverse()),
  );
  const fit = DATA.model.find((one) => one.city === city && one.source === "local");
  byId("trend-note").textContent = fit ? text("trendNote", {
    days: number(fit.days), city: placeName(city), error: number(fit.mean_abs_error, 1),
    model: number(fit.model_mean, 1), measured: number(fit.measured_mean, 1),
    correlation: number(fit.correlation, 2),
  }) : "";
  const model = seriesOf(city, "model");
  byId("trend-table").replaceChildren(table(
    ["", text("local"), text("model")],
    Array.from({ length: 30 }, (_, i) => lastDay(local) - i).map((day) => [
      date(toIso(day)), ...[local, model].map((series) => {
        const value = valueOn(series, day);
        return value === null ? "–" : number(value, 1);
      }),
    ]),
  ));
}

// ---- Months ----

const RAMP_ENDS = [15, 25, 35, 45, 60, 80]; // µg/m³, seven steps of one colour

function drawMonths(city) {
  const groups = ["local", "reference"].map((source) => {
    const months = DATA.months.filter((one) => one.city === city && one.source === source);
    const years = [...new Set(months.map((one) => one.year))].sort((a, b) => b - a);
    return html("tbody", {},
      html("tr", {}, html("th", { colspan: 13, class: "group" }, text(source))),
      years.map((year) => html("tr", {}, html("th", { scope: "row" }, year), MONTHS.map((month) => {
        const found = months.find((one) => one.year === year && one.month === month);
        if (!found) return html("td", { class: "empty" });
        const step = RAMP_ENDS.filter((end) => found.pm25 > end).length + 1;
        return html("td", { class: `ramp-${step}` }, number(found.pm25));
      }))));
  });
  byId("months").replaceChildren(html("table", { class: "months" },
    html("thead", {}, html("tr", {}, html("td", {}), MONTHS.map((month) => html("th", { scope: "col" }, month)))),
    groups));
  byId("months-legend").replaceChildren(html("div", { class: "ramp" }, text("less"),
    Array.from({ length: 7 }, (_, i) => html("i", { class: `ramp-${i + 1}` })), text("more")));
}

// ---- Hours ----

function drawHours(city) {
  const seasons = [["Nov-Apr", "winter", "--reference-deep"], ["May-Oct", "summer", "--reference"]];
  const lines = seasons.map(([season, name, colour]) => ({
    name: text(name), colour,
    values: DATA.hours.filter((one) => one.city === city && one.season === season).map((one) => one.pm25),
  }));
  const clock = (hour) => `${twoDigits(hour)}:00`;
  const winter = lines[0].values;
  lineChart(byId("hours"), {
    label: text("hoursTitle"), height: 260, series: lines, digits: 1,
    xTicks: [0, 6, 12, 18, 23].map((hour) => ({ at: hour, label: clock(hour) })), title: clock,
  });
  byId("hours-legend").replaceChildren(legend(lines.map(({ name, colour }) => ["line", colour, name])));
  byId("hours-note").textContent = text("hoursNote", {
    high: clock(winter.indexOf(Math.max(...winter))), low: clock(winter.indexOf(Math.min(...winter))),
  });
  byId("hours-table").replaceChildren(table(
    [text("hour"), ...lines.map((one) => one.name)],
    winter.map((_, hour) => [clock(hour), ...lines.map((one) => number(one.values[hour], 1))]),
  ));
}
