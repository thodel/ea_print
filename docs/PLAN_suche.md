# Plan: Volltextsuche und Suchmodi-Vergleich im Browser (nach «Frag mich was», Stadt.Geschichte.Basel)

Stand 11.12.2026. Vorbild: <https://dokumentation.stadtgeschichtebasel.ch/frag-mich-was/vergleich.html>,
Quellcode <https://github.com/Stadt-Geschichte-Basel/frag-mich-was>.

## Was das Vorbild macht

- **Suche** (`app.py`): eine statische marimo-Seite in WebAssembly (Pyodide) ohne Server. Drei Modi:
  - **Semantisch:** Die Frage wird im Browser eingebettet (`Xenova/multilingual-e5-small`, q8, rund 120 MB, über
    Transformers.js) und mit 6 660 Textstellen verglichen (Kosinus). Die Textstellen sind beim Bauen mit demselben Modell
    eingebettet, 384 Dimensionen, in `public/embeddings.json` (27,9 MB).
  - **Lexikalisch:** BM25 (`bm25s` in Pyodide) über Titel und Text, deutsche Stoppwörter, ohne Stammformen.
  - **Kombiniert:** Reciprocal Rank Fusion der beiden Ranglisten, `1 / (60 + Rang)`, je Publikation die beste Textstelle.
- **Vergleich** (`compare.py`, die verlinkte Seite): ein gespeicherter Bericht, kein Modell im Browser. 44 Beispielfragen
  in vier Arten (gezielte Suche, andere Formulierung, erklärende Frage, mehrere Quellen) mit erwarteten Publikationen.
  Gemessen wird **Vollständig@3/@5**: alle erwarteten Quellen unter den ersten 3 bzw. 5 Treffern. Ergebnis: semantisch
  38/40 von 44, lexikalisch 31/34, kombiniert 38/41. Die Seite zeigt je Frage die drei Trefferlisten nebeneinander.
- Stärken: kein Server, die Frage verlässt den Browser nicht, nachprüfbarer Vergleich mit Tests. Kosten: Pyodide und
  das Modell werden beim ersten Suchen geladen; der Index ist JSON.

## Was davon für EA passt und was nicht

- **Die vorhandenen Einbettungen** (qwen3-embedding-4b, 2 560 Dimensionen: `referat.npy` 33 911 Einheiten, `punkt.npy`
  57 730 Punkte) lassen sich im Browser **vergleichen**, aber keine **Frage** einbetten: Das Modell hat 4 Mrd. Parameter.
  Freie Fragen brauchen ein kleines Modell, und dann müssen auch alle Texte mit diesem Modell eingebettet sein.
- Daraus folgen zwei Teile:
  - **A. «Mehr davon» ohne Modell:** Von einem Punkt, Artikel oder Abschied aus die nächsten Punkte finden, im Browser,
    mit Filtern (Zeitraum, Band, Stand, Ort). Läuft auf den qwen-Vektoren, verkleinert.
  - **B. Freie Suche mit drei Modi** wie in Basel, mit neuen, kleinen Einbettungen (auf asteraix gerechnet).
- **Kein Pyodide.** Die EA-Website ist statisches HTML mit `app.js`. BM25, Kosinus und RRF sind in JavaScript wenige
  Zeilen; das spart rund 15 MB Laufzeit und Sekunden beim Start.
- **Sprache:** Die Regesten sind Deutsch des 19. Jh., Zitate und Aktenstücke frühneuhochdeutsch, französisch,
  italienisch, lateinisch. Lexikalisch hilft die Normalisierung aus `superindex.norm` (ſ, ů, y/i …); ob ein kleines Modell
  frühneuhochdeutsche Stellen trägt, muss der Vergleich zeigen.

## Einheiten

| | Anzahl | Zeichen |
|---|---|---|
| Punkte (`point_units`) | 57 730 | 42,7 Mio. |
| Herrschaftsartikel | 20 456 | in `units` |
| Abschiede ohne Punkte, Beilagen, Anhang | rund 13 500 | in `units` (zusammen 40,1 Mio.) |
| Aktenstücke (Wortlaut, Abschnitte zu 1 500 Zeichen) | rund 4 200 | 6,25 Mio. |

Treffer werden wie in Basel je **Abschied** zusammengefasst (beste Stelle zählt), angezeigt mit Punkt und Sprung zum Anker.

