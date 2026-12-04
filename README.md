# ea_print

Neulesung der *Amtlichen Sammlung der ältern Eidgenössischen Abschiede* (EA, 23 PDFs, 25 916 Seiten Fraktur)
mit gemini-3.8-flash (Lücken mit qwen3.8-27b auf GPUStack), TEI je Band, Trennung von Stückbeschreibung/Metadaten (Nr., Ort, Datum, Archive,
Gesandte) und Text (Bearbeiterreferat, Quellenwortlaut, Apparat), Super-Register, Verknüpfung mit SSRQ, HLS,
Königsfelden, Wikidata. Fork von [ssrq_print](https://github.com/thodel/ssrq_print).

Website: https://thodel.github.io/ea_print_pages/ · Plan: [docs/PLAN.md](docs/PLAN.md),
[Dokumentenvergleich](docs/PLAN_dokumentenvergleich.md)

| Modul | macht |
|---|---|
| `inventory` | `config/volumes.tsv` und `config/structure/<vol>.json` aus den PDF-Lesezeichen (Teile, Abschnitte, Druckseiten) |
| `ocr` | Seiten-OCR in SQLite; `trial` vergleicht Bildvarianten (native / ×2 / ext) |
| `ia_images` | BSB-Scans von archive.org (IIIF) als höher aufgelöste Bildquelle, Seitenversatz je Band |

Die EA (1839–1886) sind gemeinfrei. Code MIT, erzeugte Daten CC0.
