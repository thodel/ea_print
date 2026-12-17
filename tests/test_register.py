from ea_print.register import chunks_of, finish, parse_refs, section_type, split_years
from ea_print.superindex import build_clusters, covers, inverted, norm


def pages(raw):
    return [(r["page"], r["to"], r["count"], r["f"], r["indirect"]) for r in parse_refs(raw)]


def test_refs_plain():
    assert pages("39. 92 (2). 357 f. 450 ff. 567—569. (372). 228 u. 692.") == [
        ("39", None, 1, None, False), ("92", None, 2, None, False), ("357", None, 1, "f", False),
        ("450", None, 1, "ff", False), ("567", "569", 1, None, False), ("372", None, 1, None, True),
        ("228", None, 1, None, False), ("692", None, 1, None, False)]
    assert pages("312(2).") == [("312", None, 2, None, False)]
    assert pages("1464—67.") == [("1464", "1467", 1, None, False)]


def test_refs_person_codes():
    r = parse_refs("4 G. [1778] 2. M. [1780] 23. G. [1781] 51. L. 394.")
    assert [(x["page"], x.get("ort_no"), x.get("role"), x.get("year")) for x in r] == [
        ("2", "4", "G", "1778"), ("23", "4", "M", "1780"), ("51", "4", "G", "1781"), ("394", "4", "L", None)]


def test_years_before_pages():
    raw, years = split_years("(1408. 1410). 468. 472. (1412). 473(2).")
    assert years == ["1408", "1410", "1412"]
    assert [r["page"] for r in parse_refs(raw)] == ["468", "472", "473"]


def test_section_type():
    assert section_type("Materien-Register.") == "subject"
    assert section_type("Orts-Register.") == "place"
    assert section_type("Personenregister.") == "person"
    assert section_type("Verzeichnis der Gesandten...") == "envoy"
    assert section_type("Seite") == "mixed"


def test_finish_drops_invented_pages():
    lines = [("p1", "Abbitte 198. 734."), ("p1", "Abfall vom Glauben, s. Convertiten.")]
    out = finish([{"lemma": "Abbitte", "type": "subject", "refs": "198. 734. 999."},
                  {"lemma": "Abfall vom Glauben", "type": "subject", "refs": "", "see": ["Convertiten"]}],
                 "Materien-Register.", lines)
    assert [r["page"] for r in out[0]["refs"]] == ["198", "734"]
    assert out[1]["see"] == ["Convertiten"] and out[1]["refs"] == []


def test_chunks_cut_before_entry():
    run = {"lines": [("p", f"Eintrag {i}. 1{i}.") if i % 3 else ("p", f"{i}0. 2{i}.") for i in range(20)]}
    ch = chunks_of(run, 8)
    assert sum(len(c) for c in ch) == 20
    assert all(not c[0][1][0].isdigit() for c in ch[1:])


def test_covers_and_names():
    assert covers("EA_6_2_II") == ["EA_6_2_I", "EA_6_2_II"]
    assert covers("EA_8") == ["EA_8"]
    assert inverted("Hans Rudolf von Erlach") == "Erlach, Hans Rudolf von"
    assert inverted("Fridolin Blumer") == "Blumer, Fridolin"
    assert norm("Geßler, Wilhelm") == norm("Gessler Wilhelm")


def test_persons_not_merged_across_centuries():
    def ent(i, vol, lemma, year):
        return {"id": i, "volume": vol, "type": "person", "lemma": lemma, "parent": None, "description": None,
                "dates": [str(year)], "see": [], "refs": []}
    per = {"EA_2": (1421, 1477), "EA_8": (1778, 1798), "EA_3_1": (1478, 1499)}
    cl = build_clusters([ent("a", "EA_2", "Keller, Hans", 1450), ent("b", "EA_8", "Keller, Hans", 1790),
                         ent("c", "EA_3_1", "Keller, Hans.", 1480)], per, 92)["person"]
    assert len(cl) == 2
    assert sorted(len(c["members"]) for c in cl) == [1, 2]


def test_refs_person_codes_year_variants():
    r = parse_refs("8 G. [1796] 225. [1797/8] 275. [1795.] 223.")
    assert [(x["page"], x.get("year")) for x in r] == [("225", "1796"), ("275", "1797"), ("223", "1795")]


def test_ort_legend_bd8():
    from ea_print.register import ORT_LEGEND, parse_refs
    from ea_print.superindex import Resolver
    r = parse_refs("3 G. [1786] 112.")[0]
    assert r["ort_no"] == "3" and ORT_LEGEND[r["ort_no"]] == "Lucern"
    assert len(ORT_LEGEND) == 20 and ORT_LEGEND["20"] == "Wallis"
    res = Resolver.__new__(Resolver)
    res.pages = {}
    assert res.resolve(r)["ort"] == "Lucern"


