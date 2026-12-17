from ea_print import norm
from ea_print.segment import parse_date, parse_envoys, parse_heading, split_items


def test_dates():
    assert parse_date("1618, 1. bis 20. Juli") == ("1618-07-01", "1618-07-20", 1618)
    assert parse_date("17. bis 31. August 1779") == ("1779-08-17", "1779-08-31", 1779)
    assert parse_date("1431, 7. Mai (an dem nechsten Montag nach des hl. Crütz tag)") == ("1431-05-07", "1431-05-07", 1431)
    assert parse_date("1618, 30. Juni bis 2. Juli") == ("1618-06-30", "1618-07-02", 1618)
    assert parse_date("im September 1779") == ("1779-09", "1779-09", 1779)
    assert parse_date("ohne Datum") == (None, None, None)


def test_heading_styles():
    h = parse_heading(["24.", "Jahrrechnungs-Tagsatzung.", "Baden. 1618, 1. bis 20. Juli."])
    assert (h["no"], h["kind"], h["place"], h["date_from"]) == (24, "Jahrrechnungs-Tagsatzung", "Baden", "1618-07-01")
    h = parse_heading(["22.", "Jahrrechnung der die Vogteien Bellenz regierenden Stände.", "Bellenz, im September 1779."])
    assert (h["place"], h["date_from"]) == ("Bellenz", "1779-09")
    h = parse_heading(["137.", "1431, 7. Mai (an dem nechsten Montag nach des hl. Crütz tag, als es funden ward)."])
    assert (h["no"], h["place"], h["year"]) == (137, None, 1431)
    h = parse_heading(["105.", "Conferenzen der katholischen Gesandtschaften",
                       "während der gemeineidgenössischen Tagsatzung im Juli 1785."])
    assert h["kind"] == "Conferenzen der katholischen Gesandtschaften" and h["place"] is None and h["date_from"] == "1785-07"


def test_envoys():
    env, unknown, _ = parse_envoys("Gesandte: Uri. Heinrich Trösch, Landammann; Melchior Megnet, Alt-Landammann und "
                                "Landshauptmann. Unterwalden. Johann Leu, Landammann, von Nidwalden. Venedig. "
                                "Antonio Antelmi und Pietro Vico.")
    assert [e["name"] for e in env] == ["Heinrich Trösch", "Melchior Megnet", "Johann Leu", "Antonio Antelmi", "Pietro Vico"]
    assert env[1]["amt"] == "Alt-Landammann und Landshauptmann" and env[2]["sub"] == "Nidwalden" and not unknown


def test_items_in_sequence_only():
    text = "Heimzubringen. q. Es weiß jeder Bote, was m. g. Herren wollen. r. „Sind ingedenk.“ s. (Nachtrag.) t. Da Zürich"
    parts, last = split_items(text, "p")
    assert [p[0] for p in parts] == [None, "q", "r", "s", "t"] and last == "t"
    parts, _ = split_items("a. Erstens u. s. w. Dann b. Zweitens.", None)
    assert [p[0] for p in parts] == ["a", "b"]


def test_norm():
    b = norm.blocks("[FOOTER]\n158 Juni 1442.\n[TEXT]\nkünig 2c., Walt⸗\nhut² fie\n[FOOTNOTE]\n¹) Note")
    assert b == [("HEADER", ["158 Juni 1442."]), ("TEXT", ["künig ꝛc., Walt-", "hut^{2} sie"]), ("NOTES", ["^{1}) Note"])]


def test_envoy_cross_references():
    from ea_print.segment import parse_envoys
    env, _, refs = parse_envoys("Glarus. Caspar Joseph Hauser, des Rathes und Landvogt zu Gaster. Man sehe Vogtei Uznach Art. 6 bis 13.")
    assert env[-1]["amt"] == "des Rathes und Landvogt zu Gaster"
    assert refs == ["Man sehe Vogtei Uznach Art. 6 bis 13"]
    env, unknown, refs = parse_envoys("Landvögte. Art. 158; Luggaruß und Mainthal. Art. 489; Justizsachen. Art. 507.")
    assert env == [] and unknown == [] and refs


