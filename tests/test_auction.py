import pytest
from yarl import URL

from dc_item_linker.auction import AuctionHouse, Price, house_names, lowest_prices, merge
from dc_item_linker.config import _parse_auction
from dc_item_linker.links import Link, format_money, render_inline, render_list

URL_BAR = "https://www.wowhead.com/forever/item=12360"


def test_regular_auctions_use_buyout_per_unit_and_skip_bid_only():
    auctions = [
        {"item": {"id": 8180}, "quantity": 1, "buyout": 1500},
        {"item": {"id": 8180}, "quantity": 4, "buyout": 4000},  # 1000 per unit
        {"item": {"id": 8180}, "quantity": 2, "bid": 10},  # no buyout: not a price
        {"item": {"id": 99}, "quantity": 0, "buyout": 5},
    ]
    assert lowest_prices(auctions, "buyout") == {8180: Price(((1000, 4), (1500, 1)), 5)}


def test_commodities_use_unit_price():
    auctions = [
        {"item": {"id": 2589}, "quantity": 14, "unit_price": 125},
        {"item": {"id": 2589}, "quantity": 6, "unit_price": 110},
    ]
    assert lowest_prices(auctions, "unit_price") == {2589: Price(((110, 6), (125, 14)), 20)}


def test_keeps_the_three_cheapest_price_levels():
    auctions = [{"item": {"id": 1}, "quantity": 1, "unit_price": unit} for unit in (50, 10, 40, 30, 20)]
    assert lowest_prices(auctions, "unit_price") == {1: Price(((10, 1), (20, 1), (30, 1)), 5)}


def test_sellers_at_the_same_price_form_one_level():
    """As in game: four sellers at 189c are one row "189c, 18 units", not three of the three cheapest prices."""
    auctions = [{"item": {"id": 2447}, "quantity": q, "unit_price": p}
                for p, q in ((189, 5), (189, 4), (190, 20), (189, 6), (189, 3), (191, 25), (192, 7))]
    assert lowest_prices(auctions, "unit_price") == {2447: Price(((189, 18), (190, 20), (191, 25)), 70)}


def test_regular_stacks_at_the_same_unit_price_form_one_level():
    auctions = [
        {"item": {"id": 7}, "quantity": 1, "buyout": 100},
        {"item": {"id": 7}, "quantity": 5, "buyout": 500},  # also 100 per unit
        {"item": {"id": 7}, "quantity": 2, "buyout": 300},
    ]
    assert lowest_prices(auctions, "buyout") == {7: Price(((100, 6), (150, 2)), 8)}


def test_reference_price_ignores_a_single_bait_listing():
    price = Price(((1, 1), (1000, 1), (1100, 1),), 3)  # scammer lists one unit for 1 copper
    assert price.unit == 1
    assert price.reference == 1000
    assert Price(((900, 1), (1000, 1),), 2).reference == 950
    assert Price(((900, 1),), 1).reference == 900


def test_merge_keeps_three_cheapest_levels_and_sums_quantity():
    merged = merge({1: Price(((10, 1), (12, 1)), 2)}, {1: Price(((8, 1), (11, 1), (15, 1)), 3), 2: Price(((5, 1),), 1)})
    assert merged == {1: Price(((8, 1), (10, 1), (11, 1)), 5), 2: Price(((5, 1),), 1)}


def test_merge_joins_equal_prices_into_one_level():
    merged = merge({1: Price(((10, 2), (12, 1)), 3)}, {1: Price(((10, 5), (20, 1)), 6)})
    assert merged == {1: Price(((10, 7), (12, 1), (20, 1)), 9)}


def test_house_names_from_index():
    index = {"_links": {}, "auctions": [
        {"key": {"href": "x"}, "name": {"en_US": "Horde Auction House"}, "id": 113},
        {"key": {"href": "y"}, "name": "Blackwater Auction House", "id": 116},
    ]}
    assert house_names(index) == {113: "Horde Auction House", 116: "Blackwater Auction House"}