def test_link_envoys():
    from ea_print.superindex import link_envoys
    env = lambda i, label, ort, ys, pieces: {"id": i, "label": label, "ort": ort, "variants": [label],  # noqa: E731
                                            "years": ys, "appearances": [{"piece": p} for p in pieces]}
    envoys = [env("e1", "Andermatt, Jakob", "Zug", [1636, 1681], ["A-1", "A-2"]),
              env("e2", "Andermatt, Beat Zurlauben und Jakob", "Zug", [1662, 1662], ["A-1"]),
              env("e3", "Andermatt, Peter", "Zug", [1640, 1650], ["A-1"]),
              env("e4", "Abegg, Adam", "Schwyz", [1652, 1675], ["B-9"]),
              env("e5", "Reding, Joseph", "Uri", [1780, 1790], ["C-1"])]
    per = lambda i, label, ys, refs: {"id": i, "label": label, "years": ys, "refs": refs, "subs": []}  # noqa: E731
    persons = [per("p1", "Andermatt, Jakob", [1618, 1648], [{"pieces": ["A-1"]}]),
               per("p2", "Abegg, Adam, Commis. zu Bellenz", [1649, 1680], [{"pieces": ["X-1"]}]),
               per("p3", "Reding, Joseph", [1778, 1798], [{"pieces": ["C-1"], "ort": "Schwyz"}]),
               per("p4", "Andermatt, N.", [1618, 1648], [{"pieces": ["A-2"]}])]
    assert link_envoys(persons, envoys) == 3
    assert persons[0]["envoys"] == [{"id": "e1", "conf": "sicher", "shared": 1}]       # e2 fused, e3 other forename
    assert persons[1]["envoys"] == [{"id": "e4", "conf": "wahrscheinlich", "shared": 0}]
    assert "envoys" not in persons[2]                                                    # Stand Schwyz vs Uri
    assert persons[3]["envoys"][0]["conf"] == "wahrscheinlich"
    assert envoys[0]["persons"] == ["p1", "p4"]


def test_name_parts_particles():
    from ea_print.superindex import _name_parts, _forenames_agree
    assert _name_parts("Bonstetten, von, Andreas, Landvogt zu Baden") == ("bonstetten", ["andreas"])
    assert _forenames_agree(_name_parts("Bonstetten, Karl von")[1], ["andreas"]) is False
    assert _name_parts("Stäffis, Der Herr von")[1] == []
    assert _name_parts("Hirzel, N., Secretarius")[1] == []


def test_merge_via_envoys():
    from ea_print.superindex import merge_via_envoys
    sure = lambda e: [{"id": e, "conf": "sicher", "shared": 1}]  # noqa: E731
    per = lambda i, label, vols, e: {"id": i, "label": label, "volumes": vols, "refs": [{"page": "1"}], "subs": [],  # noqa: E731
                                     "variants": [label], "descriptions": [], "members": [i], "see": [],
                                     "years": [1700, 1720], "envoys": sure(e)}
    persons = [per("a", "Abegg, Joseph Franz Fidel", ["EA_7_2"], "e1"), per("b", "Abegg, Joseph Fidel", ["EA_8"], "e1"),
               per("c", "Iselin, Hans Lukas, der Aeltere", ["EA_5_2_II"], "e2"), per("d", "Iselin, Lukas", ["EA_5_2_II"], "e2"),
               per("f", "Tschudi, Joseph Anton", ["EA_7_1"], "e3"), per("g", "Tschudi, Joseph Anton, Marschall", ["EA_7_1"], "e3"),
               per("h", "Tschudi, Fridolin", ["EA_7_2"], "e3"),
               dict(per("i", "Lussi, Joh. Ludwig", ["EA_6_1_II"], "e4"), years=[1649, 1680]),
               dict(per("j", "Lussi, Johann Ludwig Aloys", ["EA_7_1"], "e4"), years=[1712, 1743]),
               per("k", "Keller, Felix", ["EA_2"], "e5"), per("l", "Keller, Felix, der ältere", ["EA_3_1"], "e5")]
    envoys = [{"id": e, "persons": ps, "years": [1700, 1720]} for e, ps in
              [("e1", ["a", "b"]), ("e2", ["c", "d"]), ("e3", ["f", "g", "h"]), ("e4", ["i", "j"]), ("e5", ["k", "l"])]]
    out, n = merge_via_envoys(persons, envoys)
    assert n == 2 and len(out) == 9
    ab = next(c for c in out if c["id"] == "a")
    assert ab["merged"] == ["b"] and ab["volumes"] == ["EA_7_2", "EA_8"] and len(ab["refs"]) == 2
    assert envoys[0]["persons"] == ["a"] and envoys[2]["persons"] == ["f", "h"]


