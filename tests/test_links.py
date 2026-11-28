import pytest

from dc_item_linker.config import LinkMode, _parse_mode
from dc_item_linker.links import Link, render_inline, render_list, thread_name
from dc_item_linker.parser import extract_item_names

BAR = Link("Arcanite Bar", "Arcanite Bar", "https://www.wowhead.com/forever/item=12360")
DRAGON = Link("Engineering: Arcanite Dragonling", "Arcanite Dragonling", "https://www.wowhead.com/forever/item=16022")


def test_inline_links_found_items_and_keeps_the_rest():
    text = "need [arcanite bar] for [Engineering: Arcanite Dragonling], not [Nope Thing]"
    assert render_inline(text, [BAR, DRAGON]) == (
        "need [arcanite bar](<https://www.wowhead.com/forever/item=12360>) for "
        "[Engineering: Arcanite Dragonling](<https://www.wowhead.com/forever/item=16022>), not [Nope Thing]"
    )


def test_inline_output_is_not_matched_again():
    assert extract_item_names(render_inline("[Arcanite Bar]", [BAR]), 5) == []


def test_list_shows_wowhead_names():
    assert render_list([DRAGON, BAR]) == (
        "[Arcanite Dragonling](https://www.wowhead.com/forever/item=16022)\n"
        "[Arcanite Bar](https://www.wowhead.com/forever/item=12360)"
    )


def test_thread_name_is_truncated_to_discord_limit():
    assert thread_name([BAR]) == "🔗 Arcanite Bar"
    assert len(thread_name([BAR] * 20)) == 100


@pytest.mark.parametrize("raw, mode", [("reply", LinkMode.REPLY), (" Thread ", LinkMode.THREAD), ("REPOST", LinkMode.REPOST)])
def test_parses_link_mode(raw, mode):
    assert _parse_mode(raw) is mode


def test_rejects_unknown_link_mode():
    with pytest.raises(SystemExit):
        _parse_mode("edit")
