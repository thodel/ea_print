import re

from ea_print.site_extra import same_text, same_text_row


def test_same_text_table():
    rows = [r for v in same_text().values() for r in v]
    assert len(rows) == 18
    for r in rows:
        assert re.fullmatch(r"EA_\w+-B?\d{4}", r["id"])
        assert re.fullmatch(r"https://thodel\.github\.io/(ssrq|qw)_print_pages/v/\S+/d/\S+\.html|EA_\w+-B?\d{4}", r["ziel"])
        assert r["edition"] and r["titel"] and r["umfang"]


def test_same_text_row():
    h = same_text_row("EA_1-B0001")
    assert "Auch gedruckt in" in h and "qw_print_pages/v/QW_I_1/d/1681.html" in h and "↗" in h
    assert 'href="../../../v/EA_2/d/B0048.html"' in same_text_row("EA_2-B0047")   # inside the Abschiede: no outside mark
    assert "↗" not in same_text_row("EA_2-B0047")
    assert same_text_row("EA_1-0001") == ""