def test_merge_same_name():
    from ea_print.superindex import merge_same_name
    per = lambda i, label, vols, ys, sec="P": {"id": i, "label": label, "volumes": vols, "years": ys,  # noqa: E731
                                               "refs": [{"page": "1"}], "subs": [], "variants": [label],
                                               "descriptions": [], "members": [i + "m"], "see": [], "_sec": sec}
    ps = [per("a", "Hässi, Melchior", ["EA_5_1_II"], [1587, 1617]), per("b", "Hässi, Melchior, von Glarus", ["EA_4_2_II"], [1556, 1586]),
          per("c", "Falk, Hans, Baden", ["EA_3_2"], [1500, 1520]), per("d", "Falk, Hans, Freiburg", ["EA_4_1c"], [1533, 1540]),
          per("e", "Hager, Ludwig", ["EA_4_1c"], [1533, 1540]), per("f", "Hager, Ludwig, Zürich", ["EA_4_1c"], [1533, 1540]),
          per("g", "Ambauen, Jacob", ["EA_4_1e"], [1549, 1555], "M"), per("h", "Ambauen, Jacob, Unterwalden", ["EA_4_1e"], [1549, 1555]),
          per("i", "Schilter, Jost", ["EA_4_1e"], [1549, 1555]), per("j", "Schilter, Jost, Landammann", ["EA_5_2_II"], [1618, 1648]),
          per("k", "Socin, Benedict", ["EA_5_2_II"], [1618, 1648]), per("l", "Socin, Benedict", ["EA_7_1"], [1719, 1719])]
    sections = {p["id"] + "m": (p["volumes"][0], p["_sec"]) for p in ps}
    out, n = merge_same_name(ps, sections)
    heads = {c["id"]: c.get("merged", []) for c in out}
    assert n == 2 and heads["a"] == ["b"] and heads["g"] == ["h"]          # different section of one volume merges
    assert "d" in heads and "f" in heads and "j" in heads and "l" in heads  # place, same list, life span, generation


def test_authority_link():
    from ea_print.authority import hls_stand, link
    from ea_print.superindex import _name_parts
    nf = lambda x: _name_parts("x, " + x)[1]  # noqa: E731
    assert hls_stand("Schaffhauser Ratsherr") == "schaffhausen" and hls_stand("1590 Stans, kath., von Stans.") == "unterwalden"
    h = lambda i, fn, b, d, st=None, desc="": {"id": i, "title": i, "birth": b, "death": d, "fn": fn, "qid": "Q" + i,  # noqa: E731
                                               "gnd": None, "stand": st, "desc": desc}
    hls = {"erlach": [h("1", nf("Franz Ludwig"), 1575, 1651, "bern")],
           "thurn": [h("2", nf("Hans"), 1535, 1611, "schaffhausen")],
           "hogger": [h("3", nf("Sebastian"), 1686, 1737, None, "Schweizer Offizier")]}
    envoys = [{"id": "e1", "years": [1612, 1648], "ort": "Bern"}, {"id": "e2", "years": [1564, 1565], "ort": "Wallis"}]
    per = lambda i, label, ys, env=None: {"id": i, "label": label, "years": ys, "refs": [],  # noqa: E731
                                          "envoys": [{"id": env, "conf": "sicher", "shared": 1}] if env else []}
    ps = [per("a", "Erlach, von, Franz Ludwig", [1587, 1648], "e1"), per("b", "Thurn, Hans zum, aus Wallis", [1556, 1586], "e2"),
          per("c", "Högger, Sebastian, Decan", [1712, 1743])]
    ssrq = ({}, {"1": [{"id": "s1", "per": "per1", "url": "u", "name": "Erlach, Franz Ludwig von", "years": [1620, 1640],
                        "hls": "1", "fn": nf("Franz Ludwig"), "stand": None}]})
    link(ps, envoys, hls, ssrq, wd={}, kf=({}, {}))
    assert ps[0]["authority"]["hls"]["conf"] == "sicher" and ps[0]["authority"]["wikidata"] == "Q1"
    assert ps[0]["authority"]["ssrq"][0]["per"] == "per1"
    assert "authority" not in ps[1] and "authority" not in ps[2]      # Stand Wallis ≠ Schaffhausen; Decan ≠ Offizier


