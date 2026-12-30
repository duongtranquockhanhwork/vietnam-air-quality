"use strict";
// The top of the page: the number of the day, the strip of two weeks and the four yearly figures.

const STRIP = { before: 10, after: 3 }; // days around today

/** One day of the strip: what was measured, or else what was estimated for it. */
function readDay(city, day) {
  const measured = seriesOf(city, "local");
  const value = valueOn(measured, day);
  if (value !== null) {
    return { day, value, stations: measured.stations[day - firstDay(measured)] };
  }
  const found = DATA.outlook.cities[city]?.days.find((one) => toDay(one.day) === day);
  return found ? { day, value: found.estimate, low: found.low, high: found.high } : { day, value: null };
}

/** The viewer's today if there is an estimate for it, otherwise the newest day that has a value. */
function defaultDay(city) {
  const today = todayInVietnam();
  if (readDay(city, today).value !== null) return today;
  const estimates = DATA.outlook.cities[city]?.days.map((one) => toDay(one.day)) ?? [];
  return estimates.find((day) => day === toDay(DATA.outlook.today)) ?? lastDay(seriesOf(city, "local"));
}

function drawNow(city, day) {
  const { value, stations, low, high } = readDay(city, day);
  const label = day === todayInVietnam() ? `${text("today")}, ${longDate(day)}` : longDate(day);
  const kind = value === null ? "noData" : low === undefined ? "measured" : "estimated";
  byId("now-city").textContent = placeName(city);
  byId("now-when").textContent = text(kind, { day: label });
  byId("now-value").textContent = value === null ? "–" : number(value);
  for (const id of ["now-level", "now-range", "now-compare", "now-advice"]) byId(id).replaceChildren();
  if (value === null) return;

  const level = levelOf(value);
  const times = (limit) => number(value / limit, 1);
  const verdict = value > LIMITS.day ? "aboveBoth" : value > LIMITS.who ? "belowVietnam" : "belowBoth";
  byId("now-level").append(
    html("i", { class: "key dot", style: levelColour(value) }),
    html("strong", {}, words("levels")[level]), html("span", {}, text("levelBy")),
  );
  byId("now-range").textContent = kind === "estimated"
    ? text("range", { low: number(low), high: number(high) })
    : text(stations > 1 ? "stationMean" : "stationOne", { count: stations });
  byId("now-compare").textContent = text(verdict, {
    vietnam: LIMITS.day, who: LIMITS.who, timesVietnam: times(LIMITS.day), timesWho: times(LIMITS.who),
  });
  byId("now-advice").textContent = words("advice")[level];
  setHaze(byId("scene"), value);
}

const longDate = (day) =>
  (language === "vi" ? date(toIso(day), "long").toLowerCase() : date(toIso(day), "long"));

function drawStrip(city, selected, onSelect) {
  // Around the day the page was built, or the last days with readings if nothing was estimated.
  const centre = DATA.outlook.cities[city]?.days.length
    ? toDay(DATA.outlook.today)
    : lastDay(seriesOf(city, "local")) - STRIP.after;
  const days = Array.from({ length: STRIP.before + STRIP.after + 1 }, (_, i) =>
    readDay(city, centre - STRIP.before + i));
  const highest = Math.max(60, ...days.map((one) => one.high ?? one.value ?? 0));
  const share = (value) => `${(value / highest) * 100}%`;

  byId("strip").replaceChildren(
    html("div", { class: "strip-limit", style: `--at: ${LIMITS.day / highest}` }),
    ...days.map(({ day, value, low, high }) => {
      const iso = toIso(day);
      const isToday = day === todayInVietnam();
      const shown = value === null ? "–" : number(value);
      const [, dayOfMonth, month] = date(iso, "day").match(/^(\d+)(.*)$/); // a phone has room for the day only
      return html("button", {
        type: "button", "data-day": iso, "aria-pressed": day === selected,
        class: `day ${low === undefined ? "" : "estimated"} ${isToday ? "today" : ""}`,
        style: value === null ? "" : levelColour(value),
        "aria-label": `${longDate(day)}: ${shown}`, click: () => onSelect(day),
      },
        html("span", { class: "day-value" }, shown),
        html("span", { class: "day-track" },
          value !== null && html("i", { class: "day-bar", style: `height: ${share(value)}` }),
          low !== undefined && html("i", {
            class: "day-range", style: `bottom: ${share(low)}; height: ${share(high - low)}`,
          })),
        html("span", { class: "day-name" }, isToday ? text("todayShort") : date(iso, "weekday")),
        html("span", { class: "day-date" }, dayOfMonth, html("span", { class: "day-month" }, month)));
    }),
  );
  const newest = date(toIso(lastDay(seriesOf(city, "local"))), "day");
  byId("strip-note").textContent = text("stripNote", { newest });
  byId("strip-legend").replaceChildren(
    legend([
      ["solid", "--soft", text("stripMeasured")], ["striped", "--soft", text("stripEstimated")],
      ["limit", "--limit", text("stripLimit", { limit: LIMITS.day })],
    ]),
    legend(words("levels").map((name, i) => ["dot", `--level-${i + 1}`, name])),
  );
}

function drawStaleNotice() {
  const newest = Math.max(...Object.values(DATA.outlook.cities).flatMap((city) =>
    city.days.map((one) => toDay(one.day))));
  byId("stale").hidden = todayInVietnam() <= newest;
  byId("stale").textContent = text("stale", { built: date(DATA.built_at.slice(0, 10)) });
}

function drawTiles(city) {
  const series = seriesOf(city, "local");
  const last = lastDay(series);
  const first = Math.max(last - 364, firstDay(series));
  const values = valuesBetween(series, first, last);
  const valid = values.filter((value) => value !== null);
  const average = mean(values);
  const worst = Math.max(...valid);
  const above = (limit) => valid.filter((value) => value > limit).length;
  const days = (limit) => text("tileDaysNote", {
    share: percent(above(limit) / valid.length), days: valid.length, limit,
  });
  const tiles = [
    [text("tileMean"), number(average, 1), text(average > LIMITS.year ? "tileMeanNote" : "tileMeanBelow", {
      times: number(average / LIMITS.year, 1), limit: LIMITS.year })],
    [text("tileVietnam"), number(above(LIMITS.day)), days(LIMITS.day)],
    [text("tileWho"), number(above(LIMITS.who)), days(LIMITS.who)],
    [text("tileWorst"), number(worst), text("tileWorstNote", {
      day: date(toIso(first + values.indexOf(worst))), level: words("levels")[levelOf(worst)] })],
  ];
  byId("tiles-note").textContent = text("tilesNote", { from: date(toIso(first)), to: date(toIso(last)) });
  byId("tiles").replaceChildren(...tiles.map(([name, value, note]) => html("div", { class: "tile" },
    html("h3", {}, name), html("p", { class: "tile-value" }, value), html("p", { class: "note" }, note))));
}