def test_lead_date_and_kind():
    from ea_print.segment import LEAD_DATE, LEAD_KIND, parse_date
    m = LEAD_DATE.match("1250, Verbindung der rheinischen Städte unter sich bis Rheinfelden")
    assert m.group(1) == "1250"
    m = LEAD_DATE.match("1291, 1. August. Bund der drei Waldstätte")
    assert parse_date(m.group(1))[0] == "1291-08-01"
    m = LEAD_KIND.match("Tag der V Orte. — (Der Abschied fehlt.) Daß ungefähr …")
    assert m.group(1) == "Tag der V Orte"
    assert LEAD_KIND.match("Botschaften von Zürich und Bern handeln (unter Anderm) in folgenden Geschäften: a. …") is None


def test_split_articles_styles():
    from ea_print.segment import split_articles
    nos = lambda *t: [n for b in split_articles(list(t)) for n, _ in b if n]
    t = ("Art. 1. (1681). Die Malefizrechnung wird genehmigt. Absch. 6. w. — 2. Die Amtsrechnung wird gutgeheissen. "
         "Absch. 6. aa. 3. (1682). Die Rechnung wird genehmigt; 1. Keine Obrigkeit soll … Absch. 31. t.")
    assert nos(t) == [(1, 1), (2, 2), (3, 3)]                       # "3." after a lost separator, "1." inside text
    assert nos("Art. 38. Ablegung der Kirchenrechnung. § 1. || 39. 1781 u. 1782. Weil … § 2.") == [(38, 38), (39, 39)]
    assert nos("26. Sebastian del Co soll abhelfen. § 9. || 27. Aehnlicher Auftrag. § 10.") == [(26, 26), (27, 27)]
    # several articles in one, the stop lost
    assert nos("Art. 4. Es bleibt dabei. Absch. 7. a. — 5. u. 6. (1568). Der Vogt soll. Absch. 8. b. — 7 (1569). Ebenso. Absch. 9. c."
               ) == [(4, 4), (5, 6), (7, 7)]


def test_split_articles_gap():
    """A lost number costs its article, not the rest of the Herrschaft (4/2 II Thurgau had 3 articles instead of 573)."""
    from ea_print.segment import split_articles
    t = [f"— {n}. Verhandlung des Landvogts. Absch. {n + 3}. a." for n in (1, 2, 3, 40, 41, 42, 43, 44)]
    t.insert(2, "Der Landvogt ordnet: 1. Niemand soll. 2. Jeder soll. 3. Keiner darf. 4. Wer aber.")     # a list, no articles
    assert [n[0] for b in split_articles(t) for n, _ in b if n] == [1, 2, 3, 40, 41, 42, 43, 44]


def test_split_articles_margin():
    """The number stood in the margin beside the line in which the article begins."""
    from ea_print.segment import split_articles
    (b,) = split_articles(["63. Der Landvogt soll anwesend sein, damit die 64.III Städte nicht aufgehalten werden. Absch. 357. o. — "
                           "Die Rechnungen sollen Niemandem gezeigt werden. Absch. 357. u. — 65. (1702). Aus beiden Rechnungen."])
    assert [n for n, _ in b] == [(63, 63), (64, 64), (65, 65)]
    assert b[0][1].endswith("damit die III Städte nicht aufgehalten werden. Absch. 357. o.") and b[1][1].startswith("Die Rechnungen")


def test_citing():
    from ea_print.segment import citing
    p = {"H01": {"absch": [{"no": 5, "sig": "a"}]}, "H02": {"absch": [{"no": 415, "sig": "f"}]}, "H03": {"absch": []}}
    assert citing(p, 415, "f", ["H01"]) == "H02" and citing(p, 415, "x", []) == "H02" and citing(p, 9, "a", ["H01"]) is None
    assert citing(p, 415, "x", [], named=True) is None


def test_move_tails():
    from ea_print.segment import move_tails
    a = lambda *ns: [{"no": n, "topic": None, "text": f"t{n}", "pb": "p"} for n in ns]
    rs = [{"part": "herrschaft", "articles": a(*range(1, 11)), "intro": []},
          {"part": "herrschaft", "articles": a(11, 12, *range(1, 9)), "intro": [{"head": None, "text": "Schluss", "pb": "p"}]}]
    move_tails(rs)
    assert [x["no"] for x in rs[0]["articles"]] == list(range(1, 13)) and rs[0]["articles"][9]["text"] == "t10 Schluss"
    assert [x["no"] for x in rs[1]["articles"]] == list(range(1, 9)) and not rs[1]["intro"]


