# VR gamification article (IHCAIS 2026)

Materials for the paper *Gamified Virtual Reality Environments in Higher Education: A Mechanics-by-Immersion Matrix and an AI-Assisted Design Framework* (D. Zakharov, Satbayev University).

| File | Content |
|---|---|
| `matrix_ratings.csv` | All 44 cells of the mechanics × VR-type matrix (Table 2): rating (`+` / `±`) and justification. 33 `+`, 11 `±`, no `−`. The ratings are the author's expert judgements and are hypotheses pending the Delphi validation described in Section 7.2 of the paper. |
| `sources.csv` | Cited sources with DOI, URL or ISBN. |
| `content.py` | Full text of the paper (abstract, sections, tables, references). |
| `build.py` | Builds `paper.docx` from the official CEUR one-column Word template (`CEUR-Template-1col.docx`, from the IHCAIS 2026 site). |
| `fig.py` | Draws Figure 1 (`fig1.png`). |

Build: `python fig.py && COMMIT=<hash> python build.py paper.docx` (needs `python-docx`, `matplotlib`, Libertinus fonts; set the template path in `build.py`), then convert to PDF with LibreOffice or Word.
