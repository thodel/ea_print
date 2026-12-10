# Plan: Dokumentenvergleich auf Ebene der Verhandlungspunkte (Issue #1)

Stand 4.12.2026. Online sind «Verwandte Abschiede» (`piecelinks.py`) und die Ketten (`chains.py`), beide für ganze Abschiede
und Herrschaftsartikel.

## Ziel

Verglichen wird der einzelne Verhandlungspunkt (a, b, c …). 8 050 Stücke haben mehrere Punkte. Ihre Einbettung mischt heute alle
Gegenstände eines Tages und bricht nach 4 000 Zeichen ab. Am Ende führt jeder Punkt zu denselben Geschäften an anderen Tagen,
und die Ketten bestehen aus Punkten statt aus ganzen Abschieden.

## Ausgangslage (gemessen in `out/split`)

| | Anzahl |
|---|---|
| Punkte insgesamt | 74 159 (nach Schritt 0) |
| davon mit eigenem Text (≥ 40 Zeichen, ohne reine Verweise) | 61 793 |
| davon länger als 4 000 Zeichen (alle Punkte) | 2 439 |
| Punkte ohne Text (Buchstaben in Sammelverweisen) | 5 928 |
| Herrschaftsartikel (21 520), grösstenteils schon eingebettet | 0 neu |
| Wortlaut: Aktenstücke | 6,25 Mio. Zeichen, rund 4 200 Abschnitte zu 1 500 Zeichen |

Die Punkte sind noch nicht sauber getrennt: 8 663 tragen eine Zahl als Zeichen. Davon beginnen 1 086 mit einem Monatsnamen, sind
also am Zeilenanfang zerschnittene Daten («vom | 1. August 1291»). Betroffen sind vor allem Bd. 1, 2 und 4/1a–e.

## Schritte

### 0. Grundlage bereinigen (Mac, ohne GPU)

**Erledigt 10.12.2026.** Eine Zahl vor einem Monatsnamen eröffnet keinen Punkt mehr (`segment.DATE_AFTER`): 754 zerschnittene
Daten wieder im Text, 74 159 Punkte (vorher 74 913), keiner beginnt mehr mit einem Monatsnamen. Jeder Punkt hat eine Kennung
(`pid`: `p-c`, `p-0` vor dem ersten Zeichen, `p-c.2` bei doppeltem Zeichen; keine doppelten), die Stückseite setzt sie als Anker
(`…/0345.html#p-c`). 50 Stichproben geprüft: Trennung richtig; ein Altfall mit gestörter Buchstabenfolge (Bd. 3/1 Nr. 455, s/q).