def test_authority_wikidata(tmp_path):
    import json
    from ea_print.authority import link, load_wd
    rows = [{"qid": "Q10", "label": "Hans Rudolf Lavater", "aliases": [], "family": ["Lavater"], "birth": 1579,
             "death": 1625, "canton": "Kanton Zürich", "hls": None, "gnd": "123", "desc": "Zürcher Ratsherr"},
            {"qid": "Q11", "label": "Melchior Lussi", "aliases": ["Lussi Melchior"], "family": ["Lussi"], "birth": 1529,
             "death": 1606, "canton": None, "hls": "042", "gnd": None, "desc": "Nidwaldner Landammann"},
            {"qid": "Q12", "label": "Peter Bern", "aliases": [], "family": ["Müller"], "birth": 1500, "death": 1560,
             "canton": None, "hls": None, "gnd": None, "desc": ""}]
    f = tmp_path / "wd.jsonl"
    f.write_text("".join(json.dumps(r) + "\n" for r in rows))
    wd = load_wd(f)
    assert "lauater" in wd and "lussi" in wd and "bern" not in wd   # 'Bern' is not the family name Müller
    envoys = [{"id": "e1", "years": [1610, 1620], "ort": "Zürich"}]
    ps = [{"id": "a", "label": "Lavater, Hans Rudolf", "years": [1600, 1630], "refs": [],
           "envoys": [{"id": "e1", "conf": "sicher", "shared": 1}]},
          {"id": "b", "label": "Lussi, Melchior, Ritter", "years": [1550, 1600], "refs": [], "envoys": []}]
    link(ps, envoys, {}, ({}, {}), wd=wd, kf=({}, {}))
    a, b = ps[0]["authority"], ps[1]["authority"]
    assert a["wd"]["id"] == "Q10" and a["wd"]["conf"] == "sicher" and a["gnd"] == "123" and "hls" not in a
    assert b["wd"]["conf"] == "wahrscheinlich" and b["hls"] == {**b["hls"], "id": "042", "via": "wikidata"}


def test_authority_kf():
    from ea_print.authority import link
    k = lambda i, name, fn, ys, d=None: {"id": i, "name": name, "years": ys, "fn": fn, "birth": None, "death": d}  # noqa: E731
    recs = [k("per1", "Walter von Hallwyl", ["ualter"], [1351, 1356], 1380), k("per2", "Hans Hug", ["hans"], [1523, 1523]),
            k("per3", "Ulrich Klingelfuss", ["ulrich"], [1420, 1500])]
    from ea_print.superindex import _name_parts, inverted
    by_sur = {}
    for r in recs:
        sur, r["fn"] = _name_parts(inverted(r["name"]))
        by_sur.setdefault(sur, []).append(r)
    kf = (by_sur, {r["id"]: r for r in recs})
    per = lambda i, label, ys: {"id": i, "label": label, "years": ys, "refs": [], "envoys": []}  # noqa: E731
    ps = [per("a", "Hallwyl, Walter von", [1340, 1370]), per("b", "Hug, Hans, St. Gallen", [1500, 1530]),
          per("c", "Hug, Hans, Lucern", [1486, 1555]), per("d", "Klingelfuß, Ulrich", [1421, 1477])]
    link(ps, [], {}, ({}, {}), wd={}, kf=kf)
    assert ps[0]["authority"]["kf"][0]["url"].endswith("ref=per1")
    assert "authority" not in ps[1] and "authority" not in ps[2]       # one KF Hans Hug for two EA persons
    assert "authority" not in ps[3]                                     # KF span 80 years: several people


def test_sub_person_label():
    from ea_print.superindex import sub_person_label, norm
    fore = {norm(x) for x in ("Hugo", "Sebastian", "Niclaus", "Bernhard", "Hans", "Melchior", "Anton", "Alexander",
                              "Johann", "Maria", "Dietrich", "Philipp")}
    e = lambda parent, lemma: {"parent": parent, "lemma": lemma}  # noqa: E731
    assert sub_person_label(e("Werdenberg, Grafen von", "Hugo"), fore) == "Werdenberg, Hugo von"
    assert sub_person_label(e("Nägeli", "Sebastian"), fore) == "Nägeli, Sebastian"
    assert sub_person_label(e("Rheinau, Äbte von", "Bernhard"), fore) == "Bernhard (Rheinau, Äbte von)"
    assert sub_person_label(e("Lombard, Hans, Basel.", "Niclaus, Freiburg."), fore) == "Lombard, Niclaus, Freiburg"
    assert sub_person_label(e("Carli (Carlino) Alexander, Lauis", "Johann, Lauis"), fore) == "Carli (Carlino), Johann, Lauis"
    assert sub_person_label(e("Schaffhausen", "Hans"), fore) is None             # a Stand heading
    assert sub_person_label(e("Dietrich", "Dietrich, Maria"), fore) is None      # names its own family
    assert sub_person_label(e("Zug", "Hasler, Hans."), fore) is None             # not a forename


