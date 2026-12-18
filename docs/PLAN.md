# ea_print — Plan

Neulesung der *Amtlichen Sammlung der ältern Eidgenössischen Abschiede* (EA, 1839/1856–1886) mit qwen3.8-27b
auf GPUStack, TEI je Band, Trennung von **Stückbeschreibung/Metadaten** und **Text**, Super-Register über alle
Bände, Verknüpfung mit SSRQ, HLS, Königsfelden und Wikidata. Parallelprojekt zu ssrq_print, Website unter
https://thodel.github.io/ea_print_pages/.

Stand 26.11.2026: P0 erledigt, P2 Pilot abgeschlossen; Vollauf mit gemini-3.8-flash auf Wunsch von Tobias vorgezogen und am 26.11.2026 gestartet (launchd, Kosten ab November akzeptiert).

---

## 1. Material (`/Users/TH_1/Documents/EA`, 7,3 GB, 23 PDFs, 25 916 Seiten)

Alle PDFs stammen aus der Visual Library der ULB Düsseldorf (2014), **durchgehend Fraktur**, ein Bild pro Seite
mit **nur 1000 px Breite**. Ein Textlayer ist vorhanden (alte OCR), aber unbrauchbar (`deHein`, `iren kinde»`, Zeichensalat
in den Gesandtenlisten) → Neulesung ist nötig.

| ID (Vorschlag) | Band | Zeitraum | Seiten | Datei |
|---|---|---|---:|---|
| EA_1 | 1 (2. Aufl. 1874) | 1245–1420 | 564 | `…1245 bis 1420.pdf` |
| EA_2 | 2 | 1421–1477 | 1 066 | `…1421 bis 1477.pdf` |
| EA_3_1 | 3/1 | 1478–1499 | 820 | `…1478 bis 1499.pdf` |
| EA_3_2 | 3/2 | 1500–1520 | 1 550 | `…1500 bis 1520.pdf` |
| EA_4_1a | 4/1a | 1521–1528 | 1 718 | `…1521 bis 1528.pdf` |
| EA_4_1b | 4/1b | 1529–1532 | 1 764 | `…1529 bis 1532.pdf` |
| EA_4_1c | 4/1c | 1533–1540 | 1 457 | `…1533 bis 1540.pdf` |
| EA_4_1d | 4/1d | 1541–1548 | 1 224 | `…1541 bis 1548.pdf` |
| EA_4_1e | 4/1e | 1549–1555 | 1 571 | `…1549 bis 1555.pdf` |
| EA_4_2_I | 4/2, Allg. Teil | 1556–1586 | 1 008 | `…1556 bis 1586.pdf` |
| EA_4_2_II | 4/2, Herrschafts-/Schirmortsang. + Register | 1556–1586 | 738 | `…1556 bis 1586-1.pdf` |
| EA_5_1_I | 5/1, Allg. Teil | 1587–1617 | 1 350 | `…1587 bis 1617.pdf` (**ohne Textlayer**) |
| EA_5_1_II | 5/1, Herrschaftsang. + Register | 1587–1617 | 806 | `…1587 bis 1617-1.pdf` |
| EA_5_2_I | 5/2, Allg. Teil (Nr. 1–1160) | 1618–1648 | 1 515 | `…1618 bis 1648.pdf` |
| EA_5_2_II | 5/2, Herrschafts-/Schirmortsang., Beilagen, Anhang, Register | 1618–1648 | 954 | `…1618 bis 1648-1.pdf` (seit 20.11. vorhanden, erst 30.11. erfasst) |
| EA_6_1_I | 6/1, Allg. Teil | 1649–1680 | 1 163 | `…1649 bis 1680.pdf` |
| EA_6_1_II | 6/1, Herrschaftsang. + Register | 1649–1680 | 814 | `…1649 bis 1680-1.pdf` |
| EA_6_2_I | 6/2, Allg. Teil | 1681–1712 | 1 743 | `…1681 bis 1712.pdf` |
| EA_6_2_II | 6/2, Herrschaftsang. + Register | 1681–1712 | 1 110 | `…1681 bis 1712-1.pdf` |
| EA_7_1 | 7/1 | 1712–1743 | 1 496 | `…1712 bis 1743.pdf` |
| EA_7_2 | 7/2 | 1744–1777 | 1 432 | `…1744 bis 1777.pdf` |
| EA_8 | 8 | 1778–1798 | 785 | `…1778 bis 1798.pdf` |
| EA_1_1839 | 1. Aufl. (Segesser 1839) | 1291–1420 | 195 | `[Abschiede (1291 - 1429)].pdf` |
| EA_1_REG | Register zu Bd. 1 (Sonderdruck?) | – | 27 | `Register zu Band 1.pdf` |

Nach Teilen (aus den Lesezeichen): Edition 21 690 · Beilagen/Anhang 2 452 · Register 1 261 · Titelei/Verzeichnisse 513.

**Lücken:** keine mehr. Bd. 5/2 Teil II liegt seit 30.11. vor und ist erfasst. EA_1_1839 und EA_1_REG doppeln Bd. 1:
gelesen und ins Register eingearbeitet (Konkordanz über das Datum), nicht als eigene Bände gegliedert; die Site
zählt sie als verarbeitet („ins Register eingearbeitet“, 2026-12-01).

**Was es leichter macht als bei der SSRQ:**
- Die **Lesezeichen** der PDFs enthalten Gliederung (Titelei / Abschiede / Beilagen / Anhang / Register / Berichtigungen),
  Nummernblöcke (`1 - 99`, `100 - 199` …) und die **gedruckte Seitenzahl je PDF-Seite** (`Seite 179`). Das ersetzt die
  Viewer-Daten (`data.js`) und die Seitenzuordnung über Kolumnentitel.
- Ab Bd. 4/2 steht ein gedrucktes **„Verzeichnis der Tagsatzungen und Conferenzen“** in der Titelei: das
  Stückverzeichnis jedes Bandes (Nr., Ort, Datum), Grundlage für die Stückanker.
- **Gemeinfrei** (Druck 1839–1886): Texte, Daten und Seitenbilder dürfen ohne Einschränkung publiziert werden
  (anders als bei der SSRQ). Vorschlag: Daten CC0, Code MIT.

**Was es schwerer macht:**
- **1000 px Fraktur**, Fussnoten in kleinem Grad. Die Telefonbuch-Läufe lesen deshalb mit `--upscale 2`. Zu prüfen:
  bietet die ULB Düsseldorf (digital.ub.uni-duesseldorf.de, IIIF/Download) höhere Auflösung? Der SSRQ-Siglenkonkordanz
  nennt bereits `…/ihd/content/structure/207967`.
- **Keine gedruckten Zeilennummern.** Register verweisen auf Seite (+ teils Nr./Art./Buchstabe), nicht auf Seite^Zeile.
  Der ganze `⟦n⟧`-Zeilenapparat von ssrq_print entfällt; die Verankerung geht über Seite + Stücknummer + Artikelbuchstaben.
- **Der Haupttext ist weitgehend Bearbeiterreferat** (Segesser, Kaiser, Strickler … paraphrasieren die Abschiede in
  Deutsch des 19. Jh.), dazwischen **Zitate im Wortlaut** („…“) und ganze Aktenstücke in den Beilagen. Die SSRQ-Regel
  „modernes Deutsch ⇒ Kommentar“ trägt hier nicht.

---

## 2. Datenmodell: was ein „Stück“ ist und wie getrennt wird

Analog zu ssrq_print (`edition` vs. `paratext`), aber mit EA-eigenen Feldern.

**Stück = ein Abschied** (eine Tagsatzung/Konferenz), in den Herrschaftsbänden **ein Artikel** zu einer Herrschaft
mit Rückverweis auf den Abschied.

| Teil | Inhalt | Block-Label (OCR) | Ausgabe |
|---|---|---|---|
| **Titel/Kopf** | Nr., Art der Versammlung („Jahrrechnungs-Tagsatzung“), Ort, Datum | `HEADING`, `PLACEDATE` | Metadaten |
| **Überlieferung** | Archive und Signaturen am Rand/Kopf (`Staatsarchiv Lucern: Absch. …`, `Kantonsarchiv Aargau: Gem. eidg. Absch. Bd. 13`) | `ARCHIVE` | Metadaten (`msIdentifier`) |
| **Gesandte** | je Ort die Boten mit Amt („Hans Heinrich Holzhalb, Bürgermeister“) | `ENVOYS` | Metadaten + Personenliste (prosopographisch wertvoll) |
| **Verhandlungen** | Traktanden a, b, c … bzw. Art. 1, 2 … (Bearbeiterreferat) | `ITEM` | Text, Typ *Referat* |
| **Wortlaut** | Zitate und eingerückte Aktenstücke in Quellensprache | `QUOTE`, `SOURCE` | Text, Typ *Quelle* |
| **Apparat** | Fussnoten, „Zudienliche Acten“, „Vergl. …“, Herausgeberbemerkungen | `NOTES`, `COMMENTARY` | Paratext |
| **Kolumnentitel** | Monat/Jahr, Seitenzahl | `HEADER` | `<pb n>` |
| **Register, Verzeichnisse** | | `INDEX`, `TOC` | Register-Pipeline |

Die Trennung „Bearbeiterreferat vs. Quellenwortlaut“ ist **die eigentliche EA-Aufgabe** und wird als eigener
Schritt gebaut (OCR-Label + Anführungszeichen + Sprachmerkmale frühneuhochdeutsch, Nachprüfung mit gpt-oss nur
für unklare Blöcke, wie das `segment`-Repair bei der SSRQ).

Ausgabe je Stück (`out/split/<vol>.jsonl`): `id` (`EA-4_1b-123`), `nr`, `type` (Tagsatzung, Conferenz,
Jahrrechnung, Badener Tagsatzung …), `place`, `date_text`, `date_iso` (alter/neuer Stil vermerkt, nicht
umrechnen), `archives[]`, `envoys[{ort, name, amt}]`, `items[{sig: "a", kind: referat|quelle, text}]`,
`notes[]`, `page_from/to`, `pdf_pages`, `refs[]` (Verweise auf andere Abschiede/Bände).

---

## 3. Pipeline (Wiederverwendung ssrq_print)

