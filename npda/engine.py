"""NPDA season sweepstakes engine.

Implements NPDA Bylaws Article III (Nov 2024) on round-level results.
Every point where the bylaws are silent is a named setting in
config/settings.json; see docs/DECISIONS.md for the current choices.

Input: one CSV of debates (one row per debate / bye / walkover), with the
columns produced by NPTE-Rankings' tools/h2h/npda_divisions.py.
"""

from __future__ import annotations

import csv
import json
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date
from decimal import ROUND_DOWN, ROUND_HALF_UP, Decimal
from pathlib import Path

D0 = Decimal(0)
PLACE_POINTS = {1: Decimal(5), 2: Decimal(3), 3: Decimal(1)}  # Bylaws III.D
SHARED_FINAL = "shared_final"  # same-school final with no posted winner (III.G)


# --------------------------------------------------------------------------
# Settings and config
# --------------------------------------------------------------------------

DEFAULT_SETTINGS = {
    "prelim_bye": "win",                 # "win" | "exclude"
    "prelim_rounding": "half_up",        # "half_up" | "truncate"
    "one_point_floor": "all_below_one",  # "all_below_one" | "winless_only"
    "double_win": "win_both",            # "win_both" | "none"
    "forfeit": "loss",                   # "loss" | "exclude"
    "overall_best_teams_scope": "across_divisions",  # "across_divisions" | "per_division"
    "teams_counted_per_tournament": 4,   # III.F / III.N.2
    "tournaments_counted": 4,            # III.C / III.N.2.a
    "elim_win_points": 2,                # III.B.1, III.G, III.I
    "prelim_multiplier": 5,              # III.B.1
    "min_teams": 6,                      # III.J
    "min_schools": 3,                    # III.J
    "min_prelims": 4,                    # III.J
    "bye_counts_as_debated_for_field": False,  # III.M ("must debate")
    "hybrid_share": 0.5,                 # III.E
}


def load_settings(path: Path | None) -> dict:
    s = dict(DEFAULT_SETTINGS)
    if path and path.exists():
        s.update({k: v for k, v in json.loads(path.read_text()).items() if not k.startswith("_")})
    return s


def read_csv(path: Path) -> list[dict]:
    if not path.exists():
        return []
    with path.open(newline="", encoding="utf-8") as f:
        return [r for r in csv.DictReader(f) if any((v or "").strip() for v in r.values())]


@dataclass
class Config:
    settings: dict
    tournaments: dict          # name -> row (season, start_date, end_date, sanctioned, notes)
    name_merges: dict          # alias -> canonical
    school_merges: dict        # alias -> canonical
    ineligible: list           # rows: school, start_date, end_date, reason
    forfeits: list             # rows: tournament, division, round, team, reason
    adjustments: list          # rows: tournament, division, team, elim_points, place, reason

    @classmethod
    def load(cls, config_dir: Path) -> "Config":
        return cls(
            settings=load_settings(config_dir / "settings.json"),
            tournaments={r["tournament"]: r for r in read_csv(config_dir / "tournaments.csv")},
            name_merges={r["alias"].strip(): r["canonical"].strip() for r in read_csv(config_dir / "name_merges.csv")},
            school_merges={r["alias"].strip(): r["canonical"].strip() for r in read_csv(config_dir / "school_merges.csv")},
            ineligible=read_csv(config_dir / "ineligible_schools.csv"),
            forfeits=read_csv(config_dir / "forfeits.csv"),
            adjustments=read_csv(config_dir / "adjustments.csv"),
        )


# --------------------------------------------------------------------------
# Pure scoring rules (unit-tested directly against the bylaws' examples)
# --------------------------------------------------------------------------

def round2(x: Decimal, mode: str = "half_up") -> Decimal:
    return x.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP if mode == "half_up" else ROUND_DOWN)


