"use strict";
// What the numbers mean, and how to look them up in data.js.

const DATA = window.VNAIR;
const CITIES = ["Hanoi", "Ho Chi Minh City"];

// µg/m³. Vietnam: QCVN 05:2023/BTNMT, since 2026-01-01. WHO: 2021 guideline.
const LIMITS = { day: 45, year: 25, who: 15 };
// Upper ends of the VN_AQI levels for a 24-hour mean of PM2.5; the sixth level has no end.
const LEVEL_ENDS = [25, 50, 80, 150, 250];

const levelOf = (pm25) => LEVEL_ENDS.filter((end) => pm25 > end).length;
const levelColour = (pm25) => `--color: var(--level-${levelOf(pm25) + 1})`;

// Days are counted as whole numbers since 1970, which makes gaps and steps simple.
const DAY = 864e5;
const toDay = (iso) => Date.parse(iso) / DAY;
const toIso = (day) => new Date(day * DAY).toISOString().slice(0, 10);
const todayInVietnam = () => Math.floor((Date.now() + 7 * 36e5) / DAY); // UTC+7 all year

const seriesOf = (city, source) =>
  DATA.series.find((one) => one.city === city && one.source === source);
const firstDay = (series) => toDay(series.start);
const lastDay = (series) => firstDay(series) + series.pm25.length - 1;
const valueOn = (series, day) => series?.pm25[day - firstDay(series)] ?? null;
const valuesBetween = (series, from, to) =>
  Array.from({ length: to - from + 1 }, (_, i) => valueOn(series, from + i));

const mean = (values) => {
  const valid = values.filter((value) => value !== null);
  return valid.length ? valid.reduce((sum, value) => sum + value, 0) / valid.length : null;
};

/** The name of a city or station in the language of the page. */
const placeName = (name) =>
  (language === "vi" && DATA.names.find((one) => one.name === name)?.name_vi) || name;
