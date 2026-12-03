"""Links of register entries to the Quellenwerk (config/qw_links.tsv)."""
from ea_print import site_register as s


def test_line_of_an_entry(monkeypatch):
    row = {"qw_id": "n1", "qw_label": "Baden", "status": "wahrscheinlich", "evidence": "gleiche Kennung HLS 1"}
    monkeypatch.setattr(s, "qw_links", lambda: {"pla-1": [row], "pla-2": [row]})
    h = s.quellenwerk({"id": "pla-1", "merged": ["pla-2"]})
    assert h.count("<a ") == 1 and "g/index.html#n1" in h and "Baden ?" in h and "HLS 1" in h
    assert s.quellenwerk({"id": "pla-3"}) == ""


def test_table_reads(tmp_path):
    p = tmp_path / "t.tsv"
    p.write_text("ea_id\tea_label\tqw_id\tqw_label\ttype\tstatus\tevidence\npla-1\tBaden\tn1\tBaden\tplace\tsicher\tx\n")
    assert s.qw_links(p)["pla-1"][0]["qw_id"] == "n1"
    assert s.qw_links(tmp_path / "none.tsv") == {}