def test_parse_xref_table():
    from ea_print.segment import expand_groups, parse_xref
    items = parse_xref("Man sehe das Verhandelte im Abschnitte Herrschaftsangelegenheiten: Landvogtei Luggarus. "
                       "e. Art. 165. Kirchliches. Landvogtei Mainthal. a, c, d. Art. 202–204. Justizsachen. "
                       "b. Art. 195 Beamte. „ „ f. „ 99. Polizeiliches.")
    got = [(i["sig"], i["target"]["herrschaft"], i["target"]["art"]) for i in items]
    assert got == [("e", "Landvogtei Luggarus", 165), ("a", "Landvogtei Mainthal", 202), ("c", "Landvogtei Mainthal", 203),
                   ("d", "Landvogtei Mainthal", 204), ("b", "Landvogtei Mainthal", 195), ("f", "Landvogtei Mainthal", 99)]
    assert expand_groups("ab. c, d. (S. u. Baden.) e. Text") == "ab. c. (S. u. Baden.) d. (S. u. Baden.) e. Text"


def test_resolve_herrschaft():
    from ea_print.segment import find_art_refs, herrschaft_in, resolve_herrschaft
    secs = {"Landgrafschaft Thurgau.": "H02", "Luggarus und Mainthal.": "H12", "Luggarus oder Locarno.": "H13",
            "Landvogtei Freiämter.": "H06", "Deutsche gemeine Vogteien überhaupt.": "H01"}
    assert resolve_herrschaft("Thurgau", secs) == ["H02"]
    assert resolve_herrschaft("Freie Aemter", secs) == ["H06"]
    assert resolve_herrschaft("Deutfche gemeine Vogteien überh", secs)[0] == "H01"
    assert resolve_herrschaft("Luggarus", secs)[0] == "H12"
    assert herrschaft_in("Jahrrechnung der die Vogteien Luggarus und Mainthal regierenden Stände", secs)[0] == "H12"
    assert find_art_refs("bei der Vogtei Uznach Art. 1 bis 5.")[0] == {"herrschaft": "Uznach", "art": 1, "art_to": 5,
                                                                        "topic": None}


def test_envoys_ort_after_dash_and_brackets():
    from ea_print.segment import parse_envoys
    t = ("Gesandte: Bern. Benedict Schütz, Vogt zu Lenzburg; (Jörg Schöni, Hofmeister zu Königsfelden.) Lucern. Hans "
         "Golder, Schultheiß. Uri. —\nSchwyz. Martin Zbächi, alt-Ammann. Unterwalden. Ammann (Niklaus) Halter. Glarus. —\n"
         "Basel. Adalbert Meyer, alt-Burgermeister. Zug. Konrad Bach-\nmann. III Bünde. (Hans von Capol, Landrichter; "
         "Hans Brun, Burgermeister; Hans Hatz, Zehngerichten=Bund.) Appenzell. Vogt (Konrad) Brüllisauer. —\nE. A. A. fol. 27 b.")
    env, _, refs = parse_envoys(t)
    got = [(x["ort"], x["name"], x["amt"], bool(x.get("bracket"))) for x in env]
    assert ("Bern", "Jörg Schöni", "Hofmeister zu Königsfelden", True) in got
    assert ("Lucern", "Hans Golder", "Schultheiß", False) in got
    assert ("Schwyz", "Martin Zbächi", "alt-Ammann", False) in got
    assert ("Basel", "Adalbert Meyer", "alt-Burgermeister", False) in got
    assert ("Unterwalden", "Niklaus Halter", "Ammann", False) in got
    assert ("Zug", "Konrad Bachmann", None, False) in got
    assert [x[3] for x in got if x[0] == "III Bünde"] == [True, True, True]
    assert ("Appenzell", "Konrad Brüllisauer", "Vogt", False) in got
    assert not [x for x in got if x[0] in ("Uri", "Glarus")]
    assert refs == ["E. A. A. fol. 27 b."]