Code-Repo **thodel/ea_print** (öffentlich seit 4.12.2026), als Fork von ssrq_print (gleiche Module, gleiche Läufe auf tei).
Das spätere Herauslösen eines gemeinsamen Kerns (ocr, tei, llm_slots, superindex, link, places, site) bleibt
offen; erst einmal ist der Fork schneller.

| # | Stufe | Modul (Herkunft) | Änderung für EA |
|---|---|---|---|
| 0 | Inventar | `inventory` | Band-IDs wie oben, Teile + Druckseiten **aus den Lesezeichen** |
| 1 | Seiten-OCR | `ocr` | Prompt EA-v1: Fraktur, EA-Labels (§2), keine Zeilennummern, ſ → s, Hochskalierung |
| 2 | TEI je Band | `tei` | `<pb n>` aus Lesezeichen statt Kolumnentitel |
| 3 | Struktur/Stücke | `structure` | Anker: „Verzeichnis der Tagsatzungen“ + Nummernblöcke der Lesezeichen + nummerierte HEADINGs |
| 4 | Trennung | `segment` | Metadaten-Extraktion (Kopf, Archive, Gesandte) + Referat/Wortlaut/Apparat; gpt-oss nur für unklare Blöcke |
| 5 | Register | `indices`, `superindex` | EA-Register: Seite (+ Nr./Buchstabe) statt Seite^Zeile; Personen/Orte/Sachen gemischt → typisieren |
| 6 | Verknüpfung | `link`, `places`, `persons` | SSRQ-, KF-, HLS-, HBLS-, wd-pre1500-MCP; Wikidata-Gazetteer von ssrq_print wiederverwenden |
| 7 | Verweise | `refs` | intern („A. 123“, „Bd. IV 1b S. 224“); **SSRQ → EA**: `ref_konkordanz.tsv` kennt schon ~400 Zitate („Eidg. Absch. IV Abt. 1 c 224 Nr 116 t“, „EA I 153 Nr 341“) |
| 8 | Site | `site` | ea_print_pages: Bände, Stückverzeichnis, Super-Register, Suche, Karte, **Gesandten-Ansicht** (wer sass wann für welchen Ort) |
| 9 | MCP | `export_mcp` | Ausgabe für einen EA-MCP / den swiss-history-bot (später) |

Neu gegenüber SSRQ, mit eigenem Mehrwert:
- **Gesandtenregister:** ~25 000 Tagsatzungsbeteiligungen 1245–1798 mit Ort und Amt → Ämterlisten, Karrieren,
  Verknüpfung mit HLS-Personen und SSRQ-Personen (`get_persons_by_year`).
- **Rückverlinkung von der SSRQ-Seite:** jeder „EA …“-Verweis in ssrq_print_pages zeigt auf das Stück in ea_print_pages.

---

## 4. GPU-Teilung: SSRQ, Telefonbücher und Vernetzte Schweiz haben Vorrang

Stand 20.11.2026 auf GPUStack (qwen3.8-27b): SSRQ-OCR ist fertig (81 839 Seiten ok, 0 pending), es läuft der
Downstream (gpt-oss, über `llm_slots` begrenzt). Aktiv auf qwen3.8: Adressbuch Zürich (`run_qwen.py --workers 4`),
`zh_weekly.py` stündlich, e-periodica-OCR (`supervise_ocr.sh` alle 20 min). GPUStack hat keine Prioritäten, also
muss **der EA-Lauf selbst nachgeben**:

- **Vorrang-Erkennung** vor jedem Seitenpaket: `pgrep` auf tei nach `ssrq_print.ocr run`, `run_qwen.py`,
  `zh_weekly.py`, Telefonbuch-/`neulesung`-Läufen und ssrq_print-Downstream mit LLM (Liste in `config/priority.tsv`).
- **Arbeiter-Zahl:** Vorrang aktiv → 1 Arbeiter; tags ohne Vorrang → 3; nachts 23–7 Uhr ohne Vorrang → 6.
  Wird `N` beim Warten neu gelesen, wie in `llm_slots`.
- **Latenz-Bremse:** steigt der eigene Median über 1,5× des gemessenen Basiswerts oder kommen 5xx, wird halbiert.
- **gpt-oss-Schritte** (Trennung, Register) teilen sich die Slots mit ssrq_print (`data/llm_slots` gemeinsam
  nutzen, nicht eine zweite Grenze daneben).

Grobe Dauer (im Pilot messen): 25 900 Seiten × ~30–40 s (Fraktur, dichte Seiten, Hochskalierung) bei
durchschnittlich 3–4 Arbeitern ≈ **60–90 h reine Laufzeit**, mit Nachgeben realistisch **5–8 Tage**.

### Alternative: Gemini 3.5 Flash (Kostenschätzung 20.11.2026)

Grundlage: SSRQ-Seiten mit > 2 500 Zeichen brauchten bei qwen3.8 im Mittel 1 239 Ausgabetokens für 3 186 Zeichen
(54 654 Seiten). Eine EA-Seite hat ~3 500 Zeichen (alte OCR, Stichprobe 311 Seiten) → **~1 350 Ausgabetokens**.
Eingabe je Seite: Bild in hoher Auflösung ~1 120 Tokens (Gemini 3, `media_resolution` high) + Prompt ~800 → **~1 900**.
Preise laut Drittquellen (nicht Googles eigene Preisseite, vor einem Entscheid dort prüfen): 1,50 $ Eingabe / 9,00 $
Ausgabe je Mio. Tokens (Denk-Tokens zählen als Ausgabe), Batch-API etwa die Hälfte.

| 25 900 Seiten | Eingabe | Ausgabe | zusammen | + 10 % Wiederholungen/Pilot |
|---|---:|---:|---:|---:|
| Standard, Denken minimal | 49 M Tok. → 74 $ | 35 M → 315 $ | **~390 $** | ~430 $ |
| Standard, +500 Denk-Tokens/Seite | 74 $ | 48 M → 432 $ | **~505 $** | ~560 $ |
| Batch-API (−50 %) | | | **~195–255 $** | ~215–280 $ |

Dafür: keine Last auf GPUStack (kein Konflikt mit SSRQ/Telefonbüchern/Vernetzte Schweiz), Batch in 1–2 Tagen statt
5–8. Dagegen: Kosten, externer Dienst, Lesequalität auf 1000-px-Fraktur unbekannt → im Lesetest P1 als weitere
Variante auf denselben 30 Seiten (< 1 $). Die Folgeschritte (Trennung, Register) bleiben auf gpt-oss, sie sind klein.

### Bildquellen (20.11.2026)
- ULB-PDFs: 1000 px; die ULB-Website hat einen Bot-Schutz (kein automatischer Abruf höherer Auflösung).
- **BSB-Scans auf archive.org** (IIIF, 1800–2500 px): mindestens Bd. 2 (zwei Items), 4/1a (Teil), 4/1c, 4/1e,
  4/2 (Teil II, dazu ein Google-Scan des ganzen Bandes), 8 und die 1. Auflage 1839. `ea_print.ia_images` richtet
  sie seitengenau aus (`config/ia_items.tsv`).

---

## 5. Phasen

| Phase | Was | Ergebnis / Abnahme |
|---|---|---|
| **P0** Einrichten | Repos `thodel/ea_print` (zuerst privat) und `thodel/ea_print_pages` (öffentlich, Pages, MIT + CC0) anlegen; PDFs nach `/mnt/wbkolleg_dh_1/tei/ea_print/pdfs` (3 TB frei); Inventar aus Lesezeichen; ULB-Hochauflösung prüfen | `config/volumes.tsv`, Platzhalterseite online |
| **P1** Auflösungstest | 30 Seiten (Text, Fussnoten, Gesandtenliste, Register) in drei Varianten: 1000 px · ×2 hochskaliert · ULB-Original | Entscheid Bildquelle (Unterschiede mit `compare_readings` aus dem ATR-MCP, Endabschnitte lesen) |
| **P2** Pilot | ~300 Seiten aus 6 Bänden (EA_1, EA_2, EA_4_1b, EA_5_2_I, EA_6_2_II, EA_8), Prompt EA-v1 | Labels, ſ/f, Umlaute über Fraktur-e, Truncation; Prompt v2 |
| **P3** Vollauf | alle Seiten nach §4, Priorität: zuerst Bände, die von SSRQ am häufigsten zitiert werden (IV 1a–1e, I, II, III) | `pages.db`, `ocr status` |
| **P4** Struktur + Trennung | Stückanker, Metadaten, Referat/Wortlaut | Stichprobe 50 Stücke von Hand: Nr./Datum/Ort/Gesandte richtig |
| **P5** Register + Super-Register | 1 261 Registerseiten → Einträge → Cluster | Auflösung der Seitenverweise auf Stücke ≥ 95 % |
| **P6** Verknüpfung | SSRQ/HLS/KF/HBLS/Wikidata, Gesandte → Personen | Präzision in Stichprobe |
| **P7** Site + Querverweise | ea_print_pages; SSRQ→EA-Links in ssrq_print_pages | öffentlich |
| **P8** (später) | ~~EA_1_1839, Register Bd. 1, fehlender Teil von Bd. 5/2 beschaffen~~ (erledigt 30.11./1.12., siehe «Lücken»); MCP | |

P0 und P1 sind in einem Tag machbar und blockieren nichts bei SSRQ/Telefonbüchern.

---

## P1 — Ergebnis des Auflösungstests (20.11.2026)

30 Seiten aus 9 Bänden (Abschiede, Beilagen, Anhang, Titelei), qwen3.8-27b, Prompt ea-v1; dazu 10 Seiten aus Bd. 4/1c
mit BSB-Scans (archive.org, ~1600 px, Blatt je Seite über die gedruckten Seitenzahlen zugeordnet: +2 in Teil 1,
−9 in Teil 2).

| Variante | Seiten | ok | s/Seite | Tokens/Seite | Zeichen/Seite |
|---|---:|---:|---:|---:|---:|
| native (ULB, 1000 px) | 30 | 30 | 33 | 1 506 | 3 782 |
| ×2 (Lanczos) | 30 | 30 | 28 | 1 416 | 3 772 |
| ext (BSB, nur 4/1c) | 10 | 10 | 35 | – | – |

