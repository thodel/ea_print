import numpy as np

from ea_print import suchvergleich as sv


def test_doc():
    assert sv.doc("EA_3_1-0129#p-o") == "EA_3_1-0129"
    assert sv.doc("EA_1-0082#akt-3") == "EA_1-0082"
    assert sv.doc("EA_6_2_II-H05#art-424") == "EA_6_2_II-H05#art-424"


def test_bm25_and_rrf():
    bm = sv.BM25(["Der Pfaffenbrief von 1370", "Der Sempacherbrief", "Zoll zu Baden und Zoll zu Lucern"])
    s = bm.scores("Pfaffenbrief")
    assert s.argmax() == 0 and s[1] == 0
    assert sv.rrf(np.array([2, 0]), np.array([0, 1])).tolist()[0] == 0
    assert sv.docs_of(np.array([0, 1, 2]), ["A#p-a", "A#p-b", "B"]) == ["A", "B"]