def test_anhang_notes_link_to_abschied():
    from ea_print.segment import link_notes
    recs = [{"id": "EA_8-0005", "part": "edition", "no": 5, "sub": None, "printed": ["2", "3"]},
            {"id": "EA_8-0006", "part": "edition", "no": 6, "sub": None, "printed": ["6", "7"]},
            {"id": "EA_8-N001", "part": "anhang", "heading": ["Zu Seite 7."]},
            {"id": "EA_8-N002", "part": "anhang", "heading": ["Zu Abschied 5. (Seite 2. 3. 5.)"]},
            {"id": "EA_8-N003", "part": "anhang", "heading": ["Zu Abschied, 6 i. (Seite 16.)"]},
            {"id": "EA_8-N004", "part": "anhang", "heading": ["F. Großbritannien."]}]
    link_notes(recs)
    assert recs[2]["about"] == {"piece": "EA_8-0006", "sig": None, "pages": ["7"]}
    assert recs[3]["about"] == {"piece": "EA_8-0005", "sig": None, "pages": ["2", "3", "5"]}
    assert recs[4]["about"]["piece"] == "EA_8-0006" and recs[4]["about"]["sig"] == "i"
    assert "about" not in recs[5] and recs[5]["kind"] == "F. Großbritannien"


def test_fill_printed():
    from ea_print.inventory import fill_printed
    pm = [{"pdf": i, "printed": p, "kind": k, "section": None} for i, (p, k) in enumerate(
        [(None, "front"), (None, "edition"), ("2", "edition"), (None, "edition"), (None, "edition"), ("5", "edition"),
         (None, "anhang"), ("8", "anhang"), (None, "anhang"), ("12", "anhang")])]
    st = fill_printed({"parts": [], "page_map": pm})
    assert [p["printed"] for p in st["page_map"]] == [None, "1", "2", "3", "4", "5", "7", "8", None, "12"]


def test_assign_numbers():
    from ea_print.segment import assign_numbers
    def run(ns, dated=True):
        return assign_numbers([(n, None, dated) for n in ns])
    assert run([41, 42, 48, 44, 45, 46, 47, 48, 49]) == [41, 42, 43, 44, 45, 46, 47, 48, 49]     # Bd. 4/2 I: 43 read as 48
    assert run([581, 582, 583, 384, 385, 386, 387, 588, 589]) == list(range(581, 590))
    assert run([359, 603, 361]) == [359, 360, 361]                                               # misprinted in Bd. 6/1 I
    assert run([69, 77, 78, 79, 80]) == [69, 77, 78, 79, 80]                                     # pages missing: a real jump
    assert run([721, 723, 722, 724, 725]) == [721, 723, 722, 724, 725]                           # printed out of order
    assert assign_numbers([(52, None, True), (2, None, False), (53, None, True), (53, "a", True)]) == [52, None, 53, 53]


def test_heading_number_inside():
    from ea_print.segment import heading_number
    h = ["Man sehe auch im Abschnitte Herrschaftsangelegenheiten:", "Art. 14. 15.", "17.", "Conferenz von Zürich.", "Baden, 9. Mai 1713."]
    assert [heading_number(h, i) for i in range(5)] == [None, None, (17, None), None, None]
    assert heading_number(["<b>732.</b>", "Zürich. 1517, 14. December"], 0) == (732, None)
    assert heading_number(["* 935.", "Solothurn. 1616"], 0) == (935, None) and heading_number(["29, B.", "Beitritt"], 0) == (29, "b")


def test_reading_order():
    from ea_print.inventory import reading_order
    o = reading_order("EA_7_1", 500)
    assert o[400:406] == [400, 403, 404, 401, 402, 405] and len(o) == 500
    o = reading_order("EA_3_1", 100)
    assert o[78:90] == [78, 79, 9065, 9066, 9067, 9068, 9069, 9070, 9071, 9072, 80, 81]