## Schritte

### 1. Fragenkatalog (Mac, ohne GPU)
- 50–60 Fragen in den vier Arten von Basel, mit erwarteten Abschieden oder Punkten. Quellen für Erwartungen:
  - von Hand (Tobias): erklärende Fragen und andere Formulierungen;
  - abgeleitet: Registereinträge mit wenigen Stücken (gezielte Suche nach Name, Ort, Sache), Ketten und die als
    «gleiches Geschäft» bewerteten Punktpaare aus #1 (mehrere Quellen).
- Datei `config/suchfragen.toml`, je Frage: Text, Art, Sprache, erwartete ids, Notiz.
- **Erledigt (11.12.2026):** 62 Fragen (18 gezielt, 19 umschrieben, 13 erklärend, 12 mehrere); 50 deutsch,
  6 französisch, 6 italienisch. Erwartet sind 110 verschiedene ids (147 Erwartungen) aus 22 Bänden, darunter Beilagen und Register-Artikel; alle
  im Text nachgeprüft. Laden und Kennzahl in `ea_print/suchfragen.py` (`load`, `vollstaendig`),
  `tests/test_suchfragen.py` prüft, dass es jede erwartete id gibt. Die abgeleiteten Erwartungen aus den
  Punktpaaren kommen dazu, wenn die Bewertungen da sind. Tobias sieht den Katalog noch durch.

### 2. Kleine Einbettungen (asteraix)
- Kandidaten mit Browser-Fassung (ONNX, Transformers.js):
  - `multilingual-e5-small` (384 Dim., q8 rund 120 MB): Basels Wahl, im Browser erprobt;
  - `embeddinggemma-300m` (768 Dim., auf 256 kürzbar, q8 rund 200–300 MB): stärker, grösser;
  - `Qwen3-Embedding-0.6B` (1 024 Dim.) nur als Obergrenze: für Besucher zu schwer.
- Alle rund 96 000 Texte mit jedem Kandidaten einbetten (sentence-transformers, GPU auf asteraix; e5-small einige
  Minuten, die anderen unter einer Stunde). Vorher `GET /train/gpu` prüfen: ATR-Läufe gehen vor. GPUStack bleibt frei.
- Gleiche Stückelung wie für qwen (`CHUNK` 1 500 Zeichen, gemittelt) bzw. Modellgrenze 512 Token; e5 mit «passage:» /
  «query:».
- **Fertig, wenn:** je Kandidat ein `.npy` mit denselben ids wie `punkt.json` und `referat.json` vorliegt.
- **Erledigt (11.12.2026):** `python -m ea_print.suchembed` schreibt `out/suche/texte.jsonl.gz` (31 MB): 57 730
  Punkte, 33 911 Einheiten, 4 404 Abschnitte aus Aktenstücken (`Stück#akt-k`, je 1 500 Zeichen, aus `source` von
  617 Stücken) und die 62 Fragen. `scripts/suche_embed_remote.py` rechnet auf asteraix (eine A40, venv `vllm`,
  Teile gemittelt und normiert, float16) nach `out/suche/vec/<modell>_<satz>.npy` + `<satz>_ids.json`, zusammen
  445 MB. Dauer: e5-small 3 min, embeddinggemma 7 min, Qwen3-0.6B 16 min. Die ids stimmen mit `punkt.json` und
  `referat.json` überein.
- **Nachtrag (16.12.2026):** Die Herrschaftsteile sind neu zerlegt (34 207 statt 21 520 Artikel). 12 220 neue oder geänderte
  Artikel stehen in `out/suche/artikel.jsonl.gz` (`python -m ea_print.suchembed artikel`), ihre Vektoren in
  `vec/gemma_artikel.npy`; sie gehen den älteren vor. Gerechnet auf der CPU von asteraix (float32, 30 min; Kosinus zu den
  GPU-Vektoren ≥ 0,9997). `referat.npy` ist mit `scripts/run_embed.sh` ergänzt (45 807 Einheiten). Der Suchvergleich
  beruht weiter auf dem Stand vom 11.12.
- **Nachtrag (17.12.2026):** Titel der nach Themen gegliederten Herrschaften berichtigt (rund 10 000 Artikel mit anderem
  Titel, `ea_print/titel.py`). Weil der Titel Teil des eingebetteten Textes ist, sind diese Artikel neu eingebettet, wieder auf
  der CPU von asteraix und mit qwen3-embedding-4b über tei; Ablage wie am 16.12.