def prelim_points(wins, losses, multiplier=5, mode="half_up") -> Decimal:
    """III.B.1: decimal percentage of prelims won x 5, to two decimals."""
    wins, losses = Decimal(str(wins)), Decimal(str(losses))
    if wins + losses == 0:
        return D0
    return round2(wins / (wins + losses) * Decimal(multiplier), mode)


def apply_floor(points: Decimal, wins, mode="all_below_one") -> Decimal:
    """III.B.2: each counted team receives at least one point."""
    if mode == "all_below_one":
        return max(points, Decimal(1))
    return Decimal(1) if wins == 0 and points < 1 else points


def round_counts(entrant_pcts: list[Decimal], field_size: int) -> bool:
    """III.L: does this elimination round earn sweepstakes points?

    entrant_pcts: prelim win fraction (byes counted as wins) of every team in the round.
    field_size: number of teams counted under III.M.
    """
    if not entrant_pcts:
        return False
    half = Decimal("0.5")
    cond1 = len(entrant_pcts) <= field_size // 2 and all(p >= half for p in entrant_pcts)
    cond2 = all(p > half for p in entrant_pcts)
    return cond1 or cond2


def first_counting_round(rounds: list[tuple[str, list[Decimal]]], field_size: int) -> str | None:
    """III.L: name of the first elim round (in bracket order) that earns points.
    Every later round also earns points."""
    for name, pcts in rounds:
        if round_counts(pcts, field_size):
            return name
    return None


def best_n_sum(values: list[Decimal], n: int) -> tuple[Decimal, list[int]]:
    """Sum of the n largest values; also returns their indexes."""
    order = sorted(range(len(values)), key=lambda i: values[i], reverse=True)[:n]
    return sum((values[i] for i in order), D0), order


# --------------------------------------------------------------------------
# Tournament-level scoring
# --------------------------------------------------------------------------

def team_key(names: str, merges: dict) -> tuple[str, ...]:
    parts = [p.strip() for p in names.split("&") if p.strip()]
    return tuple(sorted(merges.get(p, p) for p in parts))


def team_label(key: tuple[str, ...]) -> str:
    return " & ".join(key)


@dataclass
class Team:
    key: tuple
    schools: tuple = ()
    wins: Decimal = D0          # for III.B.1 (per bye/double-win/forfeit settings)
    losses: Decimal = D0
    l_wins: int = 0             # for III.L (byes always count as wins)
    l_losses: int = 0
    present: int = 0            # prelim rounds competed in (debates + byes)
    debated: int = 0            # prelim rounds actually debated (III.M)
    elim_points: Decimal = D0
    elim_detail: list = field(default_factory=list)
    place: object = None        # 1, 2, 3, SHARED_FINAL or None
    prelim_pts: Decimal = D0
    total: Decimal = D0
    notes: list = field(default_factory=list)

    @property
    def l_pct(self) -> Decimal:
        n = self.l_wins + self.l_losses
        return Decimal(self.l_wins) / Decimal(n) if n else D0


