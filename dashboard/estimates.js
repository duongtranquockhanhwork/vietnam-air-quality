"use strict";
// How good the estimates are: error by day, a replay next to real values, and an experiment.

function aheadName(ahead) {
  if (ahead === 0) return text("today");
  if (Math.abs(ahead) === 1) return text(ahead < 0 ? "beforeOne" : "afterOne");
  return text(ahead < 0 ? "before" : "after", { n: Math.abs(ahead) });
}

function drawErrors(city) {
  const rows = DATA.outlook.cities[city].replay.by_ahead;
  const today = rows.find((row) => row.ahead === 0);
  const lines = [
    ["persistence", "--faint", "persistence_mae"], ["camsAlone", "--model", "cams_mae"],
    ["estimate", "--ink", "estimate_mae"],
  ].map(([name, colour, field]) => ({ name: text(name), colour, values: rows.map((row) => row[field]) }));
  const box = byId("errors");
  const short = box.clientWidth < 560;
  lineChart(box, {
    label: text("errorTitle"), height: 280, series: lines, digits: 1, nameLines: true,
    xTicks: rows.map((row, at) => ({ at, label: aheadName(row.ahead) }))
      .filter((_, i) => !short || i % 3 === 0),
    title: (i) => aheadName(rows[i].ahead),
  });
  byId("errors-legend").replaceChildren(legend(lines.map(({ name, colour }) => ["line", colour, name])));
  byId("errors-note").textContent = text("errorNote", {
    days: today.days, city: placeName(city),
    estimate: number(today.estimate_mae, 1), persistence: number(today.persistence_mae, 1),
  });
  byId("errors-table").replaceChildren(table(["", ...lines.map((one) => one.name)],
    rows.map((row, i) => [aheadName(row.ahead), ...lines.map((one) => number(one.values[i], 1))])));
}

function drawReplay(city, ahead) {
  const replay = DATA.replay.find((one) => one.city === city && one.ahead === ahead);
  const quality = DATA.outlook.cities[city].replay.by_ahead.find((row) => row.ahead === ahead);
  const lines = [
    { name: text("local"), colour: "--measured", values: replay.actual },
    { name: text("estimate"), colour: "--ink", values: replay.estimate },
  ];
  const band = { name: text("likely"), colour: "--ink", low: replay.low, high: replay.high };
  const box = byId("replay");
  const from = toDay(replay.day[0]);
  lineChart(box, {
    label: text("replayTitle"), height: 280, series: lines, band,
    xTicks: monthTicks(from, toDay(replay.day.at(-1)), box.clientWidth).map(({ at, label }) => ({
      at: replay.day.findIndex((day) => toDay(day) >= from + at), label,
    })),
    title: (i) => longDate(toDay(replay.day[i])),
  });
  byId("replay-legend").replaceChildren(legend([
    ...lines.map(({ name, colour }) => ["line", colour, name]), ["area", band.colour, band.name],
  ]));
  byId("replay-note").textContent = text("replayNote", { coverage: percent(quality.range_coverage) });
  byId("replay-table").replaceChildren(table(
    ["", text("local"), text("estimate"), text("likely")],
    replay.day.map((day, i) => [date(day), number(replay.actual[i], 1), number(replay.estimate[i], 1),
      `${number(replay.low[i])} – ${number(replay.high[i])}`]).reverse().slice(0, 30),
  ));
}

function drawBacktest(city) {
  const { days, scores } = DATA.forecast.backtest[city];
  const baselines = ["persistence", "mean7", "climatology"];
  byId("backtest-note").textContent = text("backtestNote", { days: number(days) });
  byId("backtest").replaceChildren(barList(scores.map(({ model, mae }) => ({
    name: words("backtestModels")[model], value: mae, text: number(mae, 1),
    hint: model === "ridge_oracle" ? text("oracle") : null,
    tone: model === "ridge_oracle" ? "oracle" : baselines.includes(model) ? "baseline" : "reference",
  })), Math.max(...scores.map((one) => one.mae))));
  const gains = DATA.forecast.transfer.map((one) => one.skill);
  byId("backtest-transfer").textContent = gains.length ? text("backtestTransfer", {
    count: gains.length, from: percent(Math.min(...gains)), to: percent(Math.max(...gains)),
  }) : "";
}
