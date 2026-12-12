"""Die Aussagen der Vergleichsseite (site_suchvergleich.statements) stimmen mit den Werten je Frage überein."""
import json
import re

import pytest

from ea_print import site_suchvergleich as P

REP = P.SRC


@pytest.fixture(scope="module")
def rep():
    if not REP.exists():
        pytest.skip("out/suche/vergleich.json fehlt")
    return json.loads(REP.read_text())


def mean(rep, mode, keep=lambda q: True):
    xs = [q["modi"][mode]["v5"] for q in rep["fragen"] if keep(q)]
    return sum(xs) / len(xs), len(xs)


def test_summary_is_mean_of_questions(rep):
    for m, a in rep["modi"].items():
        assert a["alle"]["v5"] == pytest.approx(mean(rep, m)[0], abs=6e-4)
        for art in P.ART_DE:
            v, n = mean(rep, m, lambda q: q["art"] == art and q["sprache"] == "de")
            assert a[art]["v5"] == pytest.approx(v, abs=6e-4) and a[art]["n"] == n
        for sp in ("fr", "it"):
            v, n = mean(rep, m, lambda q: q["sprache"] == sp)
            assert a[f"sprache:{sp}"]["v5"] == pytest.approx(v, abs=6e-4) and a[f"sprache:{sp}"]["n"] == n


def test_statements_follow_numbers(rep):
    st = P.statements(rep)
    num = lambda s: [float(x.replace(",", ".")) for x in re.findall(r"\d,\d\d", s)]
    v5 = {m: mean(rep, m)[0] for m in rep["modi"]}
    best = max(v5, key=v5.get)
    assert num(st[0])[0] == pytest.approx(v5[best], abs=0.005) and P.mode_de(best) in st[0]
    assert v5[best] >= max(v5.values()) - 1e-9
    small = {m: v for m, v in v5.items() if m != "lex" and not m.endswith(":qwen4b")}
    assert P.mode_de(max(small, key=small.get)) in st[1]
    assert num(st[1])[-1] == pytest.approx(v5["lex"], abs=0.005)
    assert num(st[2]) == pytest.approx([v5["kombi:seite"], v5["sem:seite"]], abs=0.005)
    assert ("unter" in st[3]) == (v5["sem:e5s"] < v5["lex"])
    it = {m: mean(rep, m, lambda q: q["sprache"] == "it")[0] for m in rep["modi"]}
    assert num(st[4])[0] == pytest.approx(max(it.values()), abs=0.005) and num(st[4])[0] < 0.2


def test_page_data_lists_expected_docs(rep):
    d = P.page_data(rep)
    assert len(d["fragen"]) == len(rep["fragen"])
    for q in d["fragen"]:
        assert all(e in d["docs"] for e in q["erwartet"])
        assert set(q["m"]) == set(rep["modi"])
