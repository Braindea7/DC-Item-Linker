from dc_item_linker.auction import Price
from dc_item_linker.history import DAY, PriceHistory, Verdict, sparkline, summarize
from dc_item_linker.links import Link, render_inline, render_list

NOW = 1_800_000_000.0
HOUR = 3600


def hourly(prices_per_day: list[int], hours: int = 4) -> list[tuple[int, int]]:
    """Snapshots for consecutive days ending today, `hours` per day, oldest day first."""
    rows = []
    for back, price in enumerate(reversed(prices_per_day)):
        rows += [(int(NOW - back * DAY - h * HOUR), price) for h in range(hours)]
    return rows


def test_summary_of_two_weeks():
    rows = hourly([100] * 7 + [120] * 7)
    stats = summarize(rows, Price(((80, 1),), 3), NOW, days=14)
    assert stats.days == 14
    assert (stats.median, stats.low, stats.high) == (110, 100, 120)
    assert stats.daily == (100,) * 7 + (120,) * 7
    assert stats.verdict is Verdict.GOOD
    assert round(stats.change, 2) == -0.27


def test_verdict_thresholds():
    rows = hourly([100] * 5)
    assert summarize(rows, Price(((100, 1),), 1), NOW, 14).verdict is Verdict.NORMAL
    assert summarize(rows, Price(((115, 1),), 1), NOW, 14).verdict is Verdict.HIGH
    assert summarize(rows, Price(((85, 1),), 1), NOW, 14).verdict is Verdict.GOOD


def test_no_verdict_with_little_data_or_when_not_listed():
    assert summarize(hourly([100], hours=3), Price(((50, 1),), 1), NOW, 14).verdict is None
    assert summarize(hourly([100] * 5), None, NOW, 14).verdict is None
    assert summarize([], Price(((50, 1),), 1), NOW, 14) is None


def test_days_without_listing_stay_empty():
    rows = [(int(NOW - 2 * DAY), 50), (int(NOW), 70)]
    assert summarize(rows, None, NOW, 14).daily == (50, None, 70)


def test_sparkline():
    assert sparkline((10, 20, None, 30)) == "▁▅·█"
    assert sparkline((5, 5)) == "▁▁"
    assert sparkline(()) == ""


def test_database_round_trip_and_retention():
    history = PriceHistory(":memory:", days=14)
    history.record(int(NOW - DAY), {1: Price(((100, 1),), 5), 2: Price(((7, 1),), 1)})
    history.record(int(NOW - DAY), {1: Price(((100, 1),), 5)})  # same snapshot again: stored once
    history.record(int(NOW), {1: Price(((80, 1),), 2)})
    stats = history.stats(1, Price(((80, 1),), 2), now=NOW)
    assert stats.daily == (100, 80) and (stats.low, stats.high) == (80, 100)
    assert history.stats(1, None, now=NOW + 20 * DAY) is None  # outside the window
    assert history.stats(3, None, now=NOW) is None


def test_database_stores_three_prices_and_uses_their_median():
    history = PriceHistory(":memory:", days=14)
    history.record(int(NOW), {1: Price(((1, 1), (100, 1), (110, 1),), 3), 2: Price(((50, 1), (60, 1),), 2)})
    assert history.stats(1, None, now=NOW).median == 100  # the 1-copper bait listing is no spike
    assert history.stats(2, None, now=NOW).median == 55


def test_verdict_uses_reference_price_not_bait_listing():
    rows = hourly([100] * 5)
    assert summarize(rows, Price(((1, 1), (100, 1), (105, 1),), 3), NOW, 14).verdict is Verdict.NORMAL


def test_list_shows_price_levels_with_units():
    link = Link("Bar", "Bar", "u", priced=True, price=Price(((80, 2), (95, 5), (10_000, 1)), 12))
    assert render_list([link]) == "[Bar](u) · AH: 80c ×2, 95c ×5, 1g ×1 (12 listed)"


def test_list_shows_history_line():
    stats = summarize(hourly([100] * 7 + [120] * 7), Price(((80, 3),), 3), NOW, 14)
    link = Link("Bar", "Bar", "u", priced=True, price=Price(((80, 3),), 3), stats=stats)
    assert render_list([link]) == (
        "[Bar](u) · AH: 80c ×3 (3 listed)\n"
        "-# 14d ▁▁▁▁▁▁▁███████ · median 1s 10c · low 1s · high 1s 20c · 🟢 good price (-27%)"
    )


def test_inline_shows_verdict_only():
    stats = summarize(hourly([100] * 5), Price(((100, 1),), 1), NOW, 14)
    link = Link("Bar", "Bar", "u", priced=True, price=Price(((100, 1),), 1), stats=stats)
    assert render_inline("[Bar]", [link]) == "[Bar](<u>) (AH: 1s 🟡 normal price (+0%))"


def test_inline_shows_only_cheapest_level():
    link = Link("Bar", "Bar", "u", priced=True, price=Price(((80, 2), (95, 5), (10_000, 1)), 8))
    assert render_inline("[Bar]", [link]) == "[Bar](<u>) (AH: 80c)"
    assert render_inline("[Bar]", [Link("Bar", "Bar", "u", priced=True)]) == "[Bar](<u>) (AH: not listed)"


def test_history_line_waits_for_two_days_but_verdict_shows_early():
    one_day = summarize(hourly([100], hours=12), Price(((80, 3),), 3), NOW, 14)  # 12 snapshots, today only
    assert one_day.days == 1 and one_day.verdict is Verdict.GOOD
    link = Link("Bar", "Bar", "u", priced=True, price=Price(((80, 3),), 3), stats=one_day)
    assert render_list([link]) == "[Bar](u) · AH: 80c ×3 (3 listed) · 🟢 good price (-20%)"

    few = summarize(hourly([100], hours=3), Price(((80, 3),), 3), NOW, 14)  # no verdict yet
    link = Link("Bar", "Bar", "u", priced=True, price=Price(((80, 3),), 3), stats=few)
    assert render_list([link]) == "[Bar](u) · AH: 80c ×3 (3 listed)"

    two_days = summarize(hourly([100, 100], hours=6), Price(((80, 3),), 3), NOW, 14)
    link = Link("Bar", "Bar", "u", priced=True, price=Price(((80, 3),), 3), stats=two_days)
    assert render_list([link]).splitlines()[1].startswith("-# 2d ")