def test_edition1839():
    from ea_print.edition1839 import abschiede, beilagen, month_no
    from ea_print.register import roman_refs
    assert [month_no(m) for m in ("Auguftmonat", "Sornung", "Feumonat", "Chriftmonat", "Weimm")] == [8, 2, 7, 12, 10]
    texts = {12: "1. 1291. Auguftmonat 1. Die Landleute von Uri …\n2. 1291. Weinmonat 16. Zürich.",
             13: "1386.\n3.\nSornung 22.\nText\n46. 1400. Mai 1."}           # 46: not the next number
    assert [(x["no"], x["date"], x["page"]) for x in abschiede(texts)] == \
        [(1, "1291-08-01", "1"), (2, "1291-10-16", "1"), (3, "1386-02-22", "2")]
    texts = {190: "Seite\n1. 1291, 1 Augustm. Erster Bund … III.\n15. 1351, 12 Weinm. Spruch der Schiedleute\nden Eidgenossen … XX."}
    assert [(x["no"], x["date"], x["page"]) for x in beilagen(texts)] == [(1, "1291-08-01", "R:III"), (15, "1351-10-12", "R:XX")]
    raw, rom = roman_refs("13. V. XXV(^{2}). 40.")
    assert [(r["page"], r["count"]) for r in rom] == [("R:V", 1), ("R:XXV", 2)]


def test_noble_names_and_same():
    from ea_print.superindex import _name_parts, register_same
    assert _name_parts("Werdenberg und Sargans, Georg Graf von") == ("urdenberg", ["georg"])
    assert _name_parts("Werdenberg, Grafen von, Felix") == ("urdenberg", ["felix"])
    assert _name_parts("Graf, Hans") == ("graf", ["hans"])                 # a family name, not a title
    assert _name_parts("Meyer und Hans, Ulrich")[0] == "meier und hans"    # no title: not a double house
    same = register_same()
    assert same[("subject", "landuogtei urdenberg")] == ("place", "Werdenberg")


def test_cross_volume_generations():
    def e(i, vol, page, piece):
        return {"id": i, "volume": vol, "lemma": "Werdenberg, Hugo", "type": "person", "section": "Personen-Register",
                "refs": [{"volume": vol, "page": page, "pieces": [piece]}]}
    per = {"EA_2": (1421, 1477), "EA_3_2": (1500, 1520)}
    py = {"a": 1424, "b": 1475, "c": 1504}
    es = [e("x1", "EA_2", "31", "a"), e("x2", "EA_2", "460", "b"), e("x3", "EA_3_2", "259", "c")]
    assert len(build_clusters(es, per, 92, py)["person"]) == 2      # cited 1424–1504: two generations
    assert len(build_clusters(es, per, 92)["person"]) == 1          # without piece years: volume periods only


def test_merge_by_hand(tmp_path):
    from ea_print.superindex import merge_by_hand
    f = tmp_path / "join.tsv"
    f.write_text("label\tvolume\tto_label\tto_volume\tnote\n"
                 "Werdenberg, Jörg Graf von\tEA_8\tWerdenberg, Georg\tEA_2\t\n")
    mk = lambda i, label, vol, var=(): {"id": i, "label": label, "variants": [label, *var], "volumes": [vol],  # noqa: E731
                                         "refs": [{"page": "1"}], "members": [i], "subs": []}
    ps = [mk("a", "Werdenberg und Sargans, Georg Graf von", "EA_2", ["Werdenberg, Georg"]),
          mk("b", "Werdenberg, Jörg Graf von", "EA_8"), mk("c", "Werdenberg, Georg", "EA_1")]
    out, n = merge_by_hand(ps, f)
    assert n == 1 and len(out) == 2
    head = next(p for p in out if "EA_8" in p["volumes"])
    assert head["volumes"] == ["EA_2", "EA_8"]


def test_tagsatzung_list_rows():
    from ea_print.site_sections import compare, flow, parse_row, same_place  # noqa: F401
    r = parse_row("36. | September 18. | Aarau. | IV evangelische Städte. | 1. 2. 11. 12.")
    assert (r["no"], r["date"], r["place"]) == (36, "September 18.", "Aarau")
    r = parse_row("1. Januar 9. | Brunnen. | Schwyz und Nidwalden. | 4. 6.")
    assert (r["no"], r["place"]) == (1, "Brunnen") and r["date"].startswith("Januar 9")
    r = parse_row("132. April 10. Lucern. V katholische Orte. 3. 6. 8.")
    assert (r["no"], r["place"]) == (132, "Lucern")
    r = parse_row("150. nach 17. September. Altorf. — 6.")
    assert (r["no"], r["place"]) == (150, "Altorf")
    r = parse_row("9. | nach 24. Juni. | Luggarus. | XII Orte [Jahrrechnung]. | 1. 8.")
    assert r["place"] == "Luggarus"
    assert parse_row("2 Bern, 3 Lucern, 4 Schwyz") is None and parse_row("1618.") is None
    assert same_place("Petterlingen", "Patterlingen") and same_place("Paradies", "Kloster Paradies")
    assert not same_place("Brunnen", "Lucern")


