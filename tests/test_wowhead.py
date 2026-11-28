from dc_item_linker.wowhead import Item, Wowhead, parse_search_response, pick_best

SAMPLE = '''["Thunderfury", {
\titems: [
\t\t{"classs":12,"id":139000,"name":"Damaged Thunderfury","statsInfo":[]},
\t\t{"classs":2,"id":19019,"name":"Thunderfury, Blessed Blade of the Windseeker","statsInfo":{"3":{"qty":0}}},
\t\t{"classs":2,"id":137225,"name":"Thunderfury, Blessed Blade of the Windseeker","statsInfo":[]}
\t]
}]'''

FOREVER = "https://www.wowhead.com/forever"


def test_parses_items_from_search_response():
    items = parse_search_response(SAMPLE)
    assert [item.id for item in items] == [139000, 19019, 137225]


def test_parses_empty_response():
    assert parse_search_response('["xyz", {\n}]') == []


def test_prefers_exact_match_with_lowest_id():
    items = parse_search_response(SAMPLE)
    assert pick_best(items, "thunderfury, blessed blade of the windseeker").id == 19019


def test_falls_back_to_first_hit():
    assert pick_best(parse_search_response(SAMPLE), "Thunderfury").id == 139000
    assert pick_best([], "anything") is None


def test_urls_include_branch_and_locale():
    wowhead = Wowhead(session=None, branch="forever", locale="de")
    assert wowhead.item_url(Item(19019, "x")) == f"{FOREVER}/de/item=19019"


def fake_search(results: dict[tuple[str, str], list[Item]], queries: list):
    async def search(prefix, name):
        queries.append((prefix, name))
        return results.get((prefix, name), [])

    return search


async def test_resolve_strips_profession_then_retries_original():
    wowhead = Wowhead(session=None, branch="forever")
    queries = []
    wowhead._search = fake_search({(FOREVER, "Engineering: SAF-T Teleport"): [Item(1, "x")]}, queries)

    assert (await wowhead.resolve("Engineering: SAF-T Teleport")).id == 1
    assert queries == [(FOREVER, "SAF-T Teleport"), (FOREVER, "Engineering: SAF-T Teleport")]


async def test_localized_search_falls_back_to_english_but_links_localized():
    wowhead = Wowhead(session=None, branch="forever", locale="de")
    queries = []
    wowhead._search = fake_search({(FOREVER, "Arcanite Bar"): [Item(12360, "Arcanite Bar")]}, queries)

    item = await wowhead.resolve("Arcanite Bar")
    assert wowhead.item_url(item) == f"{FOREVER}/de/item=12360"
    assert queries == [(f"{FOREVER}/de", "Arcanite Bar"), (FOREVER, "Arcanite Bar")]


async def test_localized_hit_skips_english_search():
    wowhead = Wowhead(session=None, branch="forever", locale="de")
    queries = []
    wowhead._search = fake_search({(f"{FOREVER}/de", "Arkanitbarren"): [Item(12360, "Arkanitbarren")]}, queries)

    assert (await wowhead.resolve("Arkanitbarren")).id == 12360
    assert queries == [(f"{FOREVER}/de", "Arkanitbarren")]


async def test_network_errors_are_not_cached():
    wowhead = Wowhead(session=None)
    calls = []

    async def failing_search(prefix, name):
        calls.append(name)
        return None

    wowhead._search = failing_search
    await wowhead.resolve("Arcanite Bar")
    await wowhead.resolve("Arcanite Bar")
    assert len(calls) == 2
