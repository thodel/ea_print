import pytest

from ea_print import suchfragen


def test_load():
    fr = suchfragen.load()
    assert len(fr) >= 50
    assert {f["art"] for f in fr} == set(suchfragen.ARTEN)
    assert {"fr", "it"} <= {f["sprache"] for f in fr}


def test_vollstaendig():
    assert suchfragen.vollstaendig(["a", "b"], ["x", "a", "b"], 2) == 0.5


def test_erwartete_ids_existieren():
    embed = pytest.importorskip("ea_print.embed")
    try:
        ids = {u["id"] for u in embed.units()}
    except FileNotFoundError:
        pytest.skip("Texte nicht gebaut")
    fehlt = [(f["id"], e) for f in suchfragen.load() for e in f["erwartet"] if e not in ids]
    assert not fehlt, fehlt