def make_house(responses: dict[str, dict | None]) -> tuple[AuctionHouse, list[str]]:
    house = AuctionHouse(None, "id", "secret", "eu", 2, 113, refresh_seconds=60)
    requested = []

    async def fake_get(url: URL, retry=True):
        requested.append(str(url))
        return responses[str(url)]

    house._get = fake_get
    return house, requested


BASE = "https://eu.api.blizzard.com/data/wow/ruleset/2/auctions/113"


async def test_refresh_follows_commodities_link_and_merges():
    house, requested = make_house({
        BASE: {"auctions": [{"item": {"id": 1}, "quantity": 1, "buyout": 900}],
               "commodities": {"href": f"{BASE}/commodities?namespace=dynamic-forever-eu"}},
        f"{BASE}/commodities?namespace=dynamic-forever-eu": {"auctions": [
            {"item": {"id": 2}, "quantity": 3, "unit_price": 50}]},
    })
    assert not house.ready
    await house.refresh()
    assert house.ready
    assert house.price(1) == Price(((900, 1),), 1)
    assert house.price(2) == Price(((50, 3),), 3)
    assert house.price(3) is None
    assert requested == [BASE, f"{BASE}/commodities?namespace=dynamic-forever-eu"]


async def test_not_modified_keeps_previous_prices():
    house, _ = make_house({BASE: {"auctions": [{"item": {"id": 1}, "quantity": 1, "buyout": 900}]}})
    await house.refresh()
    house._get = make_house({BASE: None})[0]._get  # 304 Not Modified
    await house.refresh()
    assert house.price(1) == Price(((900, 1),), 1)


async def test_empty_house_is_ready_without_prices():
    house, _ = make_house({BASE: {"id": 112, "name": "Alliance"}})  # metadata only, no auctions array
    await house.refresh()
    assert house.ready and house.price(1) is None


@pytest.mark.parametrize("copper, text", [(0, "0c"), (5, "5c"), (12345, "1g 23s 45c"), (1_000_000, "100g"), (10_050, "1g 50c")])
def test_format_money(copper, text):
    assert format_money(copper) == text


def test_list_shows_price_or_not_listed():
    links = [
        Link("Arcanite Bar", "Arcanite Bar", URL_BAR, priced=True, price=Price(((12345, 7),), 7)),
        Link("Thing", "Thing", "u", priced=True),
        Link("Other", "Other", "v"),  # no AH data
    ]
    assert render_list(links) == (
        f"[Arcanite Bar]({URL_BAR}) · AH: 1g 23s 45c ×7 (7 listed)\n"
        "[Thing](u) · AH: not listed\n"
        "[Other](v)"
    )


def test_inline_appends_price():
    link = Link("Arcanite Bar", "Arcanite Bar", URL_BAR, priced=True, price=Price(((500, 1),), 1))
    assert render_inline("got [Arcanite Bar]?", [link]) == f"got [Arcanite Bar](<{URL_BAR}>) (AH: 5s)?"


def test_auction_config_is_off_without_house():
    assert _parse_auction({}) is None


def test_auction_config_requires_credentials():
    with pytest.raises(SystemExit):
        _parse_auction({"AH_HOUSE_ID": "113"})


def test_auction_config_defaults():
    config = _parse_auction({"AH_HOUSE_ID": "113", "BLIZZARD_CLIENT_ID": "a", "BLIZZARD_CLIENT_SECRET": "s3cr3t"})
    assert (config.house_id, config.region, config.ruleset, config.refresh_minutes) == (113, "eu", 2, 20)
    assert config.history_days == 14
    assert "s3cr3t" not in repr(config)


async def test_identical_snapshot_is_recorded_once():
    recorded = []

    class FakeHistory:
        def record(self, ts, prices):
            recorded.append(prices)

    snapshot = {BASE: {"auctions": [{"item": {"id": 1}, "quantity": 1, "buyout": 900}]}}
    house, _ = make_house(snapshot)
    house._history = FakeHistory()
    await house.refresh()
    await house.refresh()  # server without Last-Modified: same data downloaded again
    assert len(recorded) == 1