Keine abgebrochenen Seiten. Abweichung native↔×2 3,4 %; auf 4/1c native↔ext 10,8 %, ×2↔ext 9,0 %.
Abgleich am Bild (Bd. 4/1c S. 310, 10 Zeilen):
- **native** liest am schlechtesten: „Seinzubringen“, „Solberg“, „Zufuhreite“; auf S. 179 von 4/1b „fein folle“, „jubilischen“ (zudienlichen), „Wülflinen“ (Mülinen).
- **×2** behebt die meisten dieser Fehler (4/1b S. 179 richtig: sein solle, zudienlichen, Mülinen, gnediger).
- **ext** ist nicht klar besser als ×2 (eigene Fehler: „Goldern“, „Fuhrleute“), deckt nur einen Teil der Bände ab und
  braucht die Seitenzuordnung → **Entscheid: ×2 auf den ULB-PDFs** für alle Bände.

**Fehler aller Varianten → Prompt ea-v2:**
1. **Artikelbuchstaben** (fett gesetzt **q. r. s. t.**) gehen verloren oder werden erfunden (×2: „a. b. c. d.“, ext: „¶.“,
   native: „⟦m: 1.⟧“). Sie sind die Adresse der Verhandlungspunkte (Register und SSRQ zitieren „Nr 116 t“) → im Prompt
   ausdrücklich: fette Buchstaben/Ziffern am Absatz- oder Satzanfang genau so übernehmen.
2. **Stilles Modernisieren:** „Bürgermeister“ für gedrucktes „Burgermeister“, „absondere“ für „absöndere“,
   „Landschreibers“ für „Landschribers“, „gnädiger“ für „gnediger“ (native).
3. **ſ als f:** ~0,5 % der Wörter („fo“, „fie“, „fich“, „ift“, „diefe“, „Abfchied“), in allen Varianten. Die Formen sind im
   Korpus nie richtig → Nachkorrektur über eine feste Liste (wie `glyph_fix.tsv` bei der SSRQ), zusätzlich im Prompt.

## Lesertest qwen ↔ Gemini (21.11.2026)

Dieselben 30 Seiten, Prompt ea-v2, Bild ×2. Gemini mit `thinking_level=LOW` wie in adressbuecher-aarau (dort
16.11.2026 auf Fraktur: Gemini 95 % der Seiten voll korrekt, qwen 61 %). Schlüssel wie dort aus `GEMINI_API_KEY` oder
`~/Repos/adressbuecher-bern-frueh/.env`; Gemini läuft vom Mac, nicht auf tei.

| Leser | s/Seite | Eingabe-Tok. | Ausgabe-Tok. (davon Denken) | ſ-als-f-Reste | Artikelbuchstaben |
|---|---:|---:|---:|---:|---|
| qwen3.8-27b, ea-v1 | 28 | – | 1 416 | 157 | teils erfunden (a. b. c.) |
| qwen3.8-27b, ea-v2 | ~30 | – | ~1 400 | 160 (nach Nachkorrektur) | richtig |
| gemini-3.5-flash | 11 | 2 093 | 2 285 (Denken bis 5 700 auf Registerseiten) | 65 | richtig |
| **gemini-3.8-flash** | 11 | 2 093 | **1 340 (kein Denken)** | **0** | richtig (fett: `**m.**`) |

Abweichung der beiden Gemini untereinander 0,7 %, qwen ↔ Gemini 1,9 %. **Am Bild geprüft** (Bd. 2 S. 90, Bd. 4/1c S. 310):
wo qwen und Gemini abweichen, hat Gemini recht — *Crütz* (qwen „Erstig“), *Eideserneuerung* („Eiderneuerung“),
*Vitznau* („Bignau“, 5×), *Raths*, *Abyberg* („Ahyberg“), *absöndere*, *Burgermeister*, *Golder*, *Fuhrleite*.
qwen macht auf Druckseiten etwa 15 Wortfehler auf 540 Wörter (~3 %), vor allem bei Namen — genau dort, wo das
Register und die Verknüpfung sie brauchen.

**Kosten, gemessen** (25 900 Seiten, Preise aus Drittquellen, vor Entscheid auf ai.google.dev/pricing prüfen):

| Modell | $/Seite | ganzes Korpus | Batch-API |
|---|---:|---:|---:|
| gemini-3.5-flash (1,50/9,00 $) | 0,024 | ~615 $ | ~310 $ |
| gemini-3.8-flash, Einführungspreis bis 31.12.2026 (0,75/3,75 $) | 0,0066 | **~170 $** | ~85 $ |
| gemini-3.8-flash ab 1.1.2027 (1,50/7,50 $) | 0,013 | ~340 $ | ~170 $ |

→ **Empfehlung: gemini-3.8-flash** für die Seiten-OCR. Besser als qwen und billiger als 3.5. Dazu entfällt der
Konflikt mit SSRQ/Telefonbüchern/Vernetzte Schweiz auf GPUStack. Mit 6 parallelen Anfragen ~2 000 Seiten/h → Korpus in
~13 h, also noch zum Einführungspreis. Die Folgeschritte (Trennung, Register) bleiben auf gpt-oss.

## P2 — Pilot (21.11.2026)

300 Seiten, je 50 aus EA_1, EA_2, EA_4_1b, EA_5_2_I, EA_6_2_II, EA_8 (über den Band verteilt), Prompt ea-v2, Bild ×2.

**gemini-3.8-flash** (Mac, 6 parallel): 300 Seiten in 9 min (~1 950 Seiten/h), **1,72 $** (2 095 Eingabe- und
1 109 Ausgabetokens je Seite → ganzes Korpus **~150 $** zum Einführungspreis).
- 298 ok, **2 leer mit `finish=RECITATION`** (EA_1 S. 345, 419): Googles Filter gegen das Wiedergeben bekannter Texte
  (die EA stehen in Google Books). Hochgerechnet ~170 Seiten → **Rückfall auf qwen3.8** für genau diese Seiten.
- Seitenenden vollständig (Stichprobe), keine Schleifen, kein Abbruch.
- Labels: Abschiede `TEXT 409, HEADING 272, ARCHIVE 195, ENVOYS 70, QUOTE 65, NOTES 35`; Beilagen überwiegend `SOURCE`;
  Register `INDEX`. Zwei erfundene Labels (`FOOTER`, `FOOTNOTE`) → beim TEI-Bau auf HEADER/NOTES abbilden.
- Gesandtenlisten sauber („Uri. Heinrich Trösch, Landammann; Melchior Megnet, Alt-Landammann und Landshauptmann.
  Schwyz. …“), Artikelbuchstaben a.–h. vollständig. Kleinigkeit: ꝛc. wird als „2c.“ gelesen → Nachkorrektur.

**qwen3.8-27b** (tei): 300/300 ok, 2 h 10 min mit 1 Arbeiter (Vorrang Vernetzte Schweiz, Steuerung greift), 26 s/Seite.

**qwen ↔ Gemini auf denselben 300 Seiten** (23.11.2026): 7,2 abweichende Stellen je 100 Wörter; in Beilagen (Quellen im
Wortlaut) am meisten. Häufigste Abweichungen (qwen → Gemini): *und → vnd* 602×, *auch → ouch* 146×, *uns → vns* 68×,
*laffen → lassen*, *Eidgenoffen → Eidgenossen*, *fy → sy*, *Jnen → Inen*, *umb → vmb*. **qwen modernisiert die
Quellenzitate systematisch** (v → u, ou → au) und liest dort ſ als f — trotz Prompt ea-v2.
Am Bild geprüft (Bd. 2 S. 158, ~60 Wörter Urkundentext): **Gemini ~5 Fehler** (*Desterrich* für Oesterrich,
*Lousfenberg*, *Walt⸗hut*, normalisiert *Graffschaft*, *herschaft*), **qwen ~20** (*fol, und, zwifchent, gnedigsten,
Oesterreich, liete, Kronenfeld* für Frowenfeld, *Kinegk, Veldstich, Bluden, Kapperschwy*).

→ **Entscheid (Tobias, 21.11.2026: „falls Gemini so viel besser ist, am 1.12. starten“): Vollauf mit gemini-3.8-flash
ab 1.12.2026**, weil die Kosten erst im Dezember anfallen dürfen.
- `scripts/run_gemini_full.sh`, ausgelöst von launchd (`~/Library/LaunchAgents/ch.unibe.dh.ea-gemini.plist`, täglich
  00:10; das Skript arbeitet nur vom 1. bis 31.12.2026 und bis `data/gemini38/DONE` existiert). Ein verpasster Start
  wird beim Aufwachen nachgeholt; ein abgebrochener Lauf setzt am nächsten Tag fort. `caffeinate` hält den Mac wach.
- Budgetgrenze 250 $ (`--budget`, aus den gespeicherten Tokens), erwartet ~145 $ für 25 394 offene Seiten.
- PDFs als Hardlinks in `data/pdfs` (launchd darf `~/Documents` nicht lesen — am 23.11. geprüft, Zugriff und
  Schlüssel ok).
- Danach: Seiten mit `RECITATION` (erwartet ~170) mit qwen auf tei nachlesen; Gemini-Lesungen in die `pages.db` auf
  tei übernehmen (`variant`/`model` je Seite); Nachkorrektur *2c. → ꝛc.*, Hochzahlen *² → ^{2}*, Labels *FOOTER/FOOTNOTE*.

## Vorbereitung Segmentierung und TEI-Bau (23.11.2026)

Zusammenhängende Entwicklungsseiten mit qwen auf tei gelesen (EA_1 S. 22–49, EA_4_1b 20–79, EA_5_2_I 14–70,
EA_6_2_II 8–39, EA_8 14–33; 1 Arbeiter wegen Vorrang). `scripts/run_downstream.sh` (TEI → Segmentierung → Site)
läuft durch: Gemini-Lesung zuerst, qwen füllt.

- Stücknummern in allen fünf Abschnitten lückenlos (EA_1 1–75, EA_4_1b 1–23, EA_5_2_I 1–30, EA_6_2_II 1–15, EA_8 1–15);
  keine abgelehnten Anker innerhalb der Abschnitte, keine ungeparsten Überschriften mehr.