def test_preface_paragraphs():
    from ea_print.site_sections import flow
    t = ("Als im Jahr 1852 die Fortsetzung der schon im Jahr 1839 begonnenen Samm-\n"
         "lung angeordnet wurde, übernahm Hr. Meyer von Knonau die Bearbeitung des\n"
         "Bandes, kam aber kaum dazu.\n"
         "In dem Nachlasse des Hrn. Meyer fand sich nur sehr Weniges vor, was für\n"
         "die Arbeit hätte verwendet werden können; die Aufgabe mußte daher so\n"
         "aufgefaßt werden.")
    ps = flow(t)
    assert len(ps) == 2 and "Sammlung" in ps[0]


def test_meeting_place():
    from ea_print.places import clean_place, meeting_place
    assert meeting_place({"place": "St", "heading": ["395.", "St. Gallen. 1452, 12. October (Donstag vor Sant Gallentag)."]}) == "St. Gallen"
    assert meeting_place({"place": "Kloster St", "heading": ["5.", "Kloster St. Urban. 1520, 3. Mai."]}) == "Kloster St. Urban"
    assert meeting_place({"place": "Baden", "heading": ["1.", "Baden. 1500, 1. Mai."]}) == "Baden"
    assert clean_place("Greyerz (?)") == "Greyerz"
    assert clean_place("Bern und Freiburg") == "Bern"
    assert clean_place("Zürich (zu den Predigern)") == "Zürich"
    assert clean_place("Lichtensteig und Wattwyl") == "Lichtensteig"


def test_gist_for_bare_titles():
    from ea_print.superindex import gist
    r = {"items": [{"text": "1244, 8. Juli. Lucern. Vergleich über unbekannte Streitigkeiten zwischen den Burgern"}]}
    assert gist(r).startswith("Vergleich über")
    r = {"items": [{"text": "1383, 5/6. April. Brugg. Herzog Leopold von Oesterreich nimmt die Stadt Basel auf"}]}
    assert gist(r).startswith("Herzog Leopold")
    r = {"items": [{"text": "1250, Verbindung der rheinischen Städte unter sich bis Rheinfelden und mit Solothurn"}]}
    assert gist(r).startswith("Verbindung")


def test_piece_title_without_number_place_date():
    from ea_print.superindex import piece_title
    r = {"part": "edition", "no": 51, "place": "Sarnen", "heading": ["51.", "Sarnen. 1332, 22. August (Samstag nach Mitte Ougsten)."],
         "items": [{"kind": "referat", "text": "Rudolf von Dedisried, Landammann, und die Landleute von Unterwalden"}]}
    assert piece_title(r).startswith("Rudolf von Dedisried")
    r = {"part": "edition", "no": 229, "place": "Lucern", "heading": ["229.", "Conferenz der V katholischen Orte.", "Lucern. 1593, 11. Mai."],
         "items": []}
    assert piece_title(r) == "Conferenz der V katholischen Orte"
    r = {"part": "edition", "no": 624, "place": None, "heading": ["624.", "Einsiedeln.", "1498, 22. October (Montag post Galli)."],
         "items": [{"kind": "referat", "text": "Da allerlei Gerüchte ausgehen"}]}
    assert piece_title(r) == "Da allerlei Gerüchte ausgehen"
    assert piece_title({"part": "anhang", "no": 7, "heading": ["7."], "items": []}) == "7."


def test_ea_head_and_refine():
    from ea_print.places import ea_head, ea_refine, name_key
    assert ea_head("Gallen, St., Stadt") == "St. Gallen"
    assert ea_head("Freiburg in Uechtland") == "Freiburg"
    assert ea_head("Bünden (III Bünde)") == "Bünden"
    assert ea_head("Lauis, Schloß und Herrschaft") == "Lauis"
    pt = {"name": "Rapperswil", "lat": 47.2266, "lon": 8.8184, "qid": None, "canton": None}
    rows = [{"label": "Rapperswyl", "lat": None, "lon": None, "confidence": "unresolved", "source": None},
            {"label": "Verhältnisse zu Frankreich", "lat": None, "lon": None, "confidence": "unresolved", "source": None},
            {"label": "Frankreich", "lat": None, "lon": None, "confidence": "unresolved", "source": None}]
    n = ea_refine(rows, {name_key("Rapperswyl"): pt}, None)
    assert rows[0]["lat"] == 47.2266 and rows[0]["confidence"] == "wahrscheinlich"
    assert rows[1]["note"].startswith("Sachstichwort") and rows[2]["note"].startswith("Land")
    assert n == {"prior": 1, "topic": 1, "land": 1}