def score_division(rows: list[dict], cfg: Config, tournament: str, division: str) -> dict:
    s = cfg.settings
    merges = cfg.name_merges
    teams: dict[tuple, Team] = {}
    warnings: list[str] = []

    def school_of(raw: str) -> tuple:
        parts = [p.strip() for p in (raw or "").split(" / ") if p.strip()]
        return tuple(cfg.school_merges.get(p, p) for p in parts)

    def get(names: str, school: str) -> Team:
        k = team_key(names, merges)
        t = teams.get(k)
        if t is None:
            t = teams[k] = Team(key=k, schools=school_of(school))
        elif not t.schools and school:
            t.schools = school_of(school)
        return t

    prelims = [r for r in rows if r["round_type"] == "prelim"]
    elims = [r for r in rows if r["round_type"] == "elim"]
    num_prelims = 0
    for r in prelims:
        try:
            num_prelims = max(num_prelims, int(r["round"].lstrip("Rr")))
        except ValueError:
            num_prelims = max(num_prelims, int(r["round_order"]))

    # ---- prelims ---------------------------------------------------------
    for r in prelims:
        st = r["status"]
        a = get(r["aff_debaters"], r["aff_school"])
        b = get(r["neg_debaters"], r["neg_school"]) if r["neg_debaters"] else None
        win = team_key(r["winner"], merges) if r["winner"] else None
        if st == "BYE":
            a.present += 1
            a.l_wins += 1
            if s["prelim_bye"] == "win":
                a.wins += 1
        elif st == "DOUBLE_WIN":
            for t in (a, b):
                t.present += 1
                t.debated += 1
                t.l_wins += 1
                if s["double_win"] == "win_both":
                    t.wins += 1
        elif st in ("CONFIRMED", "WALKOVER"):
            for t in (a, b):
                t.present += 1
                t.debated += 1
                if t.key == win:
                    t.wins += 1
                    t.l_wins += 1
                else:
                    t.losses += 1
                    t.l_losses += 1
            if win not in (a.key, b.key):
                warnings.append(f"{r['round']}: winner '{r['winner']}' matches neither team")
        elif st == "FORFEIT" and b is not None:
            # No debate took place. The team that showed up keeps the win (as the tournament
            # records it); the forfeiting team takes a loss or is left out, per the `forfeit`
            # setting. Neither side counts as having debated the round (III.M).
            if win not in (a.key, b.key):
                warnings.append(f"{r['round']}: forfeit winner '{r['winner']}' matches neither team")
                continue
            w, l = (a, b) if a.key == win else (b, a)
            w.present += 1
            w.wins += 1
            w.l_wins += 1
            l.l_losses += 1
            if s["forfeit"] == "loss":
                l.losses += 1
            l.notes.append(f"{r['round']} forfeit ({'counted as a loss' if s['forfeit'] == 'loss' else 'excluded'})")
        else:
            warnings.append(f"{r['round']}: status {st} not scored")

    for f in cfg.forfeits:
        if f["tournament"] == tournament and f["division"] == division:
            k = team_key(f["team"], merges)
            if k not in teams:
                warnings.append(f"forfeit team not found: {f['team']}")
                continue
            t = teams[k]
            t.l_losses += 1
            if s["forfeit"] == "loss":
                t.losses += 1
            t.notes.append(f"{f['round']} forfeit ({'counted as a loss' if s['forfeit'] == 'loss' else 'excluded'})")

    # ---- III.J eligibility -------------------------------------------------
    competing = [t for t in teams.values() if t.present >= s["min_prelims"]]
    schools = {sc for t in competing for sc in t.schools}
    eligible = len(competing) >= s["min_teams"] and len(schools) >= s["min_schools"]
    reason = None
    if not eligible:
        if num_prelims < s["min_prelims"]:
            reason = f"only {num_prelims} prelims (III.J requires teams competing in at least {s['min_prelims']})"
        else:
            reason = (f"{len(competing)} teams from {len(schools)} schools competed in {s['min_prelims']}+ prelims "
                      f"(III.J requires {s['min_teams']} teams from {s['min_schools']} schools)")

    # ---- III.M field size ---------------------------------------------------
    def debated_for_field(t: Team) -> int:
        return t.present if s["bye_counts_as_debated_for_field"] else t.debated
    field_size = sum(1 for t in teams.values() if debated_for_field(t) * 2 > num_prelims)

    # ---- elims ------------------------------------------------------------
    by_round: dict[str, list[dict]] = defaultdict(list)
    order: dict[str, int] = {}
    for r in elims:
        by_round[r["round"]].append(r)
        order[r["round"]] = int(r["round_order"])
    round_names = sorted(by_round, key=lambda n: order[n])

    def entrants(rs):
        out = []
        for r in rs:
            out.append(get(r["aff_debaters"], r["aff_school"]))
            if r["neg_debaters"]:
                out.append(get(r["neg_debaters"], r["neg_school"]))
        return out

    l_rounds = [(n, [t.l_pct for t in entrants(by_round[n])]) for n in round_names]
    first = first_counting_round(l_rounds, field_size)
    counting = set(round_names[round_names.index(first):]) if first else set()
    ewp = Decimal(s["elim_win_points"])

    for n in round_names:
        for r in by_round[n]:
            st = r["status"]
            a = get(r["aff_debaters"], r["aff_school"])
            b = get(r["neg_debaters"], r["neg_school"]) if r["neg_debaters"] else None
            winners = []
            if st == "DOUBLE_WIN":
                winners = [a, b]
            elif r["winner"]:
                wk = team_key(r["winner"], merges)
                winners = [t for t in (a, b) if t and t.key == wk]
            for w in winners:
                kind = {"BYE": "bye", "WALKOVER": "same-school walkover", "FORFEIT": "forfeit win"}.get(st, "win")
                if n in counting:
                    w.elim_points += ewp
                    w.elim_detail.append(f"{n} {kind} +{ewp}")
                else:
                    w.elim_detail.append(f"{n} {kind} (round below III.L threshold, 0)")

    # ---- places (III.D tie-breakers) -------------------------------------
    # 1st/2nd come only from a round named "Final" (several Final debates = a festival
    # format, whose winners tie for 1st). Semifinal losers are 3rd when there is a single
    # final, or when the posted results stop at semis (final not posted).
    def semis_losers_third():
        for r in by_round.get("Semis", []):
            if r["status"] == "BYE" or not r["neg_debaters"]:
                continue
            wk = team_key(r["winner"], merges)
            for raw, sc in ((r["aff_debaters"], r["aff_school"]), (r["neg_debaters"], r["neg_school"])):
                t = get(raw, sc)
                if t.key != wk and t.place is None:
                    t.place = 3

    if "Final" in by_round:
        final_rows = [r for r in by_round["Final"] if r["status"] != "BYE"]
        for r in final_rows:
            a = get(r["aff_debaters"], r["aff_school"])
            b = get(r["neg_debaters"], r["neg_school"]) if r["neg_debaters"] else None
            wk = team_key(r["winner"], merges) if r["winner"] else None
            for t in (a, b):
                if t is None:
                    continue
                if t.key == wk:
                    t.place = 1
                elif t.place is None:
                    t.place = 2
        if len(final_rows) == 1:
            semis_losers_third()
    elif round_names and round_names[-1] == "Semis":
        semis_losers_third()

    # ---- manual adjustments ----------------------------------------------
    for adj in cfg.adjustments:
        if adj["tournament"] == tournament and adj["division"] == division:
            k = team_key(adj["team"], merges)
            if k not in teams:
                warnings.append(f"adjustment team not found: {adj['team']}")
                continue
            t = teams[k]
            pts = Decimal(adj.get("elim_points") or "0")
            if pts:
                t.elim_points += pts
                t.elim_detail.append(f"adjustment +{pts}")
            if adj.get("place"):
                t.place = adj["place"] if adj["place"] == SHARED_FINAL else int(adj["place"])
            t.notes.append(adj.get("reason", "manual adjustment"))

    # ---- team totals ------------------------------------------------------
    for t in teams.values():
        t.prelim_pts = prelim_points(t.wins, t.losses, s["prelim_multiplier"], s["prelim_rounding"])
        t.total = apply_floor(t.prelim_pts + t.elim_points, t.wins, s["one_point_floor"]) if eligible else D0

    return {
        "tournament": tournament,
        "division": division,
        "eligible": eligible,
        "excluded_reason": reason,
        "num_prelims": num_prelims,
        "num_teams": len(teams),
        "num_schools": len({sc for t in teams.values() for sc in t.schools}),
        "field_size": field_size,
        "elim_rounds": round_names,
        "first_counting_round": first,
        "teams": teams,
        "warnings": warnings,
    }