- Neu: Anhang-Regesten in Bd. 1 („1250, Verbindung …“) erhalten das Datum aus dem Textanfang (EA_1 jetzt 162/162 datiert);
  Art des Tages aus dem Textanfang („Tag der V Orte. — …“, Bd. 4); Querverweise bei den Gesandten
  („Man sehe Vogtei Uznach Art. 6 bis 13“, „Landvögte Art. 158; …“) werden als `refs` abgetrennt statt als Gesandte gelesen.
- Gesandte: Bd. 5/2 56/66 Stücke; Bd. 4/1b nur 7/43 — dort druckt die Edition für viele kleine Tage keine Gesandtenliste (kein Fehler).
- Buchstabenfolgen der Verhandlungspunkte: Lücken sind fast immer Druckeigenheiten (kein j; zusammengefasste
  Verweise „c, d. (S. u. Baden.)“). Sammelverweise: siehe unten.
- Offen für die Vollauflage: Herrschaftsteile (Themen statt datierter Abschiede, EA_6_2_II nur 18/39 datiert),
  Jahresüberschriften „1780.“ in Bd. 8 (werden korrekt verworfen), Register/Superindex.
- Tests: 7 (Datum, Überschriften, Gesandte, Querverweise, Textanfang-Datum/-Art, Punkte, Normalisierung).

## Herrschaftsteile und Sammelverweise (23.11.2026)

- **Herrschaftsteile** (Bd. 4/2 II, 5/1 II, 6/1 II, 6/2 II, 7/1, 7/2, 8; Teile „Herrschafts-“ und „Schirmortsangelegenheiten“
  laut Lesezeichen): ein Stück je Herrschaft (`<vol>-HNN`), darin Themen/Unterthemen (Überschriften), Jahresköpfe
  (Bd. 8) und fortlaufend nummerierte Artikel `{no, topic, sub, year, text, absch[], par[]}`. Artikelgrenzen:
  „Art. N.“, Trenner „—“ / „||“, auch wenn der Trenner im OCR fehlt (nach „Absch. 92. n.“ / „§ 9.“); nach ungelesenen
  Seiten darf ein Block mit beliebiger Nummer beginnen. Jahr: „(1681).“ / „1778.“ / „1. 1781.“, sonst vom Vorgänger
  geerbt. Beamtenlisten und Übersichten vor Art. 1 → `intro`. EA_6_2_II Gemeine deutsche Vogteien: Art. 1–105 lückenlos;
  in allen gelesenen Strecken keine Lücke unter 10 Nummern mehr.
- **Sammelverweise**: Tabellen „Man sehe das Verhandelte im Abschnitte Herrschaftsangelegenheiten: Landvogtei Mainthal.
  a, c, d. Art. 202–204. Justizsachen …“ (Ditto „„“) → je Buchstabe ein Punkt `kind: verweis` mit Ziel
  {Herrschaft, Art., Thema}; „c, d. (S. u. Baden.)“ wird in Einzelpunkte zerlegt; Doppelungen (S.-u.-Punkt + Tabelle)
  werden zusammengeführt. Bd. 7–8: „bei der Vogtei Uznach Art. 1 bis 5“ → `xrefs`.
- **Verlinkung** (`link_all`, nach der Segmentierung): Herrschaftsname → Abschnitt per Wortstämmen (ſ-Fehler, „Freie Aemter“),
  bei Themen statt Herrschaften („Landvögte Art. 158“) der zuletzt genannte bzw. im Stücktitel genannte Abschnitt; bei
  mehreren Kandidaten der, dessen gelesene Artikelnummern passen. Bd. 4–6: Ziel ist der Band II (EA_6_2_I → EA_6_2_II);
  Rückweg „Absch. 92. n.“ → Abschied Nr. 92 im Band I, dazu Rückverweise „verhandelt in Nr. …“ an jedem Artikel.
- Website: Herrschaftsseiten mit Themenleiste, Artikeln (Anker `#art-N`), Links zu den Abschieden; Verweis-Punkte der
  Abschiede verlinken auf den Artikel. Bd. 5/2 II ist seit 30.11. im Bestand (vorher ohne Link).
- Tests: 10.

## Register und Super-Register (23.11.2026)

Vorbereitet und am Pilot erprobt (P5); der volle Lauf folgt nach dem Gemini-Lesedurchgang.

- **`ea_print.register`** (Stufe 5a): Registerseiten aus dem TEI (pb/@type=register), getrennt nach den Teilen aus den
  Lesezeichen (Materien-, Orts-, Personenregister, Bd. 6/2 dazu „Verzeichnis der Gesandten“; Bd. 1–3 ein gemischtes
  Register). Die Einzüge der Untereinträge sind im OCR verloren → gpt-oss-120b gliedert (Haupteintrag, Untereintrag
  „Abschiede > Ausfertigung“, Wiederholungszeichen „″“ aufgelöst, „s.“-Verweise). **Die Seitenzahlen kommen nicht vom
  Modell:** es kopiert den Verweistext, `parse_refs` liest ihn (92 (2), 357 f., 450 ff., 567—569, (372) indirekt,
  1464—67) und behält nur Zahlen, die im Abschnitt stehen. Bd. 7–8 Personenregister: „17 G. [1786] 112.“ =
  Ort Nr. 17, Rolle G./M./L., Jahr → `ort_no`, `role`, `year` je Seite (Legende nur in Bd. 8, „Bemerkungen“ 5: 1 Zürich … 20 Wallis →
  `register.ORT_LEGEND`, Feld `ort`; Bd. 7 druckt keine Nummern). Abschnitt-Cache `data/register_cache.db`.
- **Lauf auf tei** (`scripts/run_register.sh [vols]`, dort liegt der Schlüssel): Code und TEI hin, `out/index` zurück.
  Die gpt-oss-Slots werden mit ssrq_print geteilt (`~/ssrq_print/data/llm_slots`, 2 tags / 4 nachts, `ea_print.llm_slots`);
  läuft ein Vorrangjob (config/priority.tsv), nimmt EA höchstens einen Slot und nur als Erster in der Warteschlange.
- **`ea_print.superindex`** (Stufe 5b): Register eines _II-Teils decken beide Teile ab (durchgehende Paginierung);
  Seite → pb und alle Stücke, die die Seite umfassen (bei Herrschaftsteilen auch die Artikel `#art-N`). Cluster je Typ
  (Personen/Familien/Orte/Körperschaften/Sachen; Untereinträge bleiben im Haupteintrag), normalisiert + rapidfuzz ≥ 92,
  Personen nicht über > 60 Jahre. **Gesandtenregister** aus den Stückbeschreibungen (Name + Ort, > 30 Jahre Lücke =
  neue Person, Anzeige „Familienname, Vornamen“). Ausgabe `out/superindex/*.jsonl`, `documents.jsonl`, `report.json`.
- **Site** (`ea_print.site_register`): r/index.html, r/<typ>/<L>.html, r/gesandte/<L>.html, v/<Band>/register.html,
  „Im Register“ auf jeder Stückseite, Gesandte auf den Stückseiten verlinkt, Super-Stückverzeichnis s/documents.html.
- `run_downstream.sh`: superindex vor site; `EA_REGISTER=1` ruft vorher den Registerlauf auf tei auf.

**Pilot (23 Registerseiten aus 5 Bänden, 42 Abschnitte, ~30 min mit einem Slot neben SSRQ `bios`):**

| Band | Einträge | Seitenverweise | davon einem Stück zugeordnet |
|---|---|---|---|
| EA_1 | 190 | 461 | 100 % |
| EA_2 | 234 | 725 | 98 % |
| EA_4_1b | 223 | 1 516 | 94 % |
| EA_6_2_II | 641 | 1 609 | 49 % (Verweise in Teil I: EA_6_2_I ist noch nicht gegliedert; Seite → pb stimmt) |
| EA_8 | 206 | 535 | 92 % |

Super-Register: 510 Personen, 42 Familien, 227 Orte, 6 Körperschaften, 283 Sachen; Gesandtenregister 510 Personen /
808 Auftritte. Ziel P5 (≥ 95 % Stückzuordnung) ist erreicht, wo der Band gegliedert ist; der Rest sind
ungelesene oder nicht gegliederte Seiten. Bekannt: an Abschnittsgrenzen verliert ein Untereintrag gelegentlich
seinen Haupteintrag.

Offen: –

## Nachträge 30.11.2026

- **Bd. 7–8 Anhang:** Noten („Zu Abschied N. (Seite …)“, „Zu Seite N.“) und Listen sind eigene Stücke `<vol>-N###`
  mit Link „Zu“ auf den Abschied (EA_7_1 71/58, EA_7_2 64/49, EA_8 61/50 verknüpft). Register EA_8 87,8 % → 99,7 %.
- **Seitenzahlen:** `inventory.fill_printed` ergänzt fehlende Seiten-Lesezeichen zwischen konsistenten Nachbarn;
  `split_register` trennt „Anhang und Register“ (EA_4_1a).
- **Register:** Jahrescodes „[1797/8]“, „[1795.]“ werden nicht mehr als Seiten gelesen.
- **SSRQ→EA:** „1“/„Abt. 1“ vor der Nummer übersprungen, explizites „S.“ gewinnt: 1 086 → 1 196 auf Stück.
- **Ortsnummern Bd. 8:** Legende abgebildet, 1 888 Verweise mit Stand („Gesandter (Schwyz) 1782“), 410 Personen.
- **Register-Personen ↔ Gesandte** (`superindex.link_envoys`): gleicher Nachname, Vornamen verträglich (Abkürzungen per
  Präfix), Stand nicht widersprüchlich (Bd. 8 Ortsnummer, „aus Wallis“ im Lemma), Zeit passt. *sicher* = Register
  zitiert eine Seite eines Abschieds, in dessen Gesandtenliste die Person steht; *wahrscheinlich* = Vorname fehlt
  einseitig (einziger Kandidat) oder kein gemeinsamer Abschied, aber einziger gleichnamiger Gesandter der Zeit.
  Verschmolzene Gesandtenlisten („… und …“, „Schenklin. Toggenburg.“) ausgeschlossen. 4 407 Personen verknüpft
  (2 842 sicher, 1 565 wahrscheinlich), 4 766 von 12 265 Gesandten mit 39 133 von 62 662 Auftritten.
