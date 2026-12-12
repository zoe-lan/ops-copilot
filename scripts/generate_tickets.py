"""Generate a SYNTHETIC historical ticket dataset for the business-research step.

Why synthetic: real client tickets are confidential and cannot leave the firm. This
generator reproduces the *shape* of the original analysis (volume mix, Pareto, handling
time, complaint rates) so the research method can be demonstrated end to end.
Baseline and post-launch figures are CALIBRATED to the outcomes reported for the original
production project; they are illustrations of the measurement method, not new evidence.

Periods
  Baseline     2025-01-02 .. 2025-06-30  (before Copilot, manual drafting)
  Pilot        2025-07                   (excluded from before/after comparison)
  Post-launch  2025-08-01 .. 2025-10-31  (Copilot live for all 8 domains)

Run:  python scripts/generate_tickets.py
"""
from __future__ import annotations

import csv
import random
from datetime import date, datetime, time, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
SEED = 20250630
rng = np.random.default_rng(SEED)
random.seed(SEED)

tax = pd.read_csv(ROOT / "data/taxonomy/taxonomy.csv")
qa = pd.read_json(ROOT / "data/qa/qa_bank.jsonl", lines=True)

VOL_WEIGHT = {"H": 30.0, "M": 9.0, "L": 2.5}
tax["w"] = tax["volume_band"].map(VOL_WEIGHT)

FUNDS = ["Global Equity Fund", "Asia Pacific Bond Fund", "Global Multi-Asset Income Fund",
         "USD Money Market Fund", "Sustainable Asia Equity Fund"]
GREET = ["", "Hi team, ", "Dear Fund Servicing team, ", "Hello, ", "Good morning, "]
SIGN = ["", " Thanks.", " Thank you.", " Regards.", " Please advise."]
CHANNEL = (["Email", "Portal message", "Phone log"], [0.70, 0.18, 0.12])

# seasonality: (l3 -> {month: multiplier})
SEASON = {"DR-11": {1: 3.0, 2: 3.5, 3: 1.5}, "DR-07": {1: 1.8, 4: 1.8, 7: 1.8, 10: 1.8},
          "CS-15": {1: 1.6, 4: 1.6, 7: 1.6, 10: 1.6}, "DR-03": {1: 1.4, 4: 1.4, 7: 1.4, 10: 1.4}}

DAILY_BASE = 48  # average tickets per business day

MONTH_P = {}
for _m in range(1, 13):
    _w = (tax["w"] * tax["l3"].map(lambda x: SEASON.get(x, {}).get(_m, 1.0))).to_numpy()
    MONTH_P[_m] = _w / _w.sum()
QUESTIONS = {l3: list(zip(g.requester, g.question)) for l3, g in qa.groupby("l3")}


def business_days(start: date, end: date):
    d = start
    while d <= end:
        if d.weekday() < 5:
            yield d
        d += timedelta(days=1)


def lognormal(mean: float, sigma: float, size=None):
    mu = np.log(mean) - sigma ** 2 / 2
    return rng.lognormal(mu, sigma, size)


def pick_question(l3: str) -> tuple[str, str]:
    opts = QUESTIONS[l3]
    return opts[int(rng.integers(len(opts)))]


