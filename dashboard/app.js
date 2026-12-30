"use strict";
// State, controls and redrawing. Every section has its own file with one draw function per chart.

const saved = (name) => { try { return localStorage.getItem(name); } catch { return null; } };
const save = (name, value) => { try { localStorage.setItem(name, value); } catch { /* private window */ } };
const asked = new URLSearchParams(location.search);

const CITY_KEYS = { hanoi: "Hanoi", hcmc: "Ho Chi Minh City" };
const state = { city: CITY_KEYS[asked.get("city") ?? saved("city")] ?? "Hanoi", range: "90", ahead: 0 };

function chooseLanguage() {
  const wanted = asked.get("lang") ?? saved("language") ?? navigator.language.slice(0, 2);
  return wanted in WORDS ? wanted : "en";
}

/** A group of buttons where one is pressed. options: [value, label] */
function drawSwitch(id, options, current, onChange) {
  byId(id).replaceChildren(...options.map(([value, label]) => html("button", {
    type: "button", "aria-pressed": value === current, "data-value": value,
    click: () => {
      onChange(value);
      byId(id).querySelector(`[data-value="${value}"]`).focus(); // the buttons were just replaced
    },
  }, label)));
}

function drawControls() {
  document.documentElement.lang = language;
  document.title = text("pageTitle");
  for (const element of document.querySelectorAll("[data-text]")) {
    element.textContent = text(element.dataset.text);
  }
  for (const element of document.querySelectorAll("[data-label]")) {
    element.setAttribute("aria-label", text(element.dataset.label));
  }
  const cityKeys = Object.entries(CITY_KEYS);
  drawSwitch("city-switch", CITIES.map((city) => [city, placeName(city)]), state.city, (city) => {
    state.city = city;
    save("city", cityKeys.find(([, name]) => name === city)[0]);
    startCity();
    draw();
  });
  drawSwitch("language-switch", [["vi", "VI"], ["en", "EN"]], language, (chosen) => {
    language = chosen;
    save("language", chosen);
    draw();
  });
  const years = [...calendarYears(state.city).keys()];
  drawSwitch("year-switch", years.map((year) => [year, year]), state.year, (year) => {
    state.year = year;
    draw();
  });
  drawSwitch("range-switch", [["90", text("range90")], ["365", text("range365")], ["all", text("rangeAll")]],
    state.range, (range) => { state.range = range; draw(); });
  drawSwitch("ahead-switch", [0, 1, 3].map((ahead) => [ahead, text(`ahead${ahead}`)]), state.ahead,
    (ahead) => { state.ahead = ahead; draw(); });
  drawThemeButton();
}

function drawThemeButton() {
  const root = document.documentElement;
  const isDark = () => (root.dataset.theme ?? (matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light")) === "dark";
  const button = byId("theme");
  const describe = () => button.setAttribute("aria-label", text(isDark() ? "toLight" : "toDark"));
  describe();
  button.onclick = () => {
    root.dataset.theme = isDark() ? "light" : "dark";
    save("theme", root.dataset.theme);
    describe();
  };
}

function startCity() {
  state.day = defaultDay(state.city);
  state.year = [...calendarYears(state.city).keys()][0];
  drawScene(byId("scene"), state.city);
}

function drawToday() {
  drawNow(state.city, state.day);
  drawStrip(state.city, state.day, (day) => {
    state.day = day;
    drawToday();
    document.querySelector(`#strip [data-day="${toIso(day)}"]`).focus();
  });
}

function draw() {
  const { city } = state;
  const isTested = DATA.outlook.cities[city]?.replay.by_ahead.length > 0;
  tooltip.hide();
  for (const element of document.querySelectorAll('#estimates, [href="#estimates"]')) {
    element.hidden = !isTested;
  }
  drawControls();
  drawToday();
  drawStaleNotice();
  drawTiles(city);
  drawCalendar(city, state.year);
  drawTrend(city, state.range);
  drawMonths(city);
  drawHours(city);
  drawPlaces(city);
  drawCities();
  if (isTested) {
    drawErrors(city);
    drawReplay(city, state.ahead);
  }
  drawBacktest(city);
  drawChecks();
  drawCleaning(city);
  drawCoverage(city);
  drawSources();
}

function start() {
  language = chooseLanguage();
  if (!DATA) {
    byId("main").replaceChildren(html("p", { class: "notice" }, text("missing")));
    return;
  }
  startCity();
  draw();
  // The line charts and the map are drawn for one width, so draw again when it changes.
  let width = innerWidth;
  addEventListener("resize", () => {
    if (innerWidth === width) return;
    width = innerWidth;
    requestAnimationFrame(draw);
  });
}

start();