- **Registerpersonen zusammengeführt über Gesandte** (`superindex.merge_via_envoys`): zwei Registereinträge, die
  *sicher* mit demselben Gesandten verknüpft sind, werden eine Person, wenn die Vornamen übereinstimmen, keiner als
  der Ältere/Jüngere markiert ist, die Bandperioden ≤ 15 Jahre auseinanderliegen und die Gesandten-Auftritte beider
  zusammen ≤ 50 Jahre umfassen (sonst andere Generation: Orell, Pfister, Brand, Imhof getrennt gelassen); im selben
  Band nur bei identischen Vornamen. 48 Einträge eingegangen (nach der Namensbereinigung; z. B. Abegg, Joseph Franz Fidel Bd. 7/2 + Joseph Fidel
  Bd. 8); alte Anker bleiben gültig.
- **Allgemeine Bereinigung der Registerpersonen** (`superindex.merge_same_name`, vor der Gesandten-Verknüpfung):
  gleicher Nachname + gleiche Vornamen, nur durch die Beschreibung getrennt („Schilter, Jost“ / „…, Landammann, von
  Schwyz“), werden eine Person — wenn keiner der Ältere/Jüngere ist, der Stand und ein blosser Ort nach dem Namen
  nicht widersprechen („Falk, Hans, Baden“ ≠ „…, Freiburg“), die Bandperioden ≤ 15 Jahre auseinander und zusammen
  ≤ 70 Jahre liegen, und im selben Band nur aus verschiedenen Registerteilen (Personen- vs. Orts-/Materienregister,
  Verzeichnis; innerhalb einer Liste trennt das Register absichtlich). Häufige Namen (≥ 20 Vornamen unter dem
  Nachnamen: Meyer, Müller …) nur bei gleichem Stand. 720 Einträge eingegangen, dazu 48 über Gesandte; Personen
  32 619 → 31 851. Keine zusammengeführte Person mit zwei Ständen. Grenzfall: Väter/Söhne gleichen Namens innerhalb
  von 70 Jahren ohne „der Ältere“ (z. B. Bubenberg, Adrian von) bleiben möglich.
- **Normdaten** (`ea_print.authority`, in `superindex` nach den Zusammenführungen): Registerpersonen → HLS (mit
  Wikidata-QID und GND aus `eos_persons/hls_bios_wikidata.csv`, 8 005 Personen vor 1800) und SSRQ (48 481 Personen,
  `vernetzte-vormoderne/data/norm/ssrq/persons.jsonl`; Pfade über `EA_HLS_CSV`, `EA_SSRQ_PERSONS`). Ein Name
  führt nie etwas zusammen, er gibt einen Link mit Stufe. HLS: gleicher Nachname, gleiche Vornamen in Folge (mehr
  oder weniger nur bei seltenem Namen), Tätigkeit im Leben (Gesandtenjahre in Geburt + 15 … Tod + 2; Bandperiode
  mit ≥ 5 Jahren Erwachsenenleben), Stand nicht widersprüchlich zur HLS-Kurzbeschreibung (Adjektiv, Hauptort,
  Kantonskürzel), kein Geistlicher gegen weltliches Amt, häufiger Name nur mit Gesandtenjahren und gleichem Stand,
  genau ein Kandidat. *sicher* = Gesandtenjahre + gleiche Vornamen. SSRQ: *sicher* über die HLS-Id im SSRQ-Register
  (Nachname, Vornamen, Jahre ± 30 geprüft), sonst gleiche Vornamen, Jahre ± 10, Stand aus der SSRQ-Notiz, einziger
  Kandidat. Ergebnis: 637 HLS (258 sicher, 379 wahrscheinlich, alle mit Wikidata), 299 SSRQ, 894 Personen.
  Stichproben-Fehler behoben: Im Thurn (Schaffhausen) ≠ zum Thurn (Wallis), Högger Decan ≠ Offizier, Frey/Keller
  (häufige Namen), Blumer (zu jung), SSRQ-Brücken mit fremder HLS-Id.
- **Wikidata ohne HLS-Artikel** (`ea_print.wikidata`, einmal `python -m ea_print.wikidata fetch`, Cache
  `data/wikidata_persons.jsonl`, Blöcke in `data/wikidata_blocks/` – ein abgebrochener Abruf setzt fort; WDQS drosselt
  auf 1 Anfrage/min): 9 561 Menschen, gestorben 1300–1830, mit Schweizer/eidgenössischer/Genfer Staatsangehörigkeit,
  Geburtsort in der Schweiz oder HLS-Id; Label und Aliase (de/fr/it/en) umgekehrt, Familienname (P734) muss passen.
  Für Registerpersonen ohne HLS-Link dieselben Regeln; trägt das Wikidata-Item eine HLS-Id, wird sie übernommen
  („HLS ?“ über Wikidata). Der Kanton des Geburtsorts (auch für HLS-Personen, über HLS-Id bzw. QID) zählt beim
  häufigen Namen als Stand, verwirft aber nie (in Zürich geboren, Stadtschreiber in Bern: Megander, Cyro).
  Ergebnis: HLS 676 (297 sicher), Wikidata ohne eigenen HLS-Treffer 143 (49 sicher; 99 davon mit HLS-Id),
  1 071 Personen mit Normdaten.
- **Königsfelden** (`authority`, `EA_KF_PERSONS` = `vernetzte-vormoderne/data/norm/kf/persons.jsonl`, 5 260 Personen,
  Ids = SSRQ `per…`; Link `koenigsfelden.sources-online.org/detail.html?ref=per…`): über die gefundene SSRQ-Person
  (deren Stufe), sonst wie SSRQ nach Name (Name umgekehrt, gleiche Vornamen, Dokumentjahre ± 10, Lebensdaten falls
  bekannt). Ein im EA-Register häufiger Nachname braucht KF-Lebensdaten; eine KF-Spanne über 60 Jahre (mehrere
  Personen unter einem Namen) zählt nicht; eine KF-Person für zwei EA-Personen (Hans Hug, St. Gallen / Luzern) für
  keine. Ergebnis: 83 KF-Links (1 sicher), 1 125 Personen mit Normdaten.
- **Suche über das Register** (`ea_print.site_search`, `s/suche.html`, Facettensuche aus ssrq_print): 81 186
  Einträge (Register aller Bände und Gesandtenregister) in Blöcken zu 2 000, invertierter Index nach den ersten zwei
  Buchstaben (normalisiert wie `superindex.norm`, im JS um th/t, ck/k ergänzt), Facetten Typ, Stand, Band,
  Normdaten (HLS, Wikidata, GND, SSRQ, Königsfelden, Personen ohne), Gesandte; Zeitraum nach den Jahren der
  Abschiede, Sortierung nach Belegen, im Zeitraum, alphabetisch, chronologisch. 20 MB, nichts lädt mehr als nötig.
- **Typ-Fehler im Register** (`superindex.entry_type`): gpt-oss hatte in den Gesandtenverzeichnissen (Bd. 5/2, 6/1,
  6/2) 920 Namen als Ort und 408 als „envoy“ typisiert – alle Personen; nur Stand-Überschriften (Bern., St. Gallen,
  Abtei., Abt von St. Gallen) bleiben Orte. Im Personenregister werden Haupteinträge mit Herrschertitel oder
  Ordnungszahl Personen (111: Karl V., Constanz, Bischöfe, Frankreich, Könige …), und Unterzeilen unter einer Person
  (Papst › Wahl, Billanis › Rom; 84) gehören zu dieser Person statt einen Sach- oder Ortseintrag unter ihrem Namen
  zu bilden. Personen unter einem Ort (Landvögte) und Orte, die ein Seitenwechsel ins Personenregister trägt,
  waren richtig typisiert. Orte 14 407 → 13 550, Personen 31 851 → 32 401, mit Gesandten verknüpft 4 247 → 4 519,
  HLS sicher 297 → 336. Von Hand (`config/register_fixes.tsv`: Id → Lemma, Typ, Oberbegriff, angewandt in
  `superindex.register_fixes`): Bd. 3/2 S. 199 und 201, Gänsefüsschen als Unterzeile gelesen – „ „ Bern. → Lombard,
  Hans, Bern; „ Niclaus, Freiburg. → Lombard, Niclaus, Freiburg; „ „ Kämmerer. → Molzan, Joachim, Kämmerer.
- **Gänsefüsschen und Vornamen-Unterzeilen** (`superindex.sub_person_label`): 4 826 Zeilen mit „ in den
  Registerseiten; der Abgleich Zeile ↔ Eintrag über die Seitenzahlen trägt nicht (Formate, Referenzen), geprüft wird
  daher das Ergebnis: Personen, deren Lemma den Namen der Kopfzeile nicht enthält (3 657). Ergänzt wird nur, wo das
  Lemma mit einem Vornamen beginnt (Vornamen ≥ 8× im Index) und keinen eigenen Familiennamen trägt: Familie oder
  Adel › Vorname → „Werdenberg, Hugo von“, „Nägeli, Sebastian“ (≈ 430); Amt › Vorname → „Bernhard (Rheinau, Äbte
  von)“ (≈ 500); Person › Gänsefüsschenzeile → „Lombard, Niclaus, Freiburg“, Bd. 6/2 ohne Komma „Carli (Carlino),
  Johann“ (≈ 80). Nicht ergänzt: Stand- und Sammelüberschriften (Schaffhausen, Landvögte, Einzelne), Lemmata mit
  eigenem Namen. Personen 32 403 → 32 724 (Vornamen allein fassen nicht mehr Verschiedene zusammen), mit Gesandten
  verknüpft 4 519 → 4 553, mit Normdaten 1 167 → 1 188.
