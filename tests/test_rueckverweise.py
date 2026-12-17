"""SSRQ citations of the Abschiede (ssrq_zitate, verweise) and the later note on the piece page (site_extra)."""
import pytest

from ea_print import site_extra
from ea_print.ssrq_zitate import Finder, citations, text_of
from ea_print.verweise import page_head, rueckverweise


def read(t, **kw):
    keep = ("page", "nr", "let", "art", "beil")
    return [(c["label"], {k: c[k] for k in keep if k in c}) for c in citations(t, **kw)]


@pytest.mark.parametrize("text, want", [
    ("Druck: Eidg. Absch. IV Abt. 1 c 224 Nr 116 t.", [("IV/1c", {"page": 224, "nr": 116, "let": "t"})]),
    ("(EA VI/1a, Nr. 85q, S. 138)", [("VI/1a", {"nr": 85, "let": "q", "page": 138})]),
    ("EA 3/1, Abschn. 333 d, 303; Abschn. 670 n, 651)",
     [("3/1", {"nr": 333, "let": "d", "page": 303}), ("3/1", {"nr": 670, "let": "n", "page": 651})]),
    ("Regest: Eidg. Absch. III Abt. 2. 101 Nr 46 t und 103 Nr 47 n).",
     [("III/2", {"page": 101, "nr": 46, "let": "t"}), ("III/2", {"page": 103, "nr": 47, "let": "n"})]),
    ("Regest: EA 7/2, S. 794, Art. 72.", [("7/2", {"page": 794, "art": 72})]),
    ("E. A. III Abt. 1. 755 Beilage 34; 601 Nr. 641.", [("III/1", {"page": 755, "beil": 34}), ("III/1", {"page": 601, "nr": 641})]),
    ("Eidg. Absch. II 1 Nr 2 i).", [("II", {"nr": 2, "let": "i"})]),                  # one division only: the 1 is no page
    ("Eidg. Absch. IV Abt. I a 215 zu Nr 96 t, 477 zu Nr 202 e", [("IV/Ia", {"page": 215, "nr": 96, "let": "t"}), ("IV/Ia", {"page": 477, "nr": 202, "let": "e"})]),
    ("Absch. I 327 Nr. 41 und", [("I", {"page": 327, "nr": 41})]),
    ("EA V 2, 1 S. 1402", [("V/2", {"page": 1402})]),
    ("EA 5/1a, Abschn. 866 cc, 1172 und 5/1b, Art. 250", [("5/1a", {"nr": 866, "let": "cc", "page": 1172}), ("5/1b", {"art": 250})]),
    ("(EA 3/2, Absch. 156 e, 255 und 336 b, 467).",
     [("3/2", {"nr": 156, "let": "e", "page": 255}), ("3/2", {"nr": 336, "let": "b", "page": 467})]),
])
def test_places(text, want):
    assert read(text) == want


@pytest.mark.parametrize("text", ["StLU Allg. Absch. D 82", "Zürcher Abschied 3 S. 4", "der Abschied 1503", "Abschiede 1757"])
def test_other_series_are_no_citation(text):
    assert not [c for c in read(text) if c[1]]


def test_volumes_that_give_the_number_bare():
    assert read("EA 3.1, 443a;", numbers=True) == [("3/1", {"nr": 443, "let": "a"})]
    assert read("EA 6.1.3, Sargans, 9;", numbers=True) == [("6/1", {"art": 9})]
    for tail in ("105. 2 Vgl. Nr. 194. 3 Siehe", "105. 1. Der Landvogt", "105. Vgl. Nr. 3"):            # the next footnote
        assert read("EA 7.2, Sargans, " + tail, numbers=True) == [("7/2", {"art": 105})]
    assert read("EA 3.1, 443a;") == [("3/1", {"page": 443, "let": "a"})]


def test_words_of_each_place():
    raw = [c["raw"] for c in citations("EA 3/1, Abschn. 333 d, 303; Abschn. 670 n, 651)")]
    assert raw == ["EA 3/1, Abschn. 333 d, 303", "EA 3/1, Abschn. 670 n, 651"]
    assert text_of('<p><span class="l"><span class="ln">5</span>Eidg. Ab-</span><span class="l">schiede III</span></p>').strip() == "Eidg. Abschiede III"


def piece(pid, no, printed, **kw):
    return {"id": pid, "volume": pid.split("-")[0], "no": no, "part": "edition", "printed": printed, "items": [], **kw}


@pytest.fixture
def finder():
    items = [{"sig": "a", "pid": "p-a"}, {"sig": "d", "pid": "p-d"}]
    return Finder([piece("EA_2-0333", 333, ["303"], items=items, date_from="1489-05-06", date_to=None),
                   piece("EA_2-0334", 334, ["303", "304"]), piece("EA_2-0400", 400, ["350"])],
                  {"EA_2": {302: 303, 303: 304, 349: 350}})


def find(finder, t):
    return finder.find(citations(t)[0])


def test_number_and_page_agree(finder):
    x = find(finder, "EA II 303 Nr. 333 d.")
    assert (x["piece"], x["anchor"], x["page_index"], x["level"]) == ("EA_2-0333", "p-d", 302, "stueck")