def test_reattach_orphans():
    from ea_print.superindex import place_like, reattach_orphans
    assert place_like("Stein am Rhein") and place_like("en Ochetaz") and place_like("an der Treib")
    assert place_like("Plagne (Plaigne, Blentsch)") and place_like("des Croisettes")
    assert not place_like("Verhandlungen wegen Genf") and not place_like("Gefährdung des Besitzes")
    assert not place_like("Rüstungen") and not place_like("an Zürich")
    sec = "Orts-Register."
    rows = [{"id": str(i), "volume": "X", "section": sec, "type": "place", "lemma": lab, "parent": None}
            for i, lab in enumerate(["Bern.", "Verhandlungen wegen Genf.", "Bündnisse", "(Bern, Forts.)",
                                     "Schreiben an den Herzog", "Biel."])]
    n = reattach_orphans(rows)
    assert [r["parent"] for r in rows] == [None, "Bern", "Bern", None, "Bern", None]
    assert n == {"reattached": 3}


def test_art_of():
    from ea_print.site_map import art_of
    assert art_of({"kind": "Gemeineidgenössische Tagsatzung"}) == "Tagsatzung"
    assert art_of({"kind": "Conferenz der V katholischen Orte"}) == "Conferenz"
    assert art_of({"kind": "Jahrrechnung der die IV ennetbirgischen Vogteien regierenden XII Orte zu"}) == "Jahrrechnung"
    assert art_of({"heading": ["81.", "Rechtstag.", "Kloster St. Gallen. 1559"]}) == "Rechtstag"
    assert art_of({"heading": ["5.", "Lucern. 1450, 3. März."]}) == "Tag"


def test_piecelinks_reason():
    from ea_print.piecelinks import reason
    assert reason([0.84, 0.3, 0.5, 1.0, 1.0, 1.0, 4, 3]) == \
        "Verweis · Referat 0.84 · 4 gemeinsame Registereinträge · 3 gemeinsame Gesandte · gleicher Tagungsort"
    assert reason([0.0, 0.1, 0.0, 0.5, 0.0, 0.0, 1, 0]) == "1 gemeinsamer Registereintrag"


def test_chains_communities_and_prune():
    import networkx as nx
    from ea_print.chains import communities, prune
    g = nx.Graph()
    for a, b in [("a", "b"), ("b", "c"), ("a", "c"), ("x", "y"), ("y", "z"), ("x", "z")]:
        g.add_edge(a, b, weight=.7)
    g.add_edge("c", "x", weight=.46)
    g.add_edge("c", "loose", weight=.5)
    cs = sorted(sorted(c) for c in communities(g, 1.0, 80, 1))
    assert ["a", "b", "c"] in [sorted(set(c) - {"loose"}) for c in cs]
    assert prune(g, {"a", "b", "c", "loose"}, .6) == {"a", "b", "c"}


def test_chains_short_label():
    from ea_print.chains import short
    assert short("Landgrafschaft Thurgau, Salzsachen. [Acht Orte") == "Landgrafschaft Thurgau, Salzsachen"
    assert short("Sanitätswesen (Pest, Contagion)") == "Sanitätswesen"
    assert len(short("Wort " * 30)) <= 60


def test_chains_nameable_and_gaps():
    import networkx as nx
    from ea_print.chains import nameable, short, split_gaps
    assert nameable("Landfriede, zweiter") and not nameable("zu Freiburg") and not nameable("2) Neue Bündnisse")
    assert not nameable("läumdungen") and not nameable("(Bern, Forts.)")
    assert short("Orbe mit Tscherliz, Orbe mit Tscherliz") == "Orbe mit Tscherliz"
    g = nx.Graph()
    year = {"a": 1468, "b": 1468, "c": 1529, "d": 1531, "e": 1700, "f": 1701}
    for x, y in [("a", "b"), ("b", "c"), ("c", "d"), ("d", "e"), ("d", "f"), ("c", "e"), ("e", "f")]:
        g.add_edge(x, y, weight=.5)
    parts = sorted(sorted(p) for p in split_gaps(g, set(year), year, 20, 2))
    assert parts == [["a", "b"], ["c", "d", "e", "f"]]   # one link over 1468–1529: cut; two over 1531–1700: kept