- Vorprüfung (nur semantisch, ohne qwen-4b und Lexik, je Abschied zusammengefasst), Vollständig@5 über alle 62
  Fragen: e5-small 0,19, embeddinggemma 0,37, Qwen3-0.6B 0,25. Italienische Fragen treffen bei allen kaum (≤ 0,08).
  Werte bei Fragen mit mehr als fünf Erwartungen können 1 nicht erreichen; die eigentliche Messung ist Schritt 3.

### 3. Vergleich messen (Mac)
- `python -m ea_print.suchvergleich`: für jede Frage die Ranglisten in den Modi lexikalisch, semantisch (je Kandidat
  und qwen-4b als Referenz, Frage über GPUStack eingebettet), kombiniert (RRF, k = 60).
- Kennzahlen wie in Basel: Vollständig@3 und @5, je Art; dazu Rang jedes erwarteten Abschieds.
- Entscheid: Modell (Qualität gegen Ladegrösse) und ob «Kombiniert» Standard wird.
- **Fertig, wenn:** die Tabelle im Plan steht und das Modell gewählt ist.
- **Gemessen (11.12.2026):** `python -m ea_print.suchvergleich` → `out/suche/vergleich.json` (je Frage und Modus
  Vollständig@3/@5, Ränge der Erwartungen, die ersten 10 Abschiede). BM25 über `superindex.norm`-Wörter mit kleiner
  Stoppliste de/fr/it; qwen4b = die GPUStack-Vektoren aus #1 (ohne Aktenstücke), Fragen auf asteraix mit
  Qwen3-Embedding-4B eingebettet. Vollständig@5:

  | Modus | alle | gezielt | umschrieben | erklärend | mehrere | fr | it |
  |---|---|---|---|---|---|---|---|
  | lexikalisch | 0.26 | 0.54 | 0.08 | 0.31 | 0.28 | 0.17 | 0.00 |
  | e5-small | 0.19 | 0.46 | 0.04 | 0.11 | 0.25 | 0.17 | 0.00 |
  | kombiniert e5-small | 0.32 | 0.66 | 0.10 | 0.43 | 0.30 | 0.17 | 0.03 |
  | embeddinggemma | 0.37 | 0.58 | 0.26 | 0.57 | 0.17 | 0.38 | 0.08 |
  | kombiniert embeddinggemma | 0.37 | 0.62 | 0.16 | 0.49 | 0.38 | 0.33 | 0.06 |
  | Qwen3-0.6B | 0.25 | 0.52 | 0.10 | 0.30 | 0.23 | 0.17 | 0.03 |
  | kombiniert Qwen3-0.6B | 0.29 | 0.58 | 0.10 | 0.35 | 0.30 | 0.22 | 0.06 |
  | qwen-4b (Referenz) | 0.44 | 0.74 | 0.33 | 0.42 | 0.42 | 0.47 | 0.06 |
  | kombiniert qwen-4b | 0.41 | 0.66 | 0.20 | 0.47 | 0.47 | 0.49 | 0.06 |

  (Spalten de nach Art: je 12–18 Fragen; fr, it: je 6. Kleine Zahlen, Unterschiede unter 0,05 sind Rauschen.)
- **Befunde:**
  - embeddinggemma ist das klar beste kleine Modell und kommt nahe an qwen-4b; e5-small (Basels Wahl) liegt allein
    unter der lexikalischen Suche.
  - Kombinieren hilft bei gezielten Fragen und bei «mehrere», schadet bei umschriebenen: Dort holt BM25 Treffer zu
    den heutigen Wörtern nach oben, die nicht passen. Insgesamt gleich (0,37).
  - Italienische Fragen scheitern in allen Modi, auch mit qwen-4b: Die Modelle ziehen italienischsprachige Beilagen
    (Verträge mit Mailand und den Bünden) statt der deutschen Regesten. Ein Hinweis auf der Seite («deutsch fragen
    findet mehr») ist billiger als ein grösseres Modell. Französisch geht mit embeddinggemma ordentlich (0,33–0,38).
  - Verkleinern (embeddinggemma, Matryoshka): int8 kostet nichts; 256 statt 768 Dimensionen kostet rund 0,04
    (kombiniert 0,34 statt 0,37), 128 rund 0,05. Vektoren für 96 045 Einheiten: 74 MB (768), 25 MB (256), 12 MB (128).