# --------------------------------------------------------------------------
# Season roll-up
# --------------------------------------------------------------------------

def place_points(place) -> Decimal:
    if place == SHARED_FINAL:
        return (PLACE_POINTS[1] + PLACE_POINTS[2]) / 2
    return PLACE_POINTS.get(place, D0)


def parse_date(s: str) -> date | None:
    return date.fromisoformat(s) if s else None


def school_ineligible(cfg: Config, school: str, start: date | None, tournament: str = "") -> str | None:
    """A row in config/ineligible_schools.csv applies to one tournament if its `tournament`
    column is filled in, otherwise to every tournament starting within its date range."""
    for r in cfg.ineligible:
        if r["school"].strip() != school:
            continue
        only = (r.get("tournament") or "").strip()
        if only:
            if only == tournament:
                return r.get("reason") or "ineligible"
            continue
        a, b = parse_date(r.get("start_date", "")), parse_date(r.get("end_date", ""))
        if start is None or ((a is None or start >= a) and (b is None or start <= b)):
            return r.get("reason") or "ineligible"
    return None


def compute(matchups: list[dict], cfg: Config, season: str) -> dict:
    s = cfg.settings
    share = Decimal(str(s["hybrid_share"]))
    n_teams = int(s["teams_counted_per_tournament"])
    n_tourn = int(s["tournaments_counted"])

    rows_by = defaultdict(list)
    for r in matchups:
        if r["season"] == season:
            rows_by[(r["tournament"], r["division"])].append(r)

    tourn_names = sorted({t for t, _ in rows_by}, key=lambda t: (cfg.tournaments.get(t, {}).get("start_date", "9999"), t))
    tournaments_out, warnings = [], []
    # school -> tournament -> list of (division, team, share_points)
    entries: dict[str, dict[str, list]] = defaultdict(lambda: defaultdict(list))
    division_wins: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))

    for tn in tourn_names:
        meta = cfg.tournaments.get(tn)
        status, t_reason = "counted", None
        if meta is None:
            status, t_reason = "excluded", "not listed in config/tournaments.csv"
        elif meta.get("sanctioned", "").strip().lower() not in ("yes", "y", "true", "1"):
            status, t_reason = "excluded", "not marked as sanctioned in config/tournaments.csv"
        start = parse_date(meta.get("start_date", "")) if meta else None
        divs_out = []
        for div in ("Open", "Junior", "Novice"):
            if (tn, div) not in rows_by:
                continue
            res = score_division(rows_by[(tn, div)], cfg, tn, div)
            warnings += [f"{tn} {div}: {w}" for w in res["warnings"]]
            counted = status == "counted" and res["eligible"]
            team_rows = []
            winners_schools = set()
            for t in sorted(res["teams"].values(), key=lambda t: (-t.total, -(t.prelim_pts + t.elim_points), team_label(t.key))):
                per_school = share if len(t.schools) > 1 else Decimal(1)
                ineligible = {sc: school_ineligible(cfg, sc, start, tn) for sc in t.schools}
                if counted:
                    for sc in t.schools:
                        if ineligible[sc]:
                            continue
                        entries[sc][tn].append((div, team_label(t.key), t.total * per_school, place_points(t.place) * per_school))
                if t.place in (1, SHARED_FINAL):
                    winners_schools.update(t.schools)
                team_rows.append({
                    "team": team_label(t.key),
                    "schools": list(t.schools),
                    "hybrid": len(t.schools) > 1,
                    "prelim_record": f"{rec(t.wins)}-{rec(t.losses)}",
                    "prelim_points": fmt(t.prelim_pts),
                    "elim_points": fmt(t.elim_points),
                    "elim_detail": t.elim_detail,
                    "total": fmt(t.total),
                    "place": t.place,
                    "notes": t.notes + [f"{sc}: {why}" for sc, why in ineligible.items() if why],
                })
            if counted:
                for sc in winners_schools:
                    if not school_ineligible(cfg, sc, start, tn):
                        division_wins[div][sc] += 1
            divs_out.append({
                "division": div,
                "counted": counted,
                "excluded_reason": res["excluded_reason"] if status == "counted" else t_reason,
                "num_prelims": res["num_prelims"],
                "num_teams": res["num_teams"],
                "num_schools": res["num_schools"],
                "field_size": res["field_size"],
                "elim_rounds": res["elim_rounds"],
                "first_counting_round": res["first_counting_round"],
                "teams": team_rows,
            })
        tournaments_out.append({
            "tournament": tn,
            "start_date": meta.get("start_date") if meta else None,
            "end_date": meta.get("end_date") if meta else None,
            "status": status,
            "excluded_reason": t_reason,
            "notes": meta.get("notes", "") if meta else "",
            "divisions": divs_out,
        })

    def standings(division: str | None) -> list[dict]:
        out = []
        for school, by_t in entries.items():
            per_t = []
            for tn, lst in by_t.items():
                lst = [e for e in lst if division is None or e[0] == division]
                if not lst:
                    continue
                if division is None and s["overall_best_teams_scope"] == "per_division":
                    total, chosen = D0, []
                    for d in ("Open", "Junior", "Novice"):
                        sub = [e for e in lst if e[0] == d]
                        sm, idx = best_n_sum([e[2] for e in sub], n_teams)
                        total += sm
                        chosen += [sub[i] for i in idx]
                else:
                    total, idx = best_n_sum([e[2] for e in lst], n_teams)
                    chosen = [lst[i] for i in idx]
                per_t.append({
                    "tournament": tn,
                    "points": total,
                    "tiebreak": sum((e[3] for e in lst), D0),
                    "teams": [{"division": e[0], "team": e[1], "points": fmt(e[2]), "counted": e in chosen}
                              for e in sorted(lst, key=lambda e: -e[2])],
                })
            if not per_t:
                continue
            season_total, idx = best_n_sum([p["points"] for p in per_t], n_tourn)
            for i, p in enumerate(per_t):
                p["counted"] = i in idx
            tb = (sum((per_t[i]["tiebreak"] for i in idx), D0) if division is None
                  else Decimal(division_wins[division].get(school, 0)))
            per_t.sort(key=lambda p: (not p["counted"], -p["points"]))
            out.append({
                "school": school,
                "total": season_total,
                "tiebreak": tb,
                "tournaments_attended": len(per_t),
                "tournaments": [{**p, "points": fmt(p["points"]), "tiebreak": fmt(p["tiebreak"])} for p in per_t],
            })
        out.sort(key=lambda r: (-r["total"], -r["tiebreak"], r["school"]))
        prev, rank = None, 0
        for i, r in enumerate(out, 1):
            if (r["total"], r["tiebreak"]) != prev:
                rank, prev = i, (r["total"], r["tiebreak"])
            r["rank"] = rank
            r["total"], r["tiebreak"] = fmt(r["total"]), fmt(r["tiebreak"])
        return out

    return {
        "season": season,
        "settings": s,
        "tiebreak_rules": {
            "overall": "III.D: 5 / 3 / 1 points for 1st / 2nd / 3rd places at the school's counted tournaments",
            "division": "III.N.2.c: number of tournaments won in that division",
        },
        "standings": {
            "overall": standings(None),
            "Open": standings("Open"),
            "Junior": standings("Junior"),
            "Novice": standings("Novice"),
        },
        "tournaments": tournaments_out,
        "warnings": warnings,
    }


def fmt(x) -> float:
    return float(Decimal(x).quantize(Decimal("0.01")))


def rec(x) -> str:
    x = Decimal(x)
    return str(int(x)) if x == x.to_integral_value() else str(x)
