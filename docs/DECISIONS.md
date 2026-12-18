# NPDA season sweepstakes: scoring decisions (2026-27)

These settle the points the Bylaws (Nov 2024) leave open. Decided by Paul on 2026-12-02.
Each one is a setting in `config/settings.json` or a row in `config/` so it can be changed if the Executive
Secretary rules otherwise.

| # | Question | Decision | Bylaw |
|---|---|---|---|
| 1 | Prelim bye in the prelim % | Counts as a win | III.B.1 (silent) |
| 2 | "Two decimal points" | Round half up to 2 decimals | III.B.1 |
| 3 | One-point minimum | Every counted team below 1.00 is raised to 1.00 | III.B.2 |
| 4 | FTN double win (Griffin Novice R3) | A win for both teams | (silent) |
| 5 | "Four best teams" for the overall award | 4 best across all divisions combined; division awards use the 4 best per division | III.F, III.N.2 |
| 6 | Hybrid teams | Take one of the four counted slots at each school, with half the points | III.E, VI.B |
| 7 | Griffin Bronze/Gold format | Bronze and Gold are elim rounds and §L applies normally; all Gold winners tie for 1st for tiebreaks | III.L, III.D |
| 8 | Paul Winters Open forfeits (3 rounds) | Count as prelim losses | (silent) |
| 9 | GGO (3 prelims) | Excluded: both divisions earn 0 points | III.J |
| 10 | Bernacchi Novice final (not posted on FTN) | A Diablo Valley College closeout: Ian Flores & Suren Paterson are champion and get the 2 points for the final; Mateo Galarce & Jake Hammer are finalist (Paul, 2026-12-18) | III.G |
| 11 | 3-person and 1-person (maverick) teams | Count as teams | V.D.2 |
| 12 | Name merges | `JJ Somsuk` = `Jj Somsuk`; `Acacia Lujan` = `Acacia Lujon` | - |
| 13 | Nationals | Not part of season sweepstakes (separate award) | II, X |
| 14 | Sanctioned tournaments | All 9 assumed sanctioned for now; each has an on/off switch | V |
| 17 | UC Santa Barbara at PSCFA Fall Champs 2026 (all Open teams forfeited every prelim) | Disqualified: no points from that tournament; opponents keep their forfeit wins (decided 2026-12-18) | - |
| 15 | Training documentation and clearance sanctions | Admin-editable list of ineligible schools and dates, empty by default | I.C, VIII.C.4 |

## Where each decision lives

| Decision | File |
|---|---|
| 1-5 | `config/settings.json` (`prelim_bye`, `prelim_rounding`, `one_point_floor`, `double_win`, `overall_best_teams_scope`) |
| 7 | built into the engine: §L is applied to every elim round, and all winners of a multi-debate final round tie for 1st |
| 6 | `config/settings.json` (`hybrid_share`); hybrids are detected from a `School A / School B` school field |
| 8 | `config/forfeits.csv` (and `forfeit` in settings) |
| 9 | applied automatically by the III.J check (`min_prelims` etc. in settings) |
| 10 | `config/adjustments.csv` |
| 12 | `config/name_merges.csv` |
| 14 | `config/tournaments.csv` (`sanctioned` column) |
| 15, 17 | `config/ineligible_schools.csv` |

## Not covered by a decision yet

- Place credit at Griffin for losers of the parallel Gold debates: currently 2nd place (3 tiebreak points each). Bronze-round losers get no place.