- **Entschieden (11.12.2026, Tobias):** embeddinggemma-300m, kombiniert als Standard, 256 Dimensionen int8 (25 MB,
  nach Band geteilt). Fragen im Browser mit «task: search result | query: », Dokumente wurden mit
  «title: none | text: » eingebettet.

### 4. Index für den Browser
- **Vektoren:** binär statt JSON. Int8 je Dimension mit einem Skalierungsfaktor je Zeile; 96 000 × 384 = 37 MB, bei
  256 Dimensionen 25 MB. In Teilen zu 4–8 MB (je Band) laden, im Browser zwischenspeichern (Cache API).
- **Lexikalisch:** invertierter Index wie `site_search` (Wort → Einheiten mit Häufigkeit, nach den ersten zwei
  Buchstaben verteilt), Länge je Einheit für BM25. Nur die Teile der Suchwörter werden geladen.
- **Anzeige:** Bezeichnung und die ersten 300 Zeichen je Einheit in Teilen je Band; der volle Text steht auf der
  Stückseite (Link mit Anker `#p-…`).
- Grösse prüfen: Die veröffentlichte Website hat heute rund 0,6 GB, GitHub Pages erlaubt 1 GB.
- **Fertig, wenn:** `site_fulltext.py` die Dateien unter `s/volltext/` schreibt und der Bau unter 100 MB dazugibt.
- **Erledigt (11.12.2026):** `ea_print/site_fulltext.py`, aufgerufen von `site.build` nach der Registersuche; Format
  im Kopf der Datei. 96 045 Einheiten in 22 Bänden, zusammen 73,4 MB:
  - Vektoren 25 MB (`vec-<Band>.bin`: float32 Skala je Zeile, dann 256 × int8);
  - Lexik 22 MB auf der Platte (`ix/<xy>.bin` + `.json`, 816 Teile; 15 MB Postings als varint-Abstand + Häufigkeit).
    Wörter mit df > 20 % stehen mit der Stoppliste in `meta.json` und werden übergangen;
  - Ausschnitte (240 Zeichen) und Abschiedsbezeichnungen mit Link in `txt-<Band>.json`; `units.bin` mit Länge und Jahr.
  - Aktenstück-Treffer springen zum neuen Anker `#akt` der Stückseite, Punkte zu `#p-…`, Artikel zu `#art-…`.
- `site_fulltext.Reader` liest nur diese Dateien, wie es die Seite tun wird (Vorlage für `app.js`), und ergibt dieselben
  Werte wie Schritt 3: lexikalisch 0,256, semantisch 0,324, kombiniert 0,337 (Vollständig@5).
- Noch nicht veröffentlicht: kommt mit der Seite in Schritt 5. Filter Stand fehlt im Index (nur Band und Jahr).
  **Nachtrag 15.12.2026:** Filter Stand ergänzt (`volltext/staende.bin`, uint32 je Einheit, 384 KB; `?stand=Bern`).
  Bedeutung: Der Stand war laut Gesandtenliste vertreten, nicht: Er kommt im Text vor. XIII Orte und neun Zugewandte;
  Ob-/Nidwalden als Unterwalden, «St. Gallen» ohne Zusatz als Stadt. Herrschaftsartikel erben die Stände der
  Abschiede, in denen sie verhandelt wurden. Abdeckung 57 % der Einheiten (54 275 von 96 045), je Band 0 % (Bd. 1)
  bis 91 % (Bd. 5/1 I); die Seite nennt den Anteil, sobald der Filter gesetzt ist. Dabei behoben: «Mehr davon»
  verlor beim Ändern eines Filters den Ausgangspunkt.

### 5. Seite `s/volltext.html`
- Eingabe, Suchmodus (kombiniert als Standard; entschieden 11.12.2026). Das Modell lädt beim Öffnen der Seite
  parallel, mit Fortschrittsanzeige; bis es da ist, zeigt die Seite die lexikalischen Treffer und ergänzt dann.
  Filter Zeitraum, Band, Stand.