def test_page_with_several_pieces_stays_open(finder):
    x = find(finder, "EA II 303.")
    assert x["piece"] is None and x["level"] == "seite" and x["pieces"] == ["EA_2-0333", "EA_2-0334"]
    assert find(finder, "EA II 350.")["piece"] == "EA_2-0400"


def test_lettered_beilage_is_a_piece():
    sub = [piece("EA_2-B0019a", 19, ["500"]), piece("EA_2-B0019b", 19, ["504"], items=[{"sig": "a", "pid": "p-a"}])]
    for p in sub:
        p["part"] = "beilagen"
    f = Finder(sub, {"EA_2": {499: 500, 503: 504}})
    for t in ("EA II Beilage 19a", "EA II 500 Beilage 19 a"):
        assert (find(f, t)["piece"], find(f, t)["anchor"]) == ("EA_2-B0019a", None)
    assert find(f, "EA II 504 Beil. 19b")["piece"] == "EA_2-B0019b"


def test_article_and_its_abschied():
    h = {**piece("EA_2-H03", None, ["500"]), "part": "herrschaft", "section": "Rheinthal",
         "articles": [{"no": 122, "pb": "x_p0500", "absch": [{"no": 649, "sig": "a", "piece": "EA_2-0649"}]}]}
    f = Finder([h, piece("EA_2-0649", 649, ["400"], items=[{"sig": "a", "pid": "p-a"}])], {"EA_2": {399: 400, 499: 500}})
    for t in ("EA II, Abschn. 649a, Art. 122, S. 500", "Absch. II 500 Art. 122 zu Abschied Nr 649 a"):
        c = citations(t)[0]
        x = f.find(c)
        assert (x["piece"], x["anchor"]) == ("EA_2-H03", "art-122")
        assert (f.also(c, x)["piece"], f.also(c, x)["anchor"]) == ("EA_2-0649", "p-a")
    c = citations("EA II, Abschn. 650a, Art. 122, S. 500")[0]            # the article does not refer to Nr. 650
    assert f.also(c, f.find(c)) is None


def test_contradictions_are_not_certain(finder):
    assert find(finder, "EA II 350 Nr. 333.")["piece"] is None          # the number is not on that page
    x = find(finder, "EA II Nr. 333 [1543]")                            # nor of that year
    assert x["piece"] is None and x["why"] == "Jahr passt nicht"
    assert find(finder, "EA II Nr. 333 [1489]")["piece"] == "EA_2-0333"


def row(page, piece=None, anchor=None, pieces=(), raw="EA II 303"):
    return {"ssrq_page": page, "ssrq_label": "BE I/5, Nr. 79", "ssrq_title": "Titel <x>", "raw": raw, "piece": piece, "anchor": anchor,
            "pieces": list(pieces), "level": "stueck" if piece else "seite"}


def test_rows_per_citing_piece():
    b = rueckverweise([row("v/X/d/10.html", "EA_2-0333", "p-d"), row("v/X/d/10.html", "EA_2-0333", "p-d", raw="EA II Nr. 333d"),
                       row("v/X/d/10.html", pieces=["EA_2-0333", "EA_2-0334"])])
    assert [r["raw"] for r in b["EA_2-0333"]["stueck"]] == [["EA II 303", "EA II Nr. 333d"]]
    assert b["EA_2-0333"]["seite"] == []                                 # certain already from the same SSRQ page
    assert len(b["EA_2-0334"]["seite"]) == 1 and not b["EA_2-0334"]["stueck"]


def test_note_is_set_off(monkeypatch):
    monkeypatch.setattr(site_extra, "back_references", lambda: rueckverweise(
        [row("v/X/d/10.html", "EA_2-0333", "p-d"), row("v/X/d/11.html", pieces=["EA_2-0333", "EA_2-0334"])]))
    h = site_extra.cited_section("EA_2-0333")
    assert h.startswith('<aside class="rueck"') and "Nachträglicher Hinweis" in h and "nicht Teil der gedruckten Abschiede" in h
    assert 'href="https://thodel.github.io/ssrq_print_pages/v/X/d/10.html"' in h and 'href="#p-d">zu d</a>' in h
    assert "Titel &lt;x&gt;" in h and "Nur über die Seite bestimmt" in h
    assert 'href="#rueck-p-d"' in site_extra.cited_mark("EA_2-0333", "p-d") and 'id="rueck-p-d"' in h
    assert site_extra.cited_mark("EA_2-0333", "p-a") == "" == site_extra.cited_mark("EA_2-0333", None)
    assert "Möglicher Verweis" in site_extra.cited_section("EA_2-0334")
    assert site_extra.cited_section("EA_2-0400") == ""


def test_head_of_an_ssrq_page():
    t = ('<title>x</title><p class="crumbs"><a>Bände</a> › <a>BE I/4.1</a> › Nr. 186n</p>'
         '<h1><span class="no">186n</span> «Ewiger Frieden»</h1>')
    assert page_head(t) == ("BE I/4.1, Nr. 186n", "«Ewiger Frieden»")
    t = '<p class="crumbs"><a>Bände</a> › <a>SG I/2</a> › Einleitung</p><p class="kicker">Text des Herausgebers</p><h1><span class="no">Einleitung</span> </h1>'
    assert page_head(t) == ("SG I/2, Einleitung", "Text des Herausgebers")
