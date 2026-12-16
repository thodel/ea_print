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
    h = rich_lang("Der Bote meldet: „" + FR + "“ und die Orte nehmen das in den Abschied, um es heimzubringen und zu berathen.")
    assert '<q class="src" lang="fr">' in h and h.startswith("Der Bote")
    assert 'lang="it"' in rich_lang("Der Vertrag lautet: «" + IT + "» Die Boten der Orte sollen das heimbringen, und man "
                                    "wird auf dem nächsten Tag darüber reden, was zu thun sei.")
    assert "lang=" not in rich_lang(DE)
