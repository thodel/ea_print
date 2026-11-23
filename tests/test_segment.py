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
    env, unknown = parse_envoys("Gesandte: Uri. Heinrich Trösch, Landammann; Melchior Megnet, Alt-Landammann und "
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
