"""Tests built from the NPDA Bylaws' own wording and examples (Art. III)."""

import sys
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from npda.engine import (  # noqa: E402
    DEFAULT_SETTINGS, Config, apply_floor, best_n_sum, compute, first_counting_round,
    prelim_points, read_csv, round_counts, score_division, team_key,
)

D = Decimal


def pct(w, l):
    return D(w) / D(w + l)


# ---- III.B.1 prelim points --------------------------------------------------

def test_prelim_points_two_decimals_half_up():
    assert prelim_points(4, 2) == D("3.33")     # 0.6667 x 5
    assert prelim_points(5, 1) == D("4.17")     # 0.8333 x 5, rounds up
    assert prelim_points(1, 7) == D("0.63")     # 0.625 rounds half up
    assert prelim_points(6, 0) == D("5.00")
    assert prelim_points(0, 0) == D("0")


def test_prelim_points_truncate_setting():
    assert prelim_points(5, 1, mode="truncate") == D("4.16")
    assert prelim_points(1, 7, mode="truncate") == D("0.62")


# ---- III.B.2 one-point minimum ---------------------------------------------

def test_one_point_floor():
    assert apply_floor(D("0.00"), 0) == D(1)
    assert apply_floor(D("0.83"), 1) == D(1)
    assert apply_floor(D("0.83"), 1, mode="winless_only") == D("0.83")
    assert apply_floor(D("3.33"), 4) == D("3.33")


# ---- III.L elimination rounds that earn points -------------------------------

def test_L1_example_37_teams():
    # "For a division with 37 teams competing, points would be counted for the first
    #  elimination round with 18 or fewer teams who each have 3-3 or better records."
    assert round_counts([pct(3, 3)] * 18, 37)
    assert not round_counts([pct(3, 3)] * 19, 37)             # 19 > 37 // 2
    assert not round_counts([pct(3, 3)] * 17 + [pct(2, 4)], 37)  # one team below .500


def test_L2_example_30_teams():
    # "For a division with 30 teams competing with 16 3-2 and better teams, points would be
    #  counted for the first elimination round with 16 or less of the 3-2 teams."
    assert round_counts([pct(3, 2)] * 16, 30)       # 16 > 15 but all have winning records
    assert not round_counts([pct(3, 2)] * 15 + [pct(2, 3)], 30)


def test_first_counting_round_and_later_rounds():
    rounds = [
        ("Double Octos", [pct(3, 2)] * 20 + [pct(2, 3)] * 12),
        ("Octos", [pct(3, 2)] * 16),
        ("Quarters", [pct(3, 2)] * 8),
    ]
    assert first_counting_round(rounds, 40) == "Octos"


def test_byes_count_toward_L_records():
    # A 2-2 team with a bye is 3-2 "including byes" for III.L.
    assert round_counts([pct(3, 2)] * 16, 30)


# ---- III.F / III.C best four ------------------------------------------------

def test_best_four():
    total, idx = best_n_sum([D(10), D(6), D(4), D(4), D(2)], 4)
    assert total == D(24)
    assert sorted(idx) == [0, 1, 2, 3]


# ---- III.N.2.b division example ----------------------------------------------

def _row(tourn, div, rnd, order, rtype, a, a_school, b, b_school, winner, status="CONFIRMED"):
    return {"season": "T", "tournament": tourn, "division": div, "round": rnd, "round_order": str(order),
            "round_type": rtype, "aff_debaters": a, "aff_school": a_school, "neg_debaters": b,
            "neg_school": b_school, "winner": winner, "status": status}


def _cfg(**overrides):
    s = dict(DEFAULT_SETTINGS, **overrides)
    return Config(settings=s, tournaments={}, name_merges={}, school_merges={}, ineligible=[],
                  forfeits=[], adjustments=[])


def test_N2b_division_totals():
    # School A: T1 Novice (10, 6, 4), Open (4); T2 Novice (10, 8), Junior (4), Open (6)
    # -> Novice 38, Junior 4, Open 10.
    novice = best_n_sum([D(10), D(6), D(4)], 4)[0] + best_n_sum([D(10), D(8)], 4)[0]
    junior = best_n_sum([D(4)], 4)[0]
    open_ = best_n_sum([D(4)], 4)[0] + best_n_sum([D(6)], 4)[0]
    assert (novice, junior, open_) == (D(38), D(4), D(10))


# ---- III.J division threshold and III.G / III.I via score_division -----------

