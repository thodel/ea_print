# ea_print

Neulesung der *Amtlichen Sammlung der ältern Eidgenössischen Abschiede* (EA, 23 PDFs, 25 916 Seiten Fraktur)
mit gemini-3.8-flash (Lücken mit qwen3.8-27b auf GPUStack), TEI je Band, Trennung von Stückbeschreibung/Metadaten (Nr., Ort, Datum, Archive,
Gesandte) und Text (Bearbeiterreferat, Quellenwortlaut, Apparat), Super-Register, Verknüpfung mit SSRQ, HLS,
Königsfelden, Wikidata. Fork von [ssrq_print](https://github.com/thodel/ssrq_print).

Website: https://thodel.github.io/ea_print_pages/ · Plan: [docs/PLAN.md](docs/PLAN.md),
[Dokumentenvergleich](docs/PLAN_dokumentenvergleich.md)

## Ablauf

`scripts/run_downstream.sh` baut alles nach dem Lesen der Seiten, in dieser Reihenfolge:

| Schritt | Modul | macht |
|---|---|---|
| 0 | `inventory` | `config/volumes.tsv`, `config/structure/<vol>.json` aus den PDF-Lesezeichen (Teile, Abschnitte, Druckseiten); Seitenfolge nach `config/page_order.tsv`, nachgetragene Seiten nach `config/page_insert.tsv` |
| 1 | `ocr` | Seiten-OCR in SQLite (`data/gemini38/pages.db`; qwen auf tei als Ergänzung); `norm` bereinigt die Lesungen |
| 2 | `tei` | TEI je Band in Lesefolge (`out/tei`) |
| 3 | `segment` | Stücke, Stückbeschreibung und Text, Herrschaftsartikel, Sammelverweise (`out/split`); Nummernfolge, `config/piece_no_fix.tsv`, `config/date_fix.tsv` |
| 4 | `register` | gedruckte Register gliedern (gpt-oss auf tei, `scripts/run_register.sh`) |
| 5 | `superindex` | Super-Register aller Bände und Gesandtenregister (`out/superindex`); `authority`, `wikidata`, `edition1839` liefern Normdaten und die 1. Auflage |
| 6 | `places`, `areas` | Orte und Tagungsorte verorten (Wikidata, HLS, `config/tagungsorte.tsv`); Gemeine Herrschaften als Flächen (`config/areas.tsv`, Umrisse heutiger Bezirke aus OpenStreetMap) |
| 7 | `verweise`, `analysis` | Verweise in den EA und von den SSRQ-Druckbänden; Daten der Auswertung |
| 8 | `embed`, `embmap` | Einbettungen (qwen3-embedding-4b, auf tei: `scripts/run_embed.sh`) und Ähnlichkeitskarte |
| 9 | `piecelinks`, `chains` | verwandte Abschiede und Ketten (`config/piecelinks.toml`) |
| 10 | `site` | Website nach `../ea_print_pages` (mit `site_register`, `site_map`, `site_search`, `site_sections`, `site_extra`) |

Hilfsmodule: `config` (Pfade), `llm_slots` (GPU-Vorrang anderer Projekte), `ia_images` (BSB-Scans von archive.org), `compare`
(Lesetests). Gebaut wird mit `EA_DATA_DIR=$PWD/data/gemini38`. Die Anmeldung auf tei steht in `scripts/local.sh`
(`EA_TEI=user@host`, nicht im Repo); Schlüssel für GPUStack und Gemini kommen aus der Umgebung.

## Tabellen in `config/`

| Datei | Inhalt |
|---|---|
| `volumes.tsv`, `sources.tsv`, `structure/` | Bände, Dateien, Seitenkarte |
| `page_order.tsv`, `page_insert.tsv` | vertauschte und doppelte Scanseiten; Seiten aus dem BSB-Exemplar |
| `piece_no_fix.tsv`, `date_fix.tsv` | Stücknummern und Jahre, von Hand berichtigt, mit Beleg |
| `fs_fix.tsv` | ſ als f gelesen |
| `register_fixes.tsv`, `register_join.tsv`, `register_same.tsv` | Registerkorrekturen |
| `tagungsorte.tsv` | alte Schreibungen der Tagungsorte |
| `register_not_place.tsv` | Zeilen des Ortsregisters, die keine Orte sind |
| `areas.tsv` | Gemeine Herrschaften und die heutigen Bezirke, die sie annähern |
| `qw_links.tsv` | Verknüpfungen zum Quellenwerk |
| `piecelinks.toml` | Gewichte von Dokumentenvergleich und Ketten |
| `priority.tsv` | Jobs anderer Projekte, denen die EA auf GPUStack weichen |

Die EA (1839–1886) sind gemeinfrei. Code MIT, erzeugte Daten CC0.