- Fehlende Stücke (#6): erledigt am 4.12.2026.
- `segment.py`: Eine Zahl vor einem Monatsnamen eröffnet keinen Punkt.
- Feste Kennung je Punkt, `EA_4_1b-0345#p-c`; kommt ein Zeichen im Stück doppelt vor, mit Zähler (`#p-c.2`). Die Stückseite
  bekommt diese Anker.
- **Fertig, wenn:** keine Punkte mehr mit Monatsnamen beginnen, die Kennungen eindeutig sind und 50 zufällige Punkte aus
  verschiedenen Bänden richtig getrennt sind.

### 1. Einbettung der Punkte (GPUStack, qwen3-embedding-4b)
- Neues Set `punkt` in `embed.py`: Kopf (Art der Versammlung, Ort, Jahr) und Text des Punkts. Lange Punkte in Abschnitten,
  gemittelt. Reine Verweise und Punkte unter 40 Zeichen fallen weg.
- Stücke mit nur einem Punkt und die Herrschaftsartikel behalten ihren Vektor aus `referat`. Beide Sets brauchen deshalb dieselbe
  Instruktion.
- **Probelauf mit 500 Punkten (erledigt 10.12.2026):** 500 Punkte aus 60 Abschieden, 612 Texte je Variante, je 7 s.
  - Mit Kopf stammen 56 % der fünf nächsten Nachbarn aus demselben Abschied, ohne Kopf 19 % (zufällig 3 %). Die
    Wortüberschneidung mit den Nachbarn bleibt gleich (0,043 gegenüber 0,019 bei Zufallspaaren). Der Kopf bündelt also
    nach Tag, ohne den Gegenstand besser zu treffen. **Entscheid: ohne Kopf** (`point_units(head=False)` ist Standard).
  - Stichproben über Abschiede hinweg passen sachlich (Neuenburg/Longueville, päpstlicher Dienst, Durchpass).
    Redaktionelle Punkte wie «siehe Note» tauchen als Nachbarn vieler Punkte auf; sie sollten vor dem Lauf wegfallen.
  - Laufzeit für alle 69 004 Texte: etwa 15 Minuten GPU-Zeit. Der Probelauf lief mit Zustimmung trotz laufendem
    Telefonbuch-Auftrag; der volle Lauf wartet weiterhin auf `priority_busy()`.
- **Vorrang:** SSRQ, Telefonbücher und Vernetzte Schweiz gehen vor. Heute macht `embed.py` nur 5 s Pause je Anfrage. Für diesen
  grösseren Lauf hält es an, solange `priority_busy()` zutrifft. Der Cache macht den Lauf jederzeit fortsetzbar.
- **Fertig, wenn:** `out/embed/punkt.npy` vollständig ist (rund 320 MB, nicht im Repo).
- **Erledigt 10.12.2026:** 57 730 Punkte, 68 642 Texte, 774 s auf GPUStack (mit Zustimmung trotz laufendem Telefonbuch-Auftrag).
  `out/embed/punkt.npy` (296 MB) und `punkt.json` (id, piece, year); keine leeren Zeilen. Aufruf:
  `python -m ea_print.embed punkt` (auf tei, mit `scripts/env_tei.sh`).
  - Punkte enden bei «siehe Note.» bzw. «S. Note»; was folgt, ist die Anmerkung der Herausgeber (`NOTE_REF`).
  - Über alle Punkte stammen 3 % der fünf nächsten Nachbarn aus demselben Abschied.
  - Rest aus Schritt 0: etwa 24 Punkte über 1000 Zeichen enthalten mehrere zusammengewachsene Punkte.

### 2. Messen, bevor Gewichte gesetzt werden
- **Automatisch:** Die ausdrücklichen Verweise auf einzelne Herrschaftsartikel dienen als bekannte Paare. Das Signal `verweis` ist
  dabei ausgeschaltet. Gemessen wird, wie oft das Ziel unter den ersten 10 steht, für jedes Signal allein und zusammen.
- **Von Hand:** 120 Paare, geschichtet nach Score, Zeitabstand und Band, ohne Anzeige des Scores: «gleiches Geschäft»,
  «verwandtes Thema», «nichts». Bewertung durch Tobias auf einer einfachen Seite, etwa 1–2 Stunden. 80 Paare legen die Gewichte
  fest, 40 prüfen sie.
- **Fertig, wenn:** Gewichte und Schwellen in `config/piecelinks.toml` aus den Paaren kommen und die Trefferquote der 40
  Prüfpaare im Plan steht.
- **Automatisch, gemessen 10.12.2026** (`python -m ea_print.linkeval`, 3000 Artikel, `out/linkeval/auto.json`):
  - Ein Herrschaftsartikel ist genau der Punkt, der aus seinem Abschied herausgenommen wurde. Der Rest des Abschieds handelt
    meist von anderem. Der eigene Abschied steht deshalb selten unter den ersten 10: Referat 0,5 %, Standardgewichte 0,7 %,
    bester Punkt 2,9 % (4 % bei Abschieden mit Punkten). Die Punkte treffen sechsmal öfter, als Massstab taugt der Test nicht.
  - Zeit, Ort und Gesandte sind für diese Paare trivial (derselbe Tag); Artikel haben kein eigenes Register und keine
    Gesandten. Diese Gewichte müssen aus den Paaren von Hand kommen.
  - Stil der Bearbeiter: Von den 10 nächsten Nachbarn stammen beim Referat 58 % aus demselben Band, bei den Punkten 36 %.
- **Von Hand, vorbereitet 10.12.2026** (`python -m ea_print.linkeval pairs`): 120 Paare aus Punkten, Artikeln und Abschieden
  ohne Punkte. Schichten: Einbettung Rang 1–3 (40), 4–15 (30), 16–40 (25), Registerpartner ausserhalb der ersten 40 (25).
  68 Paare über Bände hinweg, 70 mit mehr als 10 Jahren Abstand. Bewertungsseite auf claude.ai (privat, Bewertungen in ihrer
  Datenbank). Danach `ratings.json` ablegen und `python -m ea_print.linkeval fit`: nicht-negative logistische Anpassung auf
  80 Paaren, Schwelle nach F1, Prüfung auf 40.

### 3. Verknüpfung der Punkte
- `piecelinks.py` für Punkte und Artikel, zusammen rund 83 000 Einheiten, mit den bisherigen Signalen.
  Register: nur Einträge, deren Seitenverweis auf eine Seite des Punkts führt. Gesandte, Zeit und Ort kommen vom Stück.
- Andere Punkte desselben Abschieds zählen nicht als Verwandte.
- Der Wert zweier Abschiede ergibt sich neu aus ihren besten Punktpaaren.

### 4. Website
- Stückseite: je Punkt «ähnliche Punkte» (bis 5, aufklappbar, mit Begründung). «Verwandte Abschiede» nennt, welche Punkte
  zusammengehören («c ↔ f»).
- Daten je Band als JSON, erst beim Aufklappen geladen: Die Website hat rund 0,7 GB, GitHub Pages erlaubt 1 GB.

### 5. Ketten neu aus Punkten
- `chains.py` auf den Punktgraphen. Ein Abschied kann dann in mehreren Ketten stehen.
- Kennungen, die einen Neubau überstehen: seit 7.12.2026 aus dem zentralen Stück (`k-…`), bei Ketten aus Punkten aus dem zentralen Punkt.
- **Prüfen:** Landfriede 1529/1531, eine ennetbirgische Zollsache, eine Amtsrechnungsreihe, dazu 30 zufällige Ketten: Anteil der
  Glieder, die nicht hineingehören.

### 6. Wortlaut
- Set `wortlaut`: Aktenstücke und längere „…“-Zitate in Abschnitten von etwa 1 500 Zeichen, als eigenes Signal. Zeigt
  übernommene Formeln, Mandate und Verträge. Kleiner GPU-Lauf.

### 7. SSRQ und Missiven
- **SSRQ:** Die Zitate aus den Druckbänden sind schon verlinkt (1 876 Zeilen in `out/verweise/ssrq.jsonl`). Neu ist die
  inhaltliche Nähe über die vorhandenen SSRQ-Einbettungen. Bekannte Zitate dienen als Prüfung. Vorher klären, ob Modell und
  Instruktion übereinstimmen.
- **Missiven:** Briefe über Datum, Ort und Gegenstand an Punkte anbinden. Bekommt ein eigenes Issue, wenn Schritt 5 steht.

## Reihenfolge und Abhängigkeiten

0 → 1 → 2 → 3 → 4 → 5. Schritt 6 kann nach 3 jederzeit folgen, Schritt 7 nach 5. GPU brauchen nur 1 und 6, Geld keiner.
Tobias wird gebraucht für die Freigabe des Laufs in Schritt 1 und die Bewertung in Schritt 2.

## Risiken

- **Gleichförmige Geschäfte** (Amtsrechnungen, Zölle) liegen sehr nahe beieinander. Dafür gilt die Skalierung je Einheit, und
  die Prüfpaare enthalten solche Fälle.
- **Stil der Bearbeiter** (Segesser, Strickler …) kann stärker wirken als der Inhalt. In Schritt 2 den Anteil der Nachbarn aus
  demselben Band mitmessen.
- **Kurze Punkte** («Wird in den Abschied genommen») haben keinen eigenen Inhalt. Sie bekommen keine Vorschläge.