def test_roman_and_list_rows():
    from ea_print.segment import roman
    from ea_print.site_sections import parse_row, same_place
    assert [roman(x) for x in ("I", "IV", "IX", "XIV", "XIX", "XXIII")] == [1, 4, 9, 14, 19, 23]
    assert parse_row("33 | September 22. | Altorf. | Uri, Schwyz und Nidwalden. | 6.")["no"] == 33
    r = parse_row("452. Nov. 12. bis 13. Dec. Malans. Vermittlungsconf. v. Zürich u. Bern")
    assert r["place"] == "Malans"
    assert parse_row("462. Mai 10–11. Marthalen. Zürich und Schaffhausen. 1. 12.")["place"] == "Marthalen"
    assert parse_row("723.|In der Fasten.|Rapperswyl.|Zürich, Schwyz und Glarus.|1.")["place"] == "Rapperswyl"
    assert same_place("An d. Sense", "An der Sense") and same_place("Elgg", "Elgau (Elgg)")
    assert same_place("Wattwyl u. Lichtensteig", "Lichtensteig und Wattwyl") and not same_place("Lauis", "Brunnen")


def test_dates_are_not_items():
    from ea_print.segment import item_ids, split_items
    parts, _ = split_items("Die Urkunde fehlt, bezeugt durch den Bundbrief vom 1. August 1291 (unten Absch. 2).", None)
    assert [p[0] for p in parts] == [None]
    parts, _ = split_items("a. Erstens. b. Am 8. und 9. September Tag zu Baden. c. Drittens.", None)
    assert [p[0] for p in parts] == ["a", "b", "c"]
    parts, _ = split_items("Wird beschlossen: 1. Die Boten sollen reiten. 2. Jedes Ort zahlt.", None)
    assert [p[0] for p in parts] == [None, "1", "2"]
    items = [{"sig": None}, {"sig": "a"}, {"sig": "b"}, {"sig": "a"}]
    item_ids(items)
    assert [i["pid"] for i in items] == ["p-0", "p-a", "p-b", "p-a.2"]


def test_long_s_fix_and_broken_words():
    from ea_print import norm
    from ea_print.ocr import fs_fix
    from ea_print.segment import dehyphen
    assert fs_fix("ab feiten Fedem Eidgenoffen") == "ab feiten Jedem Eidgenossen"
    # right words of the sources that only look misread
    for ok in ("eine feine Mark Silber", "Fache im Rhein", "Hans Felber", "zum oftern mal", "Walter Cleff"):
        assert fs_fix(ok) == ok
    assert fs_fix("ihn in seinem Besitz und vor feine Gerichte") == "ihn in seinem Besitz und vor seine Gerichte"
    # «Eid-|gnoffen» only after joining; «gnoffen» alone at the start of the second line is left for that
    (lab, lines), = norm.blocks("[TEXT]\nuns Eid-\ngnoffen und Klofter-\nleute, Klofter")
    assert lines == ["uns Eid-", "gnoffen und Klofter-", "leute, Kloster"]
    assert dehyphen(lines[:2]).startswith("uns Eidgnossen")


def test_wortlaut_fixes():
    from ea_print.segment import relabel, wortlaut_fixes
    assert relabel("EA_1-B0001", "EA_1_p0266", "quis de conspiratis dampnificatus", "TEXT", block=True) == "SOURCE"
    assert relabel("EA_1-B0001", "EA_1_p0265", "quis de conspiratis dampnificatus", "TEXT", block=True) == "TEXT"
    assert relabel("EA_3_2-0583", "EA_3_2_p0867", "Zum andern nachdem", "referat", block=False) == "quelle"
    assert relabel("EA_3_2-0583", "EA_3_2_p0867", "Zum andern nachdem", "TEXT", block=True) == "TEXT"
    assert {a for v in wortlaut_fixes().values() for _, a in v} <= {"SOURCE", "HEADER", "TEXT", "NOTES", "quelle", "referat",
                                                                   "referat+quelle"}
    assert relabel("EA_2-B0058", "EA_2_p0952", "Pergamentene Urkunde mit anhängendem königlichem Siegel.", "SOURCE",
                   block=True) == "NOTES"


