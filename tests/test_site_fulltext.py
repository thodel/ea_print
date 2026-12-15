import json

import numpy as np

from ea_print import site_fulltext as F


def test_quantise():
    X = np.random.default_rng(0).normal(size=(5, 768)).astype(np.float32)
    q8, sc = F.quantise(X)
    assert q8.shape == (5, F.DIMS) and np.abs(q8).max() == 127
    Y = X[:, :F.DIMS] / np.linalg.norm(X[:, :F.DIMS], axis=1, keepdims=True)
    assert np.allclose(q8 * sc[:, None], Y, atol=0.01)


def test_postings_roundtrip(tmp_path):
    ps = [(0, 1), (3, 2), (300, 255), (70000, 1)]
    blob, prev = bytearray(), -1
    for k, n in ps:
        F._varint(k - prev - 1, blob)
        blob.append(n)
        prev = k
    (tmp_path / "ix").mkdir()
    (tmp_path / "ix" / "zo.bin").write_bytes(bytes(blob))
    (tmp_path / "ix" / "zo.json").write_text(json.dumps({"zoll": [0, len(blob), len(ps)]}))
    r = F.Reader.__new__(F.Reader)
    r.d, r._ix = tmp_path, {}
    assert r.postings("zoll") == ps
    assert r.postings("zollamt") == []


def test_reduce_uncentred_keeps_neighbours():
    from ea_print.embed import reduce
    rng = np.random.default_rng(1)
    base = rng.normal(size=(1, 64)) * 3                 # large shared direction, as in the qwen vectors
    X = (base + rng.normal(size=(400, 64)) @ np.diag(np.linspace(2, 0.01, 64))).astype(np.float32)
    X /= np.linalg.norm(X, axis=1, keepdims=True)
    nn = lambda M: np.argsort(-(M[:50] @ M.T), axis=1)[:, 1:6]
    keep = lambda Y: np.mean([len(set(a) & set(b)) / 5 for a, b in zip(nn(X), nn(Y))])
    assert keep(reduce(X, 16, center=False)) >= keep(reduce(X, 16)) - 0.02
    assert reduce(X, 16, center=False).shape == (400, 16)


def test_art_label():
    from ea_print.site_fulltext import art_label
    assert art_label("Abtei und Thal Engelberg.", "Thalvögte der III Schirmorte *)", None, 228) == \
        "Abtei und Thal Engelberg · Thalvögte der III Schirmorte, Art. 228"
    assert art_label("Grandson.", "Amtsrechnung. (Siehe die Anmerkungen zu Seite 1339)", None, 543) == \
        "Grandson · Amtsrechnung, Art. 543"
    assert art_label("Grafschaft Uznach und Gaster.", "Grafschaft Uznach und Gaster", None, 1) == \
        "Grafschaft Uznach und Gaster, Art. 1"
    assert art_label("X", "Wort " * 60, None, 2).endswith(" …, Art. 2")
    assert art_label("Bellenz, Bollenz oder Palese, Riviera.", "Bellenz, Bollenz oder Balese, Riviera", None, 9) == \
        "Bellenz, Bollenz oder Palese, Riviera, Art. 9"
    assert art_label("Landgrafschaft Thurgau.", "Stifte und Klöster. [Katholische Conferenzen", None, 425) == \
        "Landgrafschaft Thurgau · Stifte und Klöster, Art. 425"
