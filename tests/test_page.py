"""Open the dashboard in a real browser, straight from the disk.

Needs:  pip install -e ".[dev,page]"  and  playwright install chromium
Set CHROME_PATH to use a browser that is already installed instead.
"""

import json
import os
import re

import pytest

from vnair.config import DASHBOARD_DATA

playwright = pytest.importorskip("playwright.sync_api", reason="playwright is not installed")

URL = (DASHBOARD_DATA.parent / "index.html").as_uri()
DATA = json.loads(
    DASHBOARD_DATA.read_text(encoding="utf-8").removeprefix("window.VNAIR = ").rstrip(";\n")
)
TODAY = DATA["outlook"]["today"]
DESKTOP, PHONE = (1280, 900), (360, 740)


@pytest.fixture(scope="module")
def browser():
    with playwright.sync_playwright() as driver:
        yield driver.chromium.launch(executable_path=os.environ.get("CHROME_PATH"))


@pytest.fixture
def open_page(browser):
    """Open the dashboard as if on a given day. Fails the test if the page logs an error."""
    problems, contexts = [], []

    def open_page(query="?lang=en", size=DESKTOP, scheme="light", today=TODAY):
        context = browser.new_context(
            viewport={"width": size[0], "height": size[1]}, color_scheme=scheme
        )
        contexts.append(context)
        page = context.new_page()
        page.on("pageerror", lambda error: problems.append(str(error)))
        page.on("console", lambda line: line.type == "error" and problems.append(line.text))
        page.clock.set_fixed_time(f"{today}T09:00:00+07:00")
        page.goto(URL + query)
        return page

    yield open_page
    for context in contexts:
        context.close()
    assert problems == []


@pytest.mark.parametrize("city", ["hanoi", "hcmc"])
@pytest.mark.parametrize("language", ["en", "vi"])
@pytest.mark.parametrize(("size", "scheme"), [(DESKTOP, "light"), (PHONE, "dark")])
def test_everything_is_drawn_and_fits(open_page, city, language, size, scheme):
    page = open_page(f"?city={city}&lang={language}", size, scheme)
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    text = page.inner_text("body")
    assert not re.search(r"undefined|NaN|Infinity|\bnull\b|\bfalse\b|[{}]", text)
    empty = page.evaluate("""
        [...document.querySelectorAll("main [id]:not([hidden])")].filter((element) =>
            !element.childNodes.length).map((element) => element.id)""")
    assert empty == []


def test_both_languages_have_the_same_texts_and_placeholders(open_page):
    result = open_page().evaluate("""
        Object.values(WORDS).map((words) => Object.fromEntries(
            Object.entries(words).map(([key, value]) => {
                const names = JSON.stringify(value).match(/{\\w+}/g);
                return [key, [...new Set(names)].sort()];
            })))""")
    assert result[0] == result[1]


def test_page_opens_on_the_estimate_for_today(open_page):
    page = open_page()
    [today] = [d for d in DATA["outlook"]["cities"]["Hanoi"]["days"] if d["day"] == TODAY]
    assert page.inner_text("#now-value") == str(round(today["estimate"]))
    assert page.inner_text("#now-when").startswith("Estimate for today")
    assert page.is_hidden("#stale")


def test_choosing_a_measured_day_updates_the_number(open_page):
    page = open_page()
    day = page.locator("#strip .day:not(.estimated)").last
    day.click()
    assert page.inner_text("#now-value") == day.locator(".day-value").inner_text()
    assert page.inner_text("#now-when").startswith("Measured on")
    assert page.locator('#strip [aria-pressed="true"]').count() == 1


def test_day_after_the_build_shows_the_estimate_made_for_it(open_page):
    page = open_page(today=DATA["outlook"]["cities"]["Hanoi"]["days"][-1]["day"])
    assert page.inner_text("#now-when").startswith("Estimate for today")
    assert page.is_hidden("#stale")


def test_old_page_says_that_it_is_old(open_page):
    page = open_page(today="2030-01-01")
    assert page.is_visible("#stale")
    assert "today" not in page.inner_text("#now-when")


def test_city_without_estimates_still_works(open_page):
    page = open_page()
    page.evaluate("DATA.outlook.cities = {}; startCity(); draw()")
    assert page.inner_text("#now-when").startswith("Measured on")
    assert page.is_hidden("#estimates")
    assert page.locator("#strip .estimated").count() == 0


def test_switches_change_the_page_and_are_remembered(open_page):
    page = open_page(query="")
    page.click('#language-switch [data-value="vi"]')
    page.click('#city-switch [data-value="Ho Chi Minh City"]')
    page.click("#theme")
    page.reload()
    assert page.inner_text("#now-city") == "TP. Hồ Chí Minh"
    assert page.get_attribute("html", "lang") == "vi"
    assert page.get_attribute("html", "data-theme") == "dark"


def test_line_charts_answer_to_the_keyboard(open_page):
    page = open_page()
    page.focus("#trend svg")
    page.keyboard.press("ArrowLeft")
    first = page.inner_text("#tooltip")
    page.keyboard.press("ArrowLeft")
    assert first and page.inner_text("#tooltip") != first
    page.keyboard.press("Tab")
    assert page.is_hidden("#tooltip")


def test_page_without_data_explains_what_to_do(browser):
    page = browser.new_page()
    page.route("**/data.js", lambda route: route.abort())
    page.goto(URL + "?lang=en")
    assert "vnair run" in page.inner_text("main")
    page.close()
