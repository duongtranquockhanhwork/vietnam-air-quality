"use strict";
// Places: the map of stations with their ranking, and six cities in the CAMS model.

const SAME = 0.1; // within 10% of the other stations counts as the same

function differenceTone(difference) {
  if (difference === null) return "none";
  if (Math.abs(difference) < SAME) return "same";
  return `${difference < 0 ? "less" : "more"}${Math.abs(difference) >= 0.25 ? " strong" : ""}`;
}
const signed = (share) => (share > 0 ? "+" : share < 0 ? "−" : "") + percent(Math.abs(share));

function drawPlaces(city) {
  const stations = DATA.stations.filter((one) => one.city === city && one.usable)
    .map((one) => ({ ...one, ...DATA.positions.find((spot) => spot.id === one.id) }))
    .sort((a, b) => b.difference - a.difference);
  const compared = stations.some((one) => one.difference !== null);

  byId("places-note").textContent = compared
    ? text("placesNote")
    : text("placesNone", { city: placeName(city), count: stations.length });
  byId("places-legend").replaceChildren(compared ? legend([
    ["dot", "--more-strong", text("placesMore")], ["dot", "--same", text("placesSame")],
    ["dot", "--less-strong", text("placesLess")], ["diamond", "--faint", text("referenceKey")],
  ]) : "");

  const describe = (one) => [placeName(one.name), [
    one.difference !== null && [signed(one.difference), text("placesDays", { days: one.shared_days })],
    ["", text("placesPeriod", { first: date(one.first_day), last: date(one.last_day), days: number(one.valid_days) })],
  ].filter(Boolean)];
  const highlight = (id) => {
    for (const mark of document.querySelectorAll("#places [data-station]")) {
      mark.classList.toggle("active", mark.dataset.station === String(id));
    }
  };

  drawMap(byId("map"), city, stations);
  const widest = Math.max(...stations.map((one) => Math.abs(one.difference ?? 0)));
  byId("ranking").replaceChildren(...stations.map((one) => {
    const share = Math.abs(one.difference ?? 0) / widest * 50;
    return html("li", { "data-station": one.id, class: differenceTone(one.difference) },
      html("span", { class: "bar-name" }, placeName(one.name), one.kind === "reference" && key("diamond", "--faint")),
      compared && html("span", { class: "bar-track" }, html("i", {
        style: `width: ${share}%; ${one.difference < 0 ? "right" : "left"}: 50%`,
      })),
      html("span", { class: "bar-value" }, compared
        ? signed(one.difference)
        : text("totalDays", { days: number(one.valid_days) })));
  }));
  const places = byId("places");
  describeOnHover(places, "[data-station]", (target) => {
    highlight(target.dataset.station);
    return describe(stations.find((one) => String(one.id) === target.dataset.station));
  });
  places.addEventListener("pointerleave", () => highlight(null));
}

function drawMap(box, city, stations) {
  const map = window.BASEMAP[city];
  const scale = box.clientWidth / map.width;
  const kmPerDegree = 111.32;
  const middle = ((map.north - map.height / kmPerDegree / 2) * Math.PI) / 180;
  const spot = ({ lat, lon }) => [
    (lon - map.west) * Math.cos(middle) * kmPerDegree * scale, (map.north - lat) * kmPerDegree * scale,
  ];
  // Naming every station would cover the centre, so only the two ends of the ranking and the
  // US monitor get a label; the others show their name on hover and in the list.
  const labelled = stations.length < 6 ? stations : stations.filter((one, i) =>
    i < 2 || i >= stations.length - 2 || one.kind === "reference");

  const marks = stations.map((one) => {
    const [x, y] = spot(one);
    const shape = one.kind === "reference"
      ? svg("path", { d: `M${x} ${y - 9}l9 9l-9 9l-9 -9z` })
      : svg("circle", { cx: x, cy: y, r: 6.5 });
    return svg("g", { class: `station ${differenceTone(one.difference)}`, "data-station": one.id },
      svg("circle", { class: "target", cx: x, cy: y, r: 13 }), shape);
  });
  const spots = stations.map(spot);
  const names = labelled.map((one) => {
    const [x, y] = spot(one);
    const length = placeName(one.name).length * 6.6;
    // Places around the mark; the first one inside the map and clear of other stations wins.
    const places = [
      [x + 12, y + 4], [x - 12 - length, y + 4], [x - length / 2, y - 13], [x - length / 2, y + 21],
      [x + 8, y - 11], [x + 8, y + 19], [x - 8 - length, y - 11], [x - 8 - length, y + 19],
    ];
    const isFree = ([left, base]) => left > 4 && left + length < box.clientWidth - 4
      && !spots.some(([otherX, otherY]) => otherX > left - 7 && otherX < left + length + 7
        && Math.abs(otherY - base + 4) < 12);
    const [left, base] = places.find(isFree) ?? places[0];
    return svg("text", { class: "halo", x: left, y: base }, placeName(one.name));
  });
  const outline = { transform: `scale(${scale})`, "vector-effect": "non-scaling-stroke" };
  box.replaceChildren(svg("svg", {
    width: box.clientWidth, height: map.height * scale, role: "img", "aria-label": text("placesMap"),
  },
    map.land && svg("path", { class: "land", d: map.land, ...outline }),
    svg("path", { class: "map-water", d: map.water, ...outline }),
    map.limit && svg("path", { class: "city-limit", d: map.limit, ...outline }),
    names, marks, scaleBar(scale, map.height * scale, map.width > 40 ? 10 : 5)));
}

const scaleBar = (scale, height, km) => svg("g", { class: "scale-bar" },
  svg("path", { d: `M12 ${height - 18}v5h${km * scale}v-5` }),
  svg("text", { x: 16, y: height - 20 }, `${km} km`));

function drawCities() {
  const [{ first_day: from, last_day: to }] = DATA.city_model;
  byId("cities-note").textContent = text("citiesNote", { from: date(from, "month"), to: date(to, "month") });
  byId("cities").replaceChildren(barList(DATA.city_model.map((one) => ({
    name: placeName(one.city), value: one.pm25, text: number(one.pm25, 1), tone: "model",
  })), DATA.city_model[0].pm25));
}