- Je Treffer: Abschied (Ort, Datum, Band), Punkt, Ausschnitt, «Mehr davon» (Teil A).
- Transformers.js mit fester Version von jsDelivr, das Modell von Hugging Face; ohne Netz bleibt lexikalisch.
- **Fertig, wenn:** die Seite in Chromium und Firefox, auch schmal, sucht und die Ergebnisse von Schritt 3 wiedergibt.
- **Erledigt (11.12.2026):** `s/volltext.html` (Navigation «Freie Suche»), Skript `site_assets/volltext.js` (ES-Modul,
  Transformers.js 4.3.2 von jsDelivr), Rechnung wie `site_fulltext.Reader`. Modi kombiniert (Standard), nach
  Bedeutung, wörtlich; Filter Band und Jahre; 20 Abschiede je Seite mit bester Stelle, Art (Punkt, Aktenstück,
  Artikel, Abschied), Zahl weiterer Stellen und markierten Suchwörtern; Zustand in der URL.
  - Modell: `onnx-community/embeddinggemma-300m-ONNX`, q4 in der Fassung `model_no_gather` (195 MB). Das gewöhnliche
    `model_q4` braucht `GatherBlockQuantized`, das onnxruntime-web (wasm) nicht hat. Ladefortschritt wird angezeigt;
    bis das Modell da ist, gelten die wörtlichen Treffer, danach wird die Suche wiederholt. `?dtype=q8` stellt um.
  - Geprüft: Die Fragevektoren im Browser stimmen mit onnxruntime in Python überein (Kosinus 0,9998). q4 gegen
    die bf16-Vektoren aus Schritt 2: Kosinus 0,97 im Mittel, Vollständig@5 kombiniert 0,334 statt 0,337, nach
    Bedeutung 0,309 statt 0,324. Die ersten fünf Abschiede der Seite gleichen denen von `Reader` bei 6 von 8
    Stichfragen, bei den zwei anderen tauschen nur fast gleich gute Treffer die Plätze.
  - Schmal (375 px) geprüft; das Formular bricht um. Die Seite ist 435 px breit wegen des Markennamens im Kopf,
    wie alle Seiten der Website. Firefox nicht geprüft (hier nur Chromium).
  - Abfragen bei geladenem Modell: eine Einbettung im Browser (wasm), dann 96 045 × 256 Multiplikationen; die Dauer
    war wegen hoher Last des Rechners nicht messbar.

### 6. «Mehr davon» auf den qwen-Vektoren (Teil A)
- Punkte, Artikel und Abschiede ohne Punkte: PCA 2 560 → 256 (`embed.reduce`), int8. Vorher messen, wie viele der 10
  nächsten Nachbarn (volle Vektoren) erhalten bleiben; Ziel ≥ 90 %, sonst 384 Dimensionen.
- Auf Stückseiten und in der Trefferliste: «Ähnliche Punkte», mit Filtern. Ergänzt die vorberechneten Verwandten aus
  #1 Schritt 3, die ohne Filter bleiben.
- **Fertig, wenn:** die Nachbarn im Browser mit denen auf dem Server übereinstimmen (Stichprobe von 100).
- **Erledigt (12.12.2026):**
  - Messung (2 000 zufällige Einheiten, die zehn nächsten Nachbarn mit den vollen 2 560 Dimensionen als Massstab):
    Die PCA mit Zentrierung kommt nicht über 0,68 (512 Dim.), weil die qwen-Vektoren eine grosse gemeinsame Richtung
    haben (Norm des Mittels 0,73): Schon Zentrieren allein, ohne Kürzen, lässt nur 0,70 übrig. Ohne Zentrierung
    (`embed.reduce(..., center=False)`, Projektion auf die ersten Eigenvektoren von XᵀX): 256 Dim. 0,81, 384 Dim.
    0,88, 512 Dim. 0,92; int8 kostet nichts. Für die fünf angezeigten Nachbarn bei 384 Dim.: 99 % liegen unter den
    wahren zehn nächsten, 85 % unter den wahren fünf.
  - Gewählt 384 Dim. int8 (die im Plan genannte Rückfallgrösse; das 90-%-Ziel für die zehn nächsten verfehlt sie
    knapp, für die angezeigten fünf genügt sie). `s/volltext/qw-<Band>.bin`, 36 MB, in derselben Reihenfolge wie
    die Einheiten der freien Suche; Aktenstücke haben keinen qwen-Vektor. Der Index wächst auf 111 MB, die Website
    auf rund 0,8 GB.
  - Seite: `volltext.html?wie=<Einheit>` zeigt die Stelle und die nächsten Abschiede und Artikel (ohne Stellen
    desselben Abschieds), mit den Filtern Band und Jahr; die qwen-Vektoren laden erst dann. «Mehr davon» steht an
    jedem Treffer der freien Suche, an jedem Punkt und Herrschaftsartikel der Stückseiten und bei Abschieden ohne
    Punkte unter dem Text (91 632 Links).
  - Geprüft: Bei 100 zufälligen Einheiten geben Browser und `site_fulltext.Reader.near` 98-mal dieselben fünf
    Abschiede in derselben Reihenfolge, in den zwei anderen tauschen fast gleich nahe die Plätze (99,8 % gleiche
    Abschiede). Eine Abfrage braucht im Browser rund 0,17 s.

