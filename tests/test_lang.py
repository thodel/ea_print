from ea_print.lang import dominant, languages

LA = ("Nos igitur christianissimi regis oratores presentium tenore notum facimus, quod cum omnibus et singulis dominis "
      "confederatis in hac causa ita conventum est, ut pax inter eos perpetuo servetur.")
FR = ("Nous avons entendu ce que vous nous avez escript par vostre messager, sur quoy vous respondons que le roy nostre "
      "sire est content de faire la paix avec les seigneurs des ligues.")
IT = ("La Serenissima Republica et il Canton di Glarona hanno fatto questa lega con li capitoli che seguono, per la "
      "conservatione della pace tra loro et delli sudditi di una parte et dell'altra.")
DE = ("Vnd als wir nun dise sach verhört, haben wir vns deß mit einhelligem rath erkennt, das die von Zug by irem alten "
      "harkommen bliben söllen, anno domini 1423, und der abscheid ad referendum genommen wird.")


def test_dominant():
    assert [dominant(x) for x in (LA, FR, IT, DE, "")] == ["la", "fr", "it", None, None]


def test_languages():
    assert languages([DE, "Der Papst antwortet: „" + LA + "“ Das nimmt jeder Bote heim."]) == ["la"]
    assert set(languages([FR, IT])) == {"fr", "it"}
    assert languages([DE]) == []
    assert languages(["Pierre de Buisson, Chevalier de Beauteville, Marquis de la Marthe, Comte de la Tour, Seigneur de "
                      "la Motte, Baron de la Roche, Vicomte de la Closure und Herr de la Barde"]) == []   # names only


def test_rich_lang():
    from ea_print.site import rich_lang
    assert rich_lang(LA).startswith('<span lang="la">')
    h = rich_lang("Der Bote meldet den Orten: „" + FR + "“ und „nit mer“ und die Orte nehmen das in den Abschied, um es heimzubringen und zu berathen.")
    assert 'lang="fr"' in h and "lang" not in h[:h.index("Nous") - 25] and h.startswith("Der Bote")
    assert 'lang="it"' in rich_lang("Der Vertrag lautet: «" + IT + "» Die Boten der Orte sollen das heimbringen, und man "
                                    "wird auf dem nächsten Tag darüber reden, was zu thun sei.")
    assert "lang=" not in rich_lang(DE)
    h = rich_lang("Erklärung des Königs an die Boten der Orte. " + FR + " Das Original liegt in dem Staatsarchiv Bern.")
    assert h.startswith('Erklärung des Königs an die Boten der Orte. <span lang="fr">Nous')
    assert h.endswith("</span>Das Original liegt in dem Staatsarchiv Bern.")


def test_segments_bilingual():
    from ea_print.lang import segments
    t = " ".join([IT, DE, IT, DE])
    seg = segments(t)
    assert "".join(x for _, x in seg) == t
    assert [k for k, _ in seg] == ["it", None, "it", None]
    q = "Der Bote meldet: „" + FR + "“ Das nimmt jeder Bote heim."
    assert not any(x.count("„") != x.count("“") for _, x in segments(q, [(q.index("„"), q.index("“") + 1)]))


def test_rich_unclosed_quotation():
    from ea_print.site import rich
    assert rich("„Anno domini 1417") == "„Anno domini 1417"                  # was cut by its last letter
    assert rich("„Anno“ domini") == '<q class="src">Anno</q> domini'
