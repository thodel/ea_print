"""Citations of the Abschiede in the journals (ea_print.eperiodica)."""
from ea_print.eperiodica import WHERE, dates, normal, page_of, roman
from ea_print.ssrq_zitate import citations


def read(t):
    return [(c["vols"][0], c.get("page"), c.get("nr"), c.get("let")) for c in citations(normal(t)) if c["at"] < 2]


def test_forms():
    assert read("Eidg. Abschiede III,2, S. 866f. (1513)") == [("EA_3_2", 866, None, None)]
    assert read("Absch. 3¹ S. 574, c.") == [("EA_3_1", 574, None, "c")]
    assert read("E. A. III₂ 1030") == [("EA_3_2", 1030, None, None)]
    assert read("E A, t. II, p. 678") == [("EA_2", 678, None, None)]
    assert read("EA III 1, S. 871, 877, 879.") == [("EA_3_1", n, None, None) for n in (871, 877, 879)]
    assert read("Abschiede VI, Abt. I 967.") == [("EA_6_1_I", 967, None, None)]


def test_lists():
    """The running numbers and years of a list are no pages."""
    assert read("E. A. III, 1, 450. 75. — 11. April 1494.") == [("EA_3_1", 450, None, None)]
    assert read("Abschiede. VI. 2, 338. 345. 352. 1691. Joh. Frz. Schmid") == [("EA_6_2_I", n, None, None) for n in (338, 345, 352)]


def test_footnote_ends():
    assert read("E. A. III 1, S. 12.\n³ Vgl. S. 44") == [("EA_3_1", 12, None, None)]


def test_dates():
    assert dates("(5. Oct. 1545)") == ["1545-10-05"] and dates("14. VI. 1604") == ["1604-06-14"]


def test_page_of():
    a = {"page_first": 10, "page_last": 13, "n_pages": 4, "len": 4000, "marks": [[5, 10, 1], [1000, 11, 1], [2000, 12, 1], [3000, 13, 1]]}
    assert [page_of(a, x) for x in (500, 1500, 3500)] == [10, 11, 13]


def test_apparatus():
    m = WHERE.match(" 1862 und 1863, S. 232.")
    assert (m["y"], m["p"]) == ("1862", "232") and roman("XVII") == 17