### 7. Vergleichsseite `s/suchvergleich.html`
- Wie das Vorbild: gespeicherter Bericht als JSON, ohne Modell. Zusammenfassung je Art und Modus, Tabelle der Fragen
  mit den Rängen der erwarteten Abschiede, für eine gewählte Frage die drei Trefferlisten nebeneinander.
- Aussagen oben nur aus den Zahlen; ein Test prüft sie gegen den Bericht (wie `test_comparison_report.py`).
- **Fertig, wenn:** die Seite veröffentlicht und von der Suche und der Einleitung verlinkt ist.
- **Erledigt (12.12.2026):**
  - `ea_print/site_suchvergleich.py` liest `out/suche/vergleich.json` und schreibt `s/suchvergleich.html` und
    `s/suchvergleich.json` (216 KB); `site_assets/suchvergleich.js` zeigt die Fragen mit den Rängen je Modell und
    für eine gewählte Frage die ersten fünf Treffer von wörtlich, nach Bedeutung und kombiniert nebeneinander.
  - Der Vergleich führt zusätzlich den Modus «seite»: genau das, was die freie Suche rechnet (embeddinggemma auf
    256 Dim. gekürzt, int8 je Zeile, Fragen aus dem q4-ONNX-Modell des Browsers). Vollständig@5 kombiniert 0,33,
    nach Bedeutung 0,31 (volle gemma-Vektoren: 0,37 / 0,37).
  - Die Aussagen oben bildet `statements()` nur aus den Zahlen; `tests/test_suchvergleich_page.py` rechnet die
    Zusammenfassung aus den Werten je Frage nach und prüft jede Aussage dagegen.
  - Verlinkt aus der Einleitung der freien Suche; die Seite hat «Freie Suche › Suchvergleich» als Pfad.
  - Nachtrag (15.12.2026): Herrschaftsartikel tragen hier und in der freien Suche Herrschaft, Thema und Nummer
    («Abtei und Thal Engelberg · Thalvögte der III Schirmorte, Art. 228») und das Jahr des Artikels statt des
    Anfangsjahrs des Abschnitts (`site_fulltext.art_label`, `art_meta`); undatierte Artikel bleiben ohne Jahr.

## Reihenfolge

1 → 2 → 3 → (4, 6) → 5 → 7. Schritt 6 hängt nur an `punkt.npy` und kann vorgezogen werden.
Tobias wird gebraucht für den Fragenkatalog (Schritt 1) und den Modellentscheid (Schritt 3).

## Entscheide (11.12.2026)

- Aktenstücke (Wortlaut) kommen in den Index, also in Schritt 2 die rund 4 200 Abschnitte mit einbetten.
- Kein lexikalischer Standard: Das Modell lädt von Anfang an parallel, die Suche ist kombiniert.
- Der Katalog enthält französische und italienische Fragen (je 6).

## Risiken

- **Modellgrösse auf dem Telefon:** 120–300 MB, die beim Öffnen laden. Das spricht für das kleinste Modell, das im
  Vergleich genügt; einmal geladen bleibt es im Browser-Cache.
- **Frühneuhochdeutsch:** Kleine Modelle kennen die Schreibweisen schlecht. Der Vergleich misst es; die Regesten der
  Bearbeiter tragen den grössten Teil.
- **Gleichförmige Geschäfte** (Rechnungen, Zölle) füllen die Trefferliste. Je Abschied nur die beste Stelle, wie in Basel.
- **Externe Dienste:** jsDelivr und Hugging Face müssen erreichbar sein; das Modell kann auch neben die Website gelegt
  werden (Grösse beachten).