def test_editor_tail():
    from ea_print.segment import editor_tail
    assert editor_tail("„Herr Landtamman ist Gesandter gen Brunen worden.“ — Ein Abschied hat sich nicht vorgefunden.")
    assert editor_tail("„Uf hüt sind die botten erschinen.“ (Nidwaldner Protokoll vom 16. November 1596. — Der Abschied fehlt.)")
    assert not editor_tail("„Uf hüt sind die botten erschinen.“")                      # nothing after the quotation
    assert not editor_tail("„Vff Mittwuchen“ wider vß dem pann zuo helfen vnd ouch der lütpriester das gotswort soll nit predigen")
    assert not editor_tail("„Uf hüt.“ Das Schreiben lautet: „Als dann die botten von den Orten")  # quotation left open
    assert not editor_tail("Der Rath beschließt, „daß sy kommen“ sollen und die Boten der Orte das melden")


def test_year_part():
    from ea_print.segment import year_part
    assert year_part("1556.") == (1556, "") and year_part("1619–1623.") == (False, "")
    assert year_part("1717. Art. 569. Abnahme der Amtsrechnung.") == (1717, "Art. 569. Abnahme der Amtsrechnung.")
    assert year_part("1741. [Die XII zu Lauis regierenden Orte.]") == (1741, "")
    assert year_part("1778. Januar. Art. 1—5. Mai. Art. 6—13.") == (1778, "")
    assert year_part("1785. (Man sehe Seite 102. Abschied 103.) 1786. Januar. (Man sehe Seite 110.) Mai.") == (1786, "")
    assert year_part("1. Beeidigung von Beamten.") is None and year_part("Landschreiber zu Bellenz.") is None


def test_year_heading_ends_list():
    """The lists of officials come first, then the articles by years: «Landschreiber» is not their topic."""
    from types import SimpleNamespace
    from ea_print.segment import record_herrschaft
    flow = [("HEADING", ["Landschreiber zu Bellenz."], "p1"), ("TEXT", ["1652. Joh. Leonhard Betschart."], "p1"),
            ("HEADING", ["1649."], "p1"), ("TEXT", ["Art. 1. Uri wird gemahnt. Absch. 4. a. — 2. Ebenso Schwyz. Absch. 5. b."], "p1"),
            ("HEADING", ["b. In Bollenz"], "p1"), ("HEADING", ["1650."], "p2"), ("TEXT", ["Art. 3. Es bleibt dabei. Absch. 9. c."], "p2")]
    r = record_herrschaft(SimpleNamespace(id="X-H1", volume="X", part="herrschaft", section="Bellenz.", flow=flow, notes=[],
                                          pages=["p1", "p2"], printed=["1", "2"], head_lines=[]))
    assert [(a["no"], a["topic"], a["sub"], a["year"]) for a in r["articles"]] == [
        (1, None, None, 1649), (2, None, None, 1649), (3, None, None, 1650)]
    assert r["intro"][0]["head"] == "Landschreiber zu Bellenz"


def test_heading_parts():
    from ea_print.titel import heading_parts
    parts, rest = heading_parts("18. Judicatur- und Competenzconflicte. A. Mit dem Bischof von Constanz. [Acht Orte: Art. 402—405. 411; "
                                "Zürich und Bern: Art. 406.] a. Wegen Verantwortung der Obervögte.")
    assert [(k, t) for k, t, _ in parts] == [("18", "Judicatur- und Competenzconflicte"), ("A", "Mit dem Bischof von Constanz"),
                                             ("a", "Wegen Verantwortung der Obervögte")]
    assert parts[1][2].startswith("Acht Orte: Art. 402") and rest == ""
    assert heading_parts("f. Scharfrichter. Art. 384. (1745.) Es wird bewilligt.") == (
        [("f", "Scharfrichter", "")], "Art. 384. (1745.) Es wird bewilligt.")
    assert heading_parts("c. Zwischen dem Thurgau und den [sanctgallischen] Malefizgerichten.")[0][0][1].endswith("[sanctgallischen] Malefizgerichten")