- **Register zu Bd. 1 (1864)** und **erste Ausgabe (1839)** (`ea_print.edition1839`): beide mit qwen auf tei
  gelesen (27 + 195 S., kostenlos). Das Register gehört zur 1. Ausgabe (Kopp, Lucern 1839): arabische Zahlen deren
  Textseiten (1–112), römische die Seiten der Beilagen (III–LXVI). Konkordanz: 194 numerierte Abschiede (Nummer,
  Datum aus Kopfzeilen; OCR „Feumonat“, „Chriftmonat“, „Sornung“ angeglichen) und 32 Beilagen (aus dem Verzeichniß)
  → Stück von Bd. 1 (1874) am selben Tag (Abschiede, Anhang, Beilagen): 186 bzw. 31, vier davon über ± 7 Tage
  (1874 umdatiert, z. B. Nr. 102: 22. → 17. Juli 1414). Seite → Stücke, die auf ihr beginnen, und das von der
  Vorseite fortlaufende. Register mit gpt-oss (`register.py`: römische Seiten als „R:XXV“ nur für EA_1_REG,
  hochgestellte Zahlen „35^{2}“ jetzt überall als Anzahl), 1 593 Einträge, 4 447 Seitenverweise (872 römisch,
  602 mit G. = Gesandter); bei Laden (`edition1839.fix_entries`): „622“ → S. 62 zweimal (219), elternlose
  Unterzeilen unter den Haupteintrag davor. 98,5 % der Verweise treffen ein Stück; auf der Site „1839: 51“ mit Link
  ins Stück von 1874; 315 Einträge mit Bd.-1-Einträgen von 1874 zusammengeführt, 720 nur 1864 (andere Schreibung,
  qwen-Lesefehler). Bandseiten EA_1_1839 und EA_1_REG erklären das.
- **Werdenberg-Varianten zusammengeführt** (2026-12-01): Ort „Werdenberg“ mit „Werdenberg, Grafschaft/Herrschaft/
  Landvogtei“ und Sache „Landvogtei Werdenberg“ (Bd. 5/2), Familie „Werdenberg, Grafen von“ mit „Grafen“, „Grafen
  und Gräfinnen von“, „Werdenberg und Sargans, Grafen von“ – von Hand in `config/register_same.tsv`
  (`superindex.register_same`; kein allgemeiner Rang-Abstrich, sonst fielen Stadt und Grafschaft Baden zusammen).
  Allgemein: Adelstitel (Graf, Grafen, Freiherr, Markgraf, Herzog …) zählen nicht als Vorname; Doppelhaus „A und
  B, X Graf von“ → Familienname A; Adelshäuser fallen nicht unter die Regel für häufige Familiennamen (Meyer, Müller);
  `merge_same_name` prüft die Generation an den Jahren der zitierten Stücke (`cited`: ≤ 30 J. Lücke, ≤ 60 J.
  gesamt) statt an den Bandzeiträumen. Ergebnis: „Werdenberg und Sargans, Georg Graf von“ mit „Werdenberg, Georg“
  (Bd. 2) und „Graf Jörg von Werdenberg“ (98 Verweise), „Werdenberg, Felix“ aus Bd. 3/2, 4/1a, 4/1b; sonst
  ≈ 110 weitere Personen über Bandgrenzen (Zelger, Ziegler, Tschudi Meinrad, Bubenberg Adrian …); Personen
  33 033 → 32 993, gleichnamig zusammengeführt 756 → 808, mit Normdaten 1 193 → 1 204.
- **Generationen über Bandgrenzen getrennt** (2026-12-01): `build_clusters` führte gleichnamige Personen
  verschiedener Bände zusammen, wenn die Bandzeiträume ≤ 60 J. auseinander lagen („Werdenberg, Hugo“ Bd. 2 und
  Bd. 3/2). Jetzt zusätzlich: die zitierten Stücke dürfen über Bandgrenzen höchstens 60 J. umspannen (Hugo:
  1424–1475 und 1504 → zwei Personen); Herrscher mit Ordnungszahl (Ludwig XV, Philipp IV) ausgenommen, innerhalb
  eines Bandes unverändert. 443 bisherige Einträge getrennt (Hirzel, Salomon über 180 J.; Erlach, Hans Rudolf
  1478/1544/1601 …); Personen 32 993 → 33 435, mit Gesandten verknüpft 4 564 → 4 670, mit Normdaten 1 204 → 1 236
  (HLS sicher 343 → 361).
- **Personen von Hand zusammengeführt** (2026-12-01): `config/register_join.tsv` (Label, Band -> Label, Band),
  `merge_by_hand` nach `merge_same_name`, auch gegen die Zeitspannen-Regel: Hugo von Werdenberg Bd. 2 (Trier 1473, Neuss
  1475) + Bd. 3/1 + 3/2 (Beleg 1424 bleibt im selben Registereintrag); Graf Jörg Bd. 8 (Verkauf Sargans 1483) =
  Werdenberg und Sargans, Georg.