def make_ticket(i: int, d: date, period: str) -> dict:
    m = d.month
    s = tax.iloc[int(rng.choice(len(tax), p=MONTH_P[m]))]
    req, q = pick_question(s.l3)
    created = datetime.combine(d, time(9)) + timedelta(minutes=int(rng.integers(0, 9 * 60)))
    ai = bool(s.ai_answerable)
    snapshot = s.boundary == "AI_SNAPSHOT"

    # ---- manual drafting effort (minutes to produce a sendable first reply) ----
    if ai:
        base = lognormal(5.2 if snapshot else 3.48, 0.45)   # snapshot cases need system look-ups
    elif s.boundary == "IT_INCIDENT":
        base = lognormal(3.0, 0.4)
    else:
        base = lognormal(2.6, 0.4)                          # holding reply + routing note

    t = {
        "ticket_id": f"TCK-{created:%y%m}-{i:05d}", "created_at": created.isoformat(sep=" "),
        "period": period, "channel": rng.choice(CHANNEL[0], p=CHANNEL[1]),
        "requester_type": {"DIST": "Distributor", "IFA": "Fund Broker / Adviser",
                           "INV": "Individual Investor"}[req],
        "requester_org": (f"DIST-{rng.integers(1, 26):03d}" if req == "DIST" else
                          f"IFA-{rng.integers(1, 61):03d}" if req == "IFA" else
                          f"INV-{rng.integers(10000, 99999)}"),
        "fund": rng.choice(FUNDS),
        "subject": s.l3_name,
        "body": f"{rng.choice(GREET)}{q}{rng.choice(SIGN)}",
        "l1": s.l1, "l1_name": s.l1_name, "l2": s.l2, "l2_name": s.l2_name,
        "l3": s.l3, "l3_name": s.l3_name, "boundary": s.boundary, "ai_answerable": ai,
        "assigned_team": s.team_name, "risk": s.risk,
    }

    if period == "Baseline" or not ai:
        t.update(ai_draft_generated=False, generation_seconds=np.nan,
                 draft_outcome="Manual", analyst_draft_minutes=round(float(base), 2))
        if period != "Baseline" and not ai:
            # holding replies are templated post-launch
            t["analyst_draft_minutes"] = round(float(lognormal(1.0, 0.35)), 2)
            t["draft_outcome"] = "Holding template"
    else:
        used = rng.random() < 0.88                           # adoption rate
        if not used:
            t.update(ai_draft_generated=False, generation_seconds=np.nan,
                     draft_outcome="Not used", analyst_draft_minutes=round(float(base), 2))
        else:
            gen = float(lognormal(8.0, 0.30))
            outcome = rng.choice(["Accepted as-is", "Edited", "Rejected"], p=[0.47, 0.43, 0.10])
            backfill = float(lognormal(0.7, 0.35)) if snapshot else 0.0
            if outcome == "Accepted as-is":
                effort = backfill + float(lognormal(1.0, 0.35))
            elif outcome == "Edited":
                effort = backfill + float(lognormal(2.05, 0.40))
            else:
                effort = backfill + float(lognormal(0.8, 0.30)) + float(base)
            t.update(ai_draft_generated=True, generation_seconds=round(gen, 1),
                     draft_outcome=outcome, analyst_draft_minutes=round(effort, 2))

    t["inconsistent_reply_complaint"] = False   # assigned at exact calibrated rates in main()
    t["reopened"] = bool(rng.random() < (0.07 if period == "Baseline" else 0.05))
    return t


def main():
    tickets, i = [], 0
    periods = [("Baseline", date(2025, 1, 2), date(2025, 6, 30)),
               ("Pilot", date(2025, 7, 1), date(2025, 7, 31)),
               ("Post-launch", date(2025, 8, 1), date(2025, 10, 31))]
    for period, start, end in periods:
        for d in business_days(start, end):
            n = int(rng.poisson(DAILY_BASE * (1.25 if d.day >= 28 or d.day <= 3 else 1.0)))
            for _ in range(n):
                i += 1
                tickets.append(make_ticket(i, d, period))
    df = pd.DataFrame(tickets)

    # Inconsistent-reply complaints: exact counts at calibrated rates per (period, ai_answerable)
    rates = {("Baseline", True): 0.034, ("Baseline", False): 0.012,
             ("Pilot", True): 0.028, ("Pilot", False): 0.012,
             ("Post-launch", True): 0.0215, ("Post-launch", False): 0.011}
    for (period, ai), g in df.groupby(["period", "ai_answerable"]):
        k = int(round(rates[(period, ai)] * len(g)))
        df.loc[rng.choice(g.index, k, replace=False), "inconsistent_reply_complaint"] = True

    # Double-coded sample (300 baseline tickets) to measure labelling consistency (Cohen's kappa)
    base_idx = df.index[df.period == "Baseline"]
    sample = rng.choice(base_idx, 300, replace=False)
    df["double_coded"] = False
    df.loc[sample, "double_coded"] = True
    confusions = {"DL-10": "CS-06", "CS-06": "DL-10", "CS-07": "CS-06", "AK-10": "AK-11",
                  "AK-11": "AK-10", "DR-04": "CS-07", "NV-03": "NV-14", "SI-01": "SI-02",
                  "SI-02": "SI-01", "DL-09": "CS-03", "FS-06": "DL-05", "DL-05": "FS-06",
                  "AM-01": "AM-02", "DR-07": "DR-08"}
    l3_to_l1 = dict(zip(tax.l3, tax.l1))
    c2 = []
    for idx in df.index:
        if not df.at[idx, "double_coded"]:
            c2.append("")
            continue
        l3 = df.at[idx, "l3"]
        if l3 in confusions and rng.random() < 0.28:
            c2.append(confusions[l3])
        elif rng.random() < 0.05:
            c2.append(tax.sample(1, random_state=int(rng.integers(1e9))).iloc[0].l3)
        else:
            c2.append(l3)
    df["coder2_l3"] = c2
    df["coder2_l1"] = df["coder2_l3"].map(lambda x: l3_to_l1.get(x, "") if x else "")

    out = ROOT / "data/tickets/historical_tickets.csv"
    df.to_csv(out, index=False, quoting=csv.QUOTE_MINIMAL)
    print(f"Wrote {len(df):,} tickets -> {out.relative_to(ROOT)}")
    print(df.groupby("period").size())


if __name__ == "__main__":
    main()
