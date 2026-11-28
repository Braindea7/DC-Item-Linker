from dc_item_linker.parser import extract_item_names, strip_profession


def test_extracts_bracketed_names_in_order():
    text = "[Guildie]: need [Arcanite Bar] and [Flask of the Titans]"
    assert extract_item_names(text, 5) == ["Guildie", "Arcanite Bar", "Flask of the Titans"]


def test_deduplicates_case_insensitively_and_respects_limit():
    assert extract_item_names("[A b] [a B] [c d] [e f]", 2) == ["A b", "c d"]


def test_ignores_single_chars_and_empty_brackets():
    assert extract_item_names("[x] [] [ ]", 5) == []


def test_strips_profession_prefix():
    assert strip_profession("Engineering: SAF-T Teleport") == "SAF-T Teleport"
    assert strip_profession("Ingenieurskunst: Arkanitreif") == "Arkanitreif"
    assert strip_profession("first aid:Heavy Runecloth Bandage") == "Heavy Runecloth Bandage"


def test_keeps_names_without_profession_prefix():
    assert strip_profession("Recipe: Flask of the Titans") == "Recipe: Flask of the Titans"