def _small_division(num_prelims, n_teams=6, n_schools=3):
    rows = []
    teams = [(f"A{i} & B{i}", f"School {i % n_schools}") for i in range(n_teams)]
    for r in range(1, num_prelims + 1):
        order = teams[r:] + teams[:r]  # rotate so pairings change each round
        for a, b in zip(order[0::2], order[1::2]):
            rows.append(_row("X", "Open", f"R{r}", r, "prelim", a[0], a[1], b[0], b[1], a[0]))
    return rows


def test_J_requires_four_prelims():
    res = score_division(_small_division(3), _cfg(), "X", "Open")
    assert not res["eligible"]
    assert "3 prelims" in res["excluded_reason"]
    res = score_division(_small_division(4), _cfg(), "X", "Open")
    assert res["eligible"]


def test_J_requires_three_schools():
    res = score_division(_small_division(4, n_schools=2), _cfg(), "X", "Open")
    assert not res["eligible"]


def test_elim_bye_and_same_school_walkover_earn_two():
    rows = _small_division(4, n_teams=8, n_schools=4)
    rows += [
        _row("X", "Open", "Semis", 104, "elim", "A0 & B0", "School 0", "", "", "A0 & B0", "BYE"),
        _row("X", "Open", "Final", 105, "elim", "A0 & B0", "School 0", "A4 & B4", "School 0", "A0 & B0", "WALKOVER"),
    ]
    res = score_division(rows, _cfg(), "X", "Open")
    t = res["teams"][("A0", "B0")]
    assert t.elim_points == D(4)
    assert t.place == 1


def test_prelim_forfeit_rows():
    rows = _small_division(4, n_teams=8, n_schools=4)
    # Turn A1/B1's R1 debate into a forfeit by A1/B1: the opponent keeps the win.
    r1 = next(r for r in rows if r["round"] == "R1" and "A1 & B1" in (r["aff_debaters"], r["neg_debaters"]))
    opp = r1["neg_debaters"] if r1["aff_debaters"] == "A1 & B1" else r1["aff_debaters"]
    r1.update(status="FORFEIT", winner=opp)
    res = score_division(rows, _cfg(), "X", "Open")
    loser, winner = res["teams"][("A1", "B1")], res["teams"][team_key(opp, {})]
    assert res["warnings"] == []
    assert loser.debated == 3 and winner.debated == 3
    assert winner.present == 4 and loser.present == 3
    assert any("R1 forfeit" in n for n in loser.notes)
    res2 = score_division(rows, _cfg(forfeit="exclude"), "X", "Open")
    assert res2["teams"][("A1", "B1")].losses == res["teams"][("A1", "B1")].losses - 1


def test_ineligible_school_for_one_tournament():
    from npda.engine import school_ineligible
    cfg = _cfg()
    cfg.ineligible = [{"school": "S", "tournament": "T1", "start_date": "", "end_date": "", "reason": "DQ"}]
    assert school_ineligible(cfg, "S", None, "T1") == "DQ"
    assert school_ineligible(cfg, "S", None, "T2") is None
    assert school_ineligible(cfg, "Other", None, "T1") is None


def test_places_when_final_not_posted():
    rows = _small_division(4, n_teams=8, n_schools=4)
    rows += [
        _row("X", "Open", "Semis", 104, "elim", "A0 & B0", "School 0", "A1 & B1", "School 1", "A0 & B0"),
        _row("X", "Open", "Semis", 104, "elim", "A2 & B2", "School 2", "A3 & B3", "School 3", "A2 & B2"),
    ]
    teams = score_division(rows, _cfg(), "X", "Open")["teams"]
    assert teams[("A1", "B1")].place == 3 and teams[("A3", "B3")].place == 3
    assert teams[("A0", "B0")].place is None and teams[("A2", "B2")].place is None


# ---- whole-season smoke test on the real data ---------------------------------

def test_real_season_builds_without_warnings():
    cfg = Config.load(ROOT / "config")
    m = read_csv(ROOT / "data" / "2026-2027" / "matchups.csv")
    res = compute(m, cfg, "2026-2027")
    assert res["warnings"] == []
    ucsb = next(r for r in res["standings"]["overall"] if r["school"] == "University of California, Santa Barbara")
    assert all(t["tournament"] != "PSCFA Fall Champs - 2026" for t in ucsb["tournaments"])
    ggo = next(t for t in res["tournaments"] if t["tournament"] == "GGO - 2026")
    assert all(not d["counted"] for d in ggo["divisions"])
    for st in res["standings"]["overall"]:
        assert sum(1 for t in st["tournaments"] if t["counted"]) <= 4
        for t in st["tournaments"]:
            assert sum(1 for x in t["teams"] if x["counted"]) <= 4