def test_heading_levels():
    from ea_print.titel import levels
    # "30. Stifte und Klöster": a. b.(a. b.) c.(a. b. c.) d. e.(a. b.) — the small letters on two levels
    assert levels("30 a b a b c a b c d e a b f 31 a".split()) == [0, 1, 1, 2, 2, 1, 2, 2, 2, 1, 1, 2, 2, 1, 0, 1]
    assert levels("18 A a b c B a b 19 a α b c d b c".split()) == [0, 1, 2, 2, 2, 1, 2, 2, 0, 1, 2, 2, 2, 2, 1, 1]
    assert levels("12 A a i k 1 m B a 13".split()) == [0, 1, 2, 2, 2, 2, 2, 1, 2, 0]        # "1." for "l."
    assert levels("6 I a b c II d e 7".split()) == [0, 1, 2, 2, 2, 1, 2, 2, 0]         # the letters run on


def test_titles_in_running_text():
    from types import SimpleNamespace
    from ea_print.segment import record_herrschaft
    flow = [("HEADING", ["Landgrafschaft Thurgau."], "p1"), ("HEADING", ["19. Justizsachen."], "p1"),
            ("HEADING", ["m. Bestellung der Richter."], "p1"),
            ("TEXT", ["Art. 686. (1770.) Man bleibt dabei. Absch. 208, § 34.", "n. Gerichtskosten und Taxen für Appella-", "tionsbriefe.",
                      "Art. 687. (1760.) Der Landvogt berichtet. Absch. 201, § 36. || 688. (1761.) Zwei Punkte:", "a. Der erste Punkt.",
                      "b. Der zweite Punkt. Absch. 217, § 37.", "o. Fürkauf. Art. 689. (1762.) Es wird ge-", "nehmigt. Absch. 217, § 38."], "p1"),
            ("HEADING", ["690. (1765.)"], "p2"), ("TEXT", ["Einhellig genehmigt. Absch. 250, § 18."], "p2")]
    r = record_herrschaft(SimpleNamespace(id="X-H1", volume="X", part="herrschaft", section="Landgrafschaft Thurgau.", flow=flow, notes=[],
                                          pages=[1, 2], printed=["1", "2"], head_lines=[]))
    assert [(a["no"], a["topic"], a["sub"]) for a in r["articles"]] == [
        (686, "Justizsachen", "Bestellung der Richter"), (687, "Justizsachen", "Gerichtskosten und Taxen für Appellationsbriefe"),
        (688, "Justizsachen", "Gerichtskosten und Taxen für Appellationsbriefe"), (689, "Justizsachen", "Fürkauf"),
        (690, "Justizsachen", "Fürkauf")]
    assert r["articles"][2]["text"].endswith("Der zweite Punkt. Absch. 217, § 37.") and "genehmigt" in r["articles"][3]["text"]


def test_titles_from_contents():
    from ea_print.titel import contents, fill_titles
    e = contents([("INDEX", ["18. Judicatur.", "k. Wegen des Bereinigungsrechtes. 432-439.", "l. Wegen der Landesherr=", "lichkeit. 440-444.",
                             "m. Wegen Obsignation. 445. 446.", "19. Justizsachen. 447."])])
    assert e[2] == ("l", "Wegen der Landesherrlichkeit", [440, 441, 442, 443, 444]) and e[3][2] == [445, 446]
    arts = [{"no": n, "topic": "Judicatur", "sub": "Wegen der Landesherrlichkeit"} for n in range(440, 447)]
    assert fill_titles(arts, e) == 2 and arts[4]["sub"] == "Wegen der Landesherrlichkeit" and arts[5]["sub"] == "Wegen Obsignation"


def test_year_corrected_in_the_opening_of_the_text(monkeypatch):
    """Anhang of vol. 1: the year stands at the head of the text; date_fix.tsv corrects it there too."""
    from ea_print import segment

    monkeypatch.setattr(segment, "date_fixes", lambda: {"EA_1-A0042": ("1295", "1293", "lesung")})
    p = segment.Piece("EA_1", "anhang", 42, None, 42)
    p.head_lines = ["42."]
    p.flow = [("TEXT", ["1295, 26. Januar. Zürich. Vergleich, erneuert 1295."], "EA_1_p0402")]
    r = segment.record(p, {})
    assert (r["year"], r["date_from"]) == (1293, "1293-01-26")
    assert r["items"][0]["text"] == "1293, 26. Januar. Zürich. Vergleich, erneuert 1295."
