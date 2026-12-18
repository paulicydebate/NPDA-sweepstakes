# NPDA Season Sweepstakes

Calculates National Parliamentary Debate Association season sweepstakes standings (overall, plus
Open, Junior and Novice divisions) from round-by-round tournament results, following **NPDA Bylaws
Article III** (November 2024). It produces a static web page the NPDA can host as-is or embed.

Results are unofficial until the Executive Secretary confirms them.

## How it works

```
NPTE-Rankings scrapers ─► data/<season>/matchups.csv ─► build.py ─► site/data/standings-<season>.json ─► site/index.html
                                                           ▲
                                                       config/
```

1. **Data.** `data/<season>/matchups.csv` has one row per debate, bye or walkover for every parli
   division. It is produced by the Tabroom / FTN / SpeechWire scrapers in
   [paulicydebate/NPTE-Rankings](https://github.com/paulicydebate/NPTE-Rankings)
   (`tools/h2h/npda_divisions.py`) and copied here with `scripts/fetch_data.py`.
2. **Rules.** `npda/engine.py` applies Article III. Every point where the bylaws are silent is a
   setting in `config/settings.json`. The current choices are listed in
   [docs/DECISIONS.md](docs/DECISIONS.md), and the bylaw text is in [docs/BYLAWS.md](docs/BYLAWS.md).
3. **Output.** `build.py` writes `site/data/standings-<season>.json`. `site/` is a self-contained
   static page (no build step and no dependencies) that shows standings, per-school breakdowns,
   every tournament's team-by-team points, and the rules used.

## Scoring summary (Bylaws Art. III)

| Rule | Bylaw |
|---|---|
| Prelim points = share of prelims won × 5, to two decimals | III.B.1 |
| 2 points per win in elim rounds that meet III.L; elim byes and same-school meetings count as wins | III.B.1, III.G, III.I |
| An elim round earns points once it has ≤ half the field (III.M) with all teams ≥ .500, or all teams > .500; every later round does too | III.L, III.M |
| Each counted team gets at least 1 point | III.B.2 |
| A division counts only with 6+ teams from 3+ schools competing in 4+ prelims | III.J |
| A school's 4 best teams per tournament; its 4 best tournaments per season | III.F, III.C |
| Hybrid teams split points 50/50 | III.E |
| Overall ties: 5 / 3 / 1 for 1st / 2nd / 3rd at counted tournaments; division ties: tournaments won | III.D, III.N.2.c |

## Updating after a tournament

```bash
python3 scripts/fetch_data.py --season 2026-2027
```

```bash
python3 build.py --season 2026-2027
```

Then commit and push. The GitHub Actions workflow runs the tests, rebuilds every season and
publishes `site/` to GitHub Pages.

Things an admin edits by hand, all in `config/`:

| File | Purpose |
|---|---|
| `tournaments.csv` | Every tournament in the season, its dates, and whether it is **sanctioned** (`yes`/`no`). Tournaments in the data but missing here earn no points. |
| `ineligible_schools.csv` | Schools that cannot receive points (I.C training documentation, VIII.C.4 sanctions, disqualifications): either for one named tournament, or for every tournament in a date range. |
| `name_merges.csv` | Debater name spellings that are the same person. |
| `school_merges.csv` | School name spellings that are the same school. |
| `forfeits.csv` | Prelim forfeits missing from the results data. |
| `adjustments.csv` | One-off corrections (elim points and/or place) with a written reason, shown on the page. |
| `settings.json` | The interpretation choices in docs/DECISIONS.md. |

## Viewing locally

```bash
python3 build.py && cd site && python3 -m http.server 8000
```

Open http://localhost:8000.

## Tests

```bash
python3 -m pytest -q tests
```

The tests check the rules against the bylaws' own worked examples: the 37-team and 30-team III.L
examples, the III.N.2.b School A example, rounding and the 1-point minimum. They also run the full
current season and check that it builds without warnings.

## Embedding on the NPDA website

Copy the contents of `site/` to any web host, or point an `<iframe>` at the GitHub Pages URL.
The page needs only `index.html`, `app.js`, `style.css` and `data/`.