- **Einleitungen** (2026-12-01, Issue #4 Schritte 1, 2, 4, 5; `ea_print/site_sections.py`): `s/sections.html`
  Tabelle aller Vorspann-, Register- und Berichtigungsteile (24 Bände, Druckjahr aus den Titelseiten);
  `s/vorwort/<Band>.html` die Vorworte als Text (19 Bände, Absätze aus kurzen Schlusszeilen, Seitenwechsel
  verlinkt), Link auf jeder Bandseite; `s/vorworte.html` Umfang Vorwort gegen Band (SVG) und Matrizen der genannten
  Personen (nach Titeln) und Archive; `s/verzeichnisse.html` Abgleich der Verzeichnisse der Tagsatzungen (Bd. 4/2 I
  bis 6/2 I) mit den Stücken nach Nummer, Ort und Tag: 97–99 % stimmen, Rest als Prüfliste (fehlende
  Stücke behoben, Issue #6). Die Meta-Einleitung (Schritt 3) entfällt (Entscheid 4.12.2026).
- **Karte** (2026-12-01, Issue #3; `ea_print/places.py`, `ea_print/site_map.py`): Wikidata-Ortsverzeichnis wie in
  ssrq_print (Abfrage je Klasse und Grenzland, Fehlschläge übersprungen: Klöster, Täler, Italien; 39 300 Einträge,
  Cache `data/wikidata_raw/`). Tagungsorte aus den Stücken (`meeting_place` ergänzt «St.» aus der Kopfzeile),
  alte Schreibungen und Fehlgriffe gleichnamiger Orte (Wil, Biel, Brugg, Romont, Freiburg) in
  `config/tagungsorte.tsv`: 349 Orte, 10 074 von 10 200 Abschieden (99 %). Registerorte: 2 810 von 13 767 Clustern
  verortet (20 %). `k/karte.html` mit zwei Ebenen und Zeitregler.
  Nachbesserung (gleicher Tag): Klöster, Täler, Italien und Städte Europas über 15 000 Einw. (12 Länder, `wide_*`)
  nachgeladen (45 529 Einträge); `ea_refine`: bei Namensgleichheit entscheiden die Tagungsorte und die Tabelle
  (Rapperswil SG, Biel BE, Freiburg i. Ü., Brunnen SZ), Stände beim Hauptort (Uri → Altdorf, Unterwalden →
  Sarnen), 2 004 Sachstichworte (Register-Unterpunkte als «Orte») und 178 Länder/Landschaften markiert. Jetzt
  3 682 von 11 763 Ortseinträgen verortet, 62 % der Ortsverweise.
- **Unterpunkte der Ortsregister** (2026-12-01, `superindex.reattach_orphans`): in Bd. 4/1a–e, 5/1 II, 6/2 II hatte
  das Lesemodell oft das Ortslemma über den Unterpunkten verloren («Verhandlungen wegen Genf» als eigener Ort).
  3 281 solche Zeilen hängen wieder unter dem vorangehenden Ortslemma (Bern jetzt mit 117 Unterpunkten);
  `place_like` erkennt ein Ortslemma an der Form (vor dem Komma nur Grosswörter und Ortspartikeln, keine Sachendung)
  und am Ortsverzeichnis. Ortscluster 13 558 → 10 925, verbleibende Sachstichworte 340. Grenzfälle: Sachlemmata
  aus einem Wort («Manifeste», «Klöster») gelten noch als Ort und nehmen dann die folgenden Unterpunkte auf.
  Offen: kleine deutsche Orte (Kolonien in Bd. 6/2), Gebiete als Flächen.
- **Orte** (2026-12-01, Issue #5; `site_map.build_orte`): `k/orte.html` Tabelle der Tagungsorte (Schreibungen am
  selben Punkt zu einem Ort zusammengefasst; 459 Orte, 10 200 Abschiede), sortierbar, mit Zeitraum,
  Jahrzehnt-Sparkline, Art der Versammlung (`art_of`: Tagsatzung, Jahrrechnung, Conferenz, Rechtstag, Vertrag, Tag),
  Schreibungen, Link ins Register und ins Stückverzeichnis; Heatmap der 20 häufigsten Orte × Jahrzehnt; Anteil
  ohne Ort je Band. `k/orte_pruefung.html` alle Schreibungen, unsichere zuerst. Stückverzeichnis: Filter
  «Tagungsort» (`#ort=Baden`).
- **Dokumentenvergleich, erste Stufe** (2026-12-01, Issue #1; `ea_print/piecelinks.py`, `config/piecelinks.toml`):
  für 34 034 Einheiten (Abschiede, Beilagen, Anhang, Herrschafts- und Schirmortsartikel) bis zu 24 verwandte, aus
  Referat-Einbettung (je Einheit skaliert: nächster Nachbar 1, 40. Nachbar 0), Register (IDF-Kosinus), Gesandten,
  Zeit, Tagungsort und expliziten Verweisen (immer gelistet); `out/superindex/piecelinks.jsonl` (823 666 Paare,
  38 317 Verweise). Stückseiten: «Verwandte Abschiede» mit Begründung, Gewichte im Browser umstellbar. Geprüft:
  erster/zweiter Landfriede 1529/1531, Friede 1656; Sammelverweise auf Herrschaftsartikel. Lauf:
  `python -m ea_print.piecelinks` nach `superindex` und `places`, vor `site`. Offen: Verhandlungspunkte als
  eigene Einheit (neuer Einbettungslauf, GPU-Vorrang beachten), Wortlaut-Einbettung,
  ~100 von Hand bewertete Paare für die Gewichte, SSRQ→EA und Missiven.
  Plan dafür: `docs/PLAN_dokumentenvergleich.md`.
- **Ketten** (2026-12-02, Issue #1 zweite Stufe; `ea_print/chains.py`, `[chains]` in `config/piecelinks.toml`):
  Graph der gegenseitigen Top-10-Verknüpfungen mit Score ≥ 0.45, Louvain (Auflösung 6, Gruppen > 80 feiner
  geteilt), lose Glieder entfernt; 1 347 Ketten mit 11 050 Abschieden und Artikeln (5 726 Stückseiten), mindestens
  3 Glieder in 2 Jahrgängen. Name aus den typischen Registereinträgen (häufig in der Kette, selten sonst), bei
  Herrschaftsartikeln aus dem Artikel in der Mitte. Seiten: `k/ketten.html` (sortierbar), `k/kette/<id>.html`
  (Zeitlinie, Glieder nach Jahr), auf den Stückseiten «Kette» mit Zeitlinie und früher/später. Lauf:
  `python -m ea_print.chains` nach `piecelinks`. Nachbesserung (2026-12-02): Ketten werden an Zeitlücken ab 20
  Jahren geteilt, wenn weniger als 2 Verknüpfungen die Lücke überbrücken (Landfriede-Kette jetzt 1524–1564 statt
  1468–1564); Register-Unterpunkte («zu Freiburg», «2) Neue Bündnisse») benennen keine Kette mehr; Ketten aus
  Herrschaftsartikeln tragen den Unterpunkt oder zwei typische Wörter ihrer Texte (gleichnamige Ketten 649 → 73).
  Stand: 1 377 Ketten, 10 783 Glieder.
- **Bd. 5/2 II** erfasst und publiziert: 954 S., Register 8 017 Einträge, 100 % auf Stück.

## 6. Entscheide (Tobias)

1. **ſ in Fraktur** (4.12.2026): als `s` normalisieren, rund-s und lang-s nicht unterscheiden. Ist so umgesetzt (Prompt,
   `ocr.fs_fix`, `norm`); in `pages.db` und `out/split` steht kein ſ mehr.
2. **Code-Repo** (4.12.2026): `thodel/ea_print` wird öffentlich. Vorher geprüft: keine Schlüssel in Dateien und Historie;
   die Server-Anmeldung steht nur noch in `scripts/local.sh` (nicht im Repo, `EA_TEI=user@host`).
3. **Bildquelle** (4.12.2026): höher aufgelöste Scans nur für Problemseiten nachladen. Kandidaten sind die 8 Lesungen mit
   Status `truncated` (PDF-Index ab 0): EA_1 261, EA_4_1b 1494 und 1495, EA_5_1_II 635, EA_5_2_II 633, EA_6_1_I 673,
   EA_6_1_II 589, EA_8 743.
4. ~~**Bd. 5/2, zweiter Teil**~~ erledigt 30.11.: lag als `…1618 bis 1648-1.pdf` vor, Gemini 5,80 $, publiziert.
5. **Daten** (4.12.2026): bleiben im alten Stil, wie im Druck; nicht umgerechnet, Hinweis im Stückverzeichnis.
6. **Meta-Einleitung** (4.12.2026): entfällt, Issue #4 geschlossen.

## 7. Risiken

- **Gesandtenlisten** sind eng gesetzt (Ort, Name, Amt im Fliesssatz); die alte OCR zerfällt dort völlig. Eigene Stichprobe in P2.
- **Seiten, die fertig aussehen, aber abbrechen:** `finish_reason=length`, Wiederholungsschleifen → `truncated`, Retry; Enden lesen.
- **Herrschaftsbände** verweisen in Kurzform auf Abschiede („A. 345, Art. 12“) — der Rückverweis muss auf den Allgemeinen Teil desselben Bandes auflösen, sonst fehlen die Hälfte der Stück-Links.
- **tei-Ressourcen:** 1 CPU, 3,9 GB RAM, `/` bei 82 %. Alles Grosse auf den Share, `pages.db` lokal (SQLite über SMB unzuverlässig).

## Quellenwerk (2026-12-03)

Registereinträge mit Links zum Super-Register des Quellenwerks (https://thodel.github.io/qw_print_pages/g/), Zeile «Quellenwerk»
(`site_register.quellenwerk`, Tabelle `config/qw_links.tsv`): 1723 Links bei 1581 Einträgen (1136 Orte, 359 Sachen, 45 Personen, 32 Familien, 9 Klöster).
Die Tabelle macht `qw_print.link_ea` (thodel/qw_print), die QW-Seite zeigt dieselben Paare in der Gegenrichtung; nach einem neuen
Super-Register dort `scripts/rebuild.sh` laufen lassen und `ea_links.tsv` hierher kopieren.
Website bauen mit `EA_DATA_DIR=$PWD/data/gemini38 .venv/bin/python -m ea_print.site`.

## Prüfung auf erfundenen Text (2026-12-04)

Alle 26 648 Lesungen gegen den Anteil Druckfarbe auf dem Seitenbild gehalten, dazu nach Bemerkungen des Modells gesucht.
Berichtigt in `data/gemini38/pages.db` (vorher: `pages.db.bak-20261204`), PDF-Index ab 0:
- leere Blätter mit durchscheinendem oder abgefärbtem Druck, teils ergänzt → Text entfernt: EA_2 981, EA_3_1 775, EA_4_1b 755, EA_7_1 703;
- leere Blätter mit Bemerkung des Modells → Text entfernt: EA_1 391, EA_4_2_II 489, EA_5_2_II 753, EA_6_1_II 7;
- Bemerkung in einer Tabelle → Satz entfernt: EA_5_1_II 465.
`classify` behandelt eine Bemerkung mit `[BLANK]` am Schluss jetzt als leer. Dunkle Umschläge (EA_3_1 4, EA_5_1_II 4, EA_6_1_I 4, EA_8 4)
haben ebenfalls wenig Farbe, sind aber richtig gelesen. Stücke, Nummern und Register sind unverändert.

## Fehlende Stücke (2026-12-04, Issue #6)

95 Stücke dazu (12 775 → 12 870). Die Nummern der Abschiede sind jetzt in allen Bänden lückenlos, jede Nummer der gedruckten
Verzeichnisse (Bd. 4/2 I bis 6/2 I) hat ihr Stück. Ursachen und Abhilfe:
- **Nummer verlesen oder verdruckt** («43» als 48; im Druck 603 statt 360): `segment.assign_numbers` wägt die ganze Folge eines
  Bandes ab, `no_read` hält die gelesene Zahl fest, die Stückseite nennt sie. Beilagen und Anhang: `config/piece_no_fix.tsv`.
- **Nummer mitten in einer Überschrift**, nach «Man sehe auch im Abschnitte …» (vor allem Bd. 7/1): die Überschrift wird geteilt.
- **Seiten im Scan vertauscht oder doppelt** (Bd. 2, 3/1, 4/1a, 4/1d, 4/1e, 5/1 I, 6/1 I, 6/2 II, 7/1): `config/page_order.tsv`,
  gefunden über die Seitenzahlen der Kopfzeilen; `inventory.reading_order` gilt für das TEI. Verschobene Lesezeichen in Bd. 4/1e
  (S. 856–903) berichtigt.
- **18 Seiten fehlen im ULB-Scan** (Bd. 3/1 S. 65–72, 4/1e S. 904–905, 6/1 I S. 729–736): nach dem Exemplar der BSB mit qwen
  gelesen, `config/page_insert.tsv`; Seitenindex 9000 + Druckseite, in `pages.db` mit Variante `ext`. Zuerst mit qwen gelesen,
  am 5.12.2026 mit gemini-3.8-flash neu (Tobias; 0,10 $): «Kosten» statt «Rosten», «Nidwalden» statt «Midwaden», alte Schreibung
  erhalten.
- **31 Jahre berichtigt** (`config/date_fix.tsv`): 25-mal verlesen (fette 3 als 5), 6-mal Druckfehler («1475» statt 1547), alle durch
  die Kopfzeile bestätigt, viele auch durch den Wochentag.
- **24 weitere Jahre in EA 1 berichtigt** (2026-12-17, jetzt 55): Nr. 50 (1331) und im Anhang Nr. 41–45 (1293), 121–123 (1322),
  124–125 (1323), 148 (1331), 149–150 (1332), 154–155 (1334), 156–158 (1335), 203–207 (1343). Alle verlesen (fette 3 als 5), am Scan
  geprüft, sechs auch am Wochentag. Gefunden über die Zeitfolge: kein Stück mit Nummer in EA 1 fällt mehr heraus. Im Anhang steht
  das Jahr am Anfang des Texts; `segment` berichtigt es jetzt auch dort.
- **Verwandte Stücke und Ketten sind jetzt reproduzierbar.** Bei Gleichstand entschied bisher die Reihenfolge einer Python-Menge, die
  bei jedem Lauf wechselt (rund 2400 andere Listen bei gleichen Daten). Jetzt geht das zeitlich nähere Stück vor, dann die Kennung.
  `python -m ea_print.embed meta` führt Jahr und Titel neben den Vektoren nach Korrekturen nach, ohne neu einzubetten.

Danach neu gebaut: Super-Register, Orte, Verweise, Auswertung, Einbettungen (185 neue Texte), Ähnlichkeitskarte, Verknüpfungen, Ketten
(1 384, neue Kennungen), Website.

**Titel in den Herrschaftsteilen** (2026-12-17, `ea_print/titel.py`): Viele Zwischentitel sind als Zeile des Lauftexts gelesen
(«p. Unterganggericht der Vogtei Eggen.»), die Stufen (1. · A. · a. · α.) ergeben sich aus der Folge aller Zeichen einer Herrschaft
(Strahlsuche, verträgt fehlende und verlesene Zeichen). `topic` ist die oberste Stufe, `sub` die unteren, mit « · » verbunden;
`orte` hält «[Acht Orte: Art. 26–59 …]» des Titels beim ersten Artikel. Fehlt ein Titel im Text, gilt das gedruckte
Inhaltsverzeichnis. Abgleich mit den Verzeichnissen (20 082 prüfbare Artikel): 13 statt 2 322 unter einem falschen Titel.

**Beilagen und Anhang** (2026-12-06, Issue #11): Artikel von Verträgen und Mandaten («4.», «26. / 26.» ohne Titel) eröffnen kein
Stück mehr, ausser es folgt ein Datum (die kurzen Anhangstücke von Bd. 1). Restfälle in `config/piece_no_fix.tsv` (Nummer 0).
Bd. 7/1 hat jetzt die 10 Beilagen des gedruckten Verzeichnisses (vorher 37), der Anhang von Bd. 5/2 II 9 Stücke (vorher 16, die
Stücke 7–9 steckten in «Anhang 35»). Alle anderen Bände unverändert.

## Register: beschädigte Zeilen und Sachwörter als Orte (2026-12-07, Issues #7, #8)

`superindex.repair_lines` vor `reattach_orphans`:
- **ſ als f** in Lemma und Oberbegriff (`fix_long_s`): ein Wort wird zu s, wenn diese Schreibung im edierten Text mindestens
  fünfmal häufiger ist («Befondere Verhältniffe» → «Besondere Verhältnisse»; «Waffen», «Pfaffen» bleiben). 151 Zeilen.
- **Verwaiste Unterpunkte der Sachregister** (Zeile beginnt klein: «zu Freiburg», «als Vermittler oder Schiedort», auch
  getrennte Wörter wie «läumdungen»): unter das Lemma der Zeile davor, wie im Druck. 3 288 Zeilen; kleingeschriebene Sachen
  2 079 → 158.
- **Zeilen aus Seitenzahlen** («107(2). 108. 109», «171*»): die Verweise gehen an die Zeile davor. 11 Zeilen.
- **Sachwörter im Ortsregister** (`config/register_not_place.tsv`, 270 Zeilen, von Hand aus den nicht verorteten
  Ortsköpfen ausgewählt, Gebiete, Flüsse und Seen ausgenommen): gelten nicht mehr als Ortslemma, sondern als Unterpunkt des
  Ortes davor («Manifeste», «Neugläubige Prediger», «Zuzug von Lausanne»). Ortscluster 10 925 → 10 697.
Zwei Quellenwerk-Links (Muri, Einsiedeln) auf die neuen Kennungen umgestellt (`config/qw_links.tsv`; qw_print muss
`ea_links.tsv` nachziehen). Rest: Personennamen mit f (nicht entscheidbar ohne Normdaten), Lesefehler wie «Desterreich».

**Ketten mit gleichem Namen** (2026-12-07, Issue #10; `chains.same_names`): Ketten derselben Rubrik mit einem bestimmten Namen
(Unterpunkt oder typische Wörter) sind ein Gegenstand, den eine Pause getrennt hatte, und werden zusammengeführt (26); die übrigen
bekommen ein eigenes Wort aus ihren Texten oder ihre Jahre (35). Wörter jeder Rechnung («Michaelis», «Abnahme») und die Stände nennen
keine Kette mehr, ein Jahr als Rubrik («…, 1792») fällt weg. Gleichnamige Ketten 73 → 0. Die Kennung kommt jetzt aus dem zentralen
Stück (`k-` + 8 Zeichen) statt aus der Reihenfolge und bleibt über einen Neubau gleich, solange das zentrale Stück dasselbe ist.
Stand: 1 342 Ketten.

## Karte: Registerorte und Gemeine Herrschaften (2026-12-09, Issue #9)

- **Weiler blockieren keine Gemeinde mehr** (`places.resolve`): ein Weiler oder eine Flur gleichen Namens zählt nicht als
  Konkurrent einer Gemeinde oder Stadt (Pfyn TG, Maienfeld, Wartau waren deshalb ohne Punkt).
- **Kleine Orte jenseits der Grenze**: Ortsteile (Q253019) und Dörfer in Deutschland (Q116457956) im Grenzraum ins
  Ortsverzeichnis (49 895 Einträge, vorher 45 529). Die Abfrage für Frankreich bricht am öffentlichen Endpunkt gelegentlich ab;
  dann einzeln wiederholen (`places._sparql("border_Q142", …)`), sonst fehlen die französischen Grenzorte.
- **Weitere Sachwörter** in `config/register_not_place.tsv` («Volksanfragen», «Wachtanstalten» …), Zeilen «Vgl. …» und
  Abschnittstitel «IV. …» gelten nicht als Ortslemma.
- Verortet sind jetzt **60 % der Ortsverweise** (ohne Sachstichworte; vorher 53 %); 3 748 Ortseinträge mit Punkt.
- **Gemeine Herrschaften als Flächen** (`ea_print/areas.py`, `config/areas.tsv`): 14 Herrschaften, gezeichnet mit den heutigen
  Bezirken, die ihren Kern decken (Umrisse aus OpenStreetMap über Nominatim, vereinfacht, Cache `data/osm_areas/`), mit
  regierenden Orten, Zeitraum und Links ins Register; auf der Karte als Näherung bezeichnet, nicht als historische Grenze.
  Grandson und Schwarzenburg nur mit der heutigen Gemeinde als Kern.
- **Länder, Landschaften und Gewässer** stehen als Liste unter der Karte.
Offen: rund 32 000 Ortsverweise ohne Punkt, darunter weitere Sachwörter und mehrdeutige Namen (Marbach, Thal, Kappel).

## Rest der Prüfliste (2026-12-09, Issue #11)

- **Verzeichnisse der Tagsatzungen** (`site_sections`): Zeilen ohne Punkt nach der Nummer («33 | …»), ohne Datum
  («? | Bellenz», «In der Fasten») und mit «oder» im Datum werden gelesen; eine Nummer, die zwischen ihren Nachbarn aus der
  Folge fällt («961» zwischen 690 und 692), gilt als die fehlende; Ortsvergleich über alle Wörter («An d. Sense» = «An der
  Sense», «Wattwyl u. Lichtensteig» = «Lichtensteig und Wattwyl»). Ergebnis: in Bd. 4/2 I bis 6/2 I hat jede Nummer des
  Verzeichnisses ihr Stück und umgekehrt, Orte ohne Abweichung.
- **Daten am Bild geprüft** (`config/list_checked.tsv`): 13 Abweichungen stehen so im Druck (Verzeichnis und Stück widersprechen
  sich, einmal «31. November» im Stück), eine ist im Bild nicht sicher (Bd. 5/2 I Nr. 922); die Seite «Verzeichnisse» vermerkt das.
- **Lesefehler im Kopf** berichtigt (`config/heading_fix.tsv`): Bd. 4/2 I Nr. 105 «Lugnis» → Lauis, Bd. 5/2 I Nr. 370 «3. und 9.» →
  8. und 9. September 1625.
- **Anhang Bd. 6/1 II und 6/2 II**: in römische Abschnitte gegliedert, jeder mit eigenen Akten ab 1. Die Abschnitte sind jetzt die
  Stücke (6/1 II: I.–XIX., vorher Akten 15–42 eines einzigen Abschnitts; 6/2 II: Erster Anhang I.–XXIII.), die Akten bleiben im Text.
  Nur für diese zwei Bände (`segment.ROMAN_ANHANG`); anderswo sind römische Zahlen Unterüberschriften.


## Rückverweise aus den SSRQ (17.12.2026)

- `ea_print/ssrq_zitate.py` liest die Zitate der Abschiede auf den SSRQ-Stückseiten (mehrere Stellen hinter einer Sigle, Seite,
  Nummer, Buchstabe, Artikel, Beilage) und sucht das Stück. Sicher ist ein Stück nur, wenn sich Angaben gegenseitig stützen oder nur
  ein Stück in Frage kommt; sonst bleibt es bei der Seite, beim Band oder bei «unklar».
- `python -m ea_print.verweise` braucht die SSRQ-Seiten (`EA_SSRQ_PAGES`) und schreibt `out/verweise/rueckverweise.json`.
- Auf der Stückseite steht am Schluss ein gestrichelt umrandeter Block «Nachträglicher Hinweis – nicht Teil der gedruckten Abschiede»;
  Artikel und Buchstaben, die zitiert werden, tragen eine Marke «↩ SSRQ», die dorthin führt.
- Zwei SSRQ-Bände (Sargans, SG II/2/1) zitieren die Nummer ohne «Nr.»: `NUMBERED`.
- Bei einem Bereich («Art. 87–97») steht der Rückverweis beim ersten Artikel.

## Zeitschriften auf e-periodica (2026-12-17)

- **e-periodica → Abschiede** (`ea_print.eperiodica`): 70 484 Beiträge über den MCP durchsucht, 8 686 mit Stichwort gelesen, Zitatstellen in
  `data/eperiodica/` (nicht im Repo: Texte urheberrechtlich geschützt). Gelesen und aufgelöst mit `ea_print.ssrq_zitate`, dem Leser der
  SSRQ-Rückverweise; hinzu kommen französische Formen, Hochzahlen, Seitenreihen, Datum neben dem Zitat, Erscheinungsjahr des Bandes
  (Aufsätze vor 1874 meinen für Bd. 1 die Auflage von 1839).
  Ergebnis: 13 660 Zitate in 876 Aufsätzen, 6 552 auf das Stück, 6 201 auf die Seite, 346 nur Band, 561 unklar; 2 765 Stücke.
  Probe an 80 Zitaten mit unmittelbar folgendem Datum (nicht zur Auflösung benutzt): 74 auf den Tag, 77 innert 30 Tagen.
- **Abschiede → Zeitschriften**: 188 Angaben im Apparat (Geschichtsfreund, Archiv, Anzeiger, Argovia), 184 einem Aufsatz zugeordnet;
  am Volltext geprüft, sechs Fälle von Hand (`config/zeitschriften_fix.tsv`).
- **Seiten**: Abschnitt «In Zeitschriften» auf 7 805 Stückseiten, Übersicht `s/zeitschriften.html`. Nur Bibliographie und Zitat, kein Text.
- **Normdaten**: HLS-Artikel ohne Vornamen passten zu jeder Person des Namens, Lebensdaten wurden nur gegen den Band geprüft. Jetzt auch gegen
  die Jahre der Stücke; 83 falsche oder unhaltbare Zuweisungen fallen weg, keine neue kommt hinzu.
- **Links zu anderen Sammlungen** geprüft: SSRQ (1 933 Ziele), Quellenwerk (1 019) und die Gegenlinks aus SSRQ, QW und QSG (2 787) ohne tote Ziele.
- Offen: rund 40 Zitate nennen einen Buchstaben, den unsere Gliederung des Stücks nicht kennt (Hinweis auf übersehene Buchstaben).

Lauf: `eperiodica fetch` auf tei → `data/eperiodica/` → `superindex` → `python -m ea_print.eperiodica` → `site`.