def test_repair_lines(monkeypatch):
    from collections import Counter
    from ea_print import superindex as si
    monkeypatch.setattr(si, "corpus_words", lambda: Counter({"Besondere": 50, "Verhältnisse": 80, "Waffen": 40}))
    assert si.fix_long_s("Befondere Verhältniffe") == "Besondere Verhältnisse"
    assert si.fix_long_s("Waffen") == "Waffen"
    e = lambda i, lemma, parent=None, refs=(): {"id": i, "volume": "V", "section": "Materien-Register.", "type": "subject",
                                                 "lemma": lemma, "parent": parent, "refs": list(refs)}
    rows = [e(1, "Spitäler"), e(2, "Spital zu Baden", "Spitäler"), e(3, "zu Freiburg"), e(4, "Münzen", refs=[{"page": "1"}]),
            e(5, "171*", refs=[{"page": "2"}]), e(6, "Kronen")]
    n = si.repair_lines(rows)
    assert rows[2]["parent"] == "Spitäler" and n["subject_sub"] == 1
    assert [r["id"] for r in rows] == [1, 2, 3, 4, 6] and len(rows[3]["refs"]) == 2


def test_chains_same_names(monkeypatch):
    from ea_print import chains as ch
    monkeypatch.setattr(ch, "article_rubric", lambda: {"H#art-1": ("Grandson", "Amtsrechnung", None),
                                                       "H#art-2": ("Grandson", "Amtsrechnung", None),
                                                       "H#art-3": ("Bellenz", "Riviera", None),
                                                       "H#art-4": ("Bellenz", "Riviera", None)})
    monkeypatch.setattr(ch, "article_words", lambda: ({"H#art-3": (None, {"Zoll"}), "H#art-4": (None, {"Brücke"})}, {}))
    a = {"label": "Grandson, Amtsrechnung · Zehnten", "centre": "H#art-1", "years": [1560, 1561], "members": [["H#art-1", 1560]]}
    b = {"label": "Grandson, Amtsrechnung · Zehnten", "centre": "H#art-2", "years": [1580, 1581], "members": [["H#art-2", 1580]]}
    c = {"label": "Bellenz, Riviera", "centre": "H#art-3", "years": [1700, 1701], "members": [["H#art-3", 1700]]}
    d = {"label": "Bellenz, Riviera", "centre": "H#art-4", "years": [1750, 1751], "members": [["H#art-4", 1750]]}
    out, merged, named = ch.same_names([a, b, c, d])
    assert merged == 1 and named == 2 and len(out) == 3
    assert {x["label"] for x in out} == {"Grandson, Amtsrechnung · Zehnten", "Bellenz, Riviera · Zoll", "Bellenz, Riviera · Brücke"}
    assert ch.chain_id(a) == ch.chain_id(dict(a, label="x")) and ch.short("Bellenz, Riviera, 1792") == "Bellenz, Riviera"


def test_areas_table():
    import re
    from ea_print.areas import rows
    rs = rows()
    assert len(rs) >= 10 and all(r["osm"] and r["period"] and r["note"] for r in rs)
    th = next(r for r in rs if r["area"] == "Landgrafschaft Thurgau")
    assert re.search(th["register"], "Thurgau, Landgrafschaft") and not re.search(th["register"], "Thurgauer Wachtordnung")


def test_authority_other_people():
    """Links that looked right by the name only: an article without a forename, a child, a forename taken for a surname."""
    from ea_print.authority import link
    def h(i, fn, b, d, title=""):
        return {"id": i, "title": title, "birth": b, "death": d, "fn": fn, "qid": None, "gnd": None, "stand": None, "desc": ""}
    hls = {"fucs": [h("1", [], 1624, 1689)], "fuks": [h("1", [], 1624, 1689)], "fehr": [h("2", ["iohannes"], 1763, 1823, "Johannes Fehr")],
           "grob": [h("3", ["iost"], 1611, 1692, "Jost Grob")], "uermigli": [h("4", ["petrus", "martir"], 1499, 1562)]}
    wd = {"martir": [dict(h("Q4", ["peter"], 1499, 1562), hls="4", born=None)]}
    ps = [{"id": str(i), "type": "person", "label": x, "refs": [], "years": y, "cited": c} for i, (x, y, c) in enumerate([
        ("Fuchs, Martin", [1649, 1680], [1649, 1660]), ("Fehr, Johann Jakob", [1778, 1830], [1795, 1795]), ("Grob, Jost", [1618, 1680], [1618, 1618]),
        ("Martir, Peter, Lauis", [1549, 1555], [1554, 1554]), ("Grob, Jost", [1618, 1680], [1640, 1650])])]
    link(ps, [], hls=hls, ssrq=({}, {}), wd=wd, kf=({}, {}))
    assert [bool((p.get("authority") or {}).get("hls")) for p in ps] == [False, False, False, False, True]
