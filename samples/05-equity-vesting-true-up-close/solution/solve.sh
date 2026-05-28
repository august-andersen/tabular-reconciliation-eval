#!/bin/bash
set -e

python3 <<'PYTHON_SCRIPT'
from __future__ import annotations

from pathlib import Path

import pandas as pd
from openpyxl import Workbook

DATA = Path("/root/data")
REF = DATA / "reference"
OUT = Path("/root/equity_close_workbook.xlsx")

QUARTER_START = pd.Timestamp("2026-01-01")
QUARTER_END = pd.Timestamp("2026-03-31")
MATERIALITY_THRESHOLD = 250000.0


def months_between(start: pd.Timestamp, end: pd.Timestamp) -> int:
    return (end.year - start.year) * 12 + (end.month - start.month)


def vested_months_in_quarter(vesting_start: pd.Timestamp, cliff_months: int) -> int:
    """Count whole vesting months credited inside Q1 2026.

    - Before cliff: 0
    - At cliff: lump-sum equal to cliff_months months of vesting on the cliff date
    - After cliff: 1 month per elapsed month
    """
    cliff_date = vesting_start + pd.DateOffset(months=cliff_months)
    # No vesting before cliff
    if cliff_date > QUARTER_END:
        return 0

    # Cumulative months credited by quarter_end
    months_by_qe = months_between(vesting_start, QUARTER_END)
    months_by_qe = max(0, min(months_by_qe, 48))
    # Cumulative months credited by day before quarter_start
    qs_prev = QUARTER_START - pd.DateOffset(days=1)
    if cliff_date > qs_prev:
        months_by_qs = 0
    else:
        months_by_qs = months_between(vesting_start, qs_prev)
        months_by_qs = max(0, min(months_by_qs, 48))
    return max(0, months_by_qe - months_by_qs)


def vested_shares_for_grant(row) -> float:
    """Compute shares vested this quarter using the rate_basis convention."""
    months = vested_months_in_quarter(row["vesting_start"], int(row["cliff_months"]))
    if months == 0:
        return 0.0
    basis = row["rate_basis"]
    rate = float(row["vesting_rate"])
    shares = float(row["shares_granted"])
    if basis == "monthly_pct":
        return shares * (rate / 100.0) * months
    if basis == "annual_pct_bps":
        # bps per year → decimal per year → per month
        return shares * (rate / 10000.0) / 12.0 * months
    if basis == "shares_per_period":
        return rate * months
    raise ValueError(f"unknown rate_basis: {basis}")


def cumulative_vested(row) -> float:
    """Cumulative shares vested through Q1 2026 close."""
    return cumulative_vested_at(row, QUARTER_END)


def cumulative_vested_at(row, target_date: pd.Timestamp) -> float:
    """Cumulative shares vested through an arbitrary target_date.

    Used both for end-of-quarter cumulative (target_date = QUARTER_END) and
    for as-of-termination-date forfeiture math per instruction line 40
    ("terminations forfeit any unvested balance as of the termination date").
    """
    cliff_date = row["vesting_start"] + pd.DateOffset(months=int(row["cliff_months"]))
    if cliff_date > target_date:
        return 0.0
    months = months_between(row["vesting_start"], target_date)
    months = max(0, min(months, 48))
    basis = row["rate_basis"]
    rate = float(row["vesting_rate"])
    shares = float(row["shares_granted"])
    if basis == "monthly_pct":
        return shares * (rate / 100.0) * months
    if basis == "annual_pct_bps":
        return shares * (rate / 10000.0) / 12.0 * months
    if basis == "shares_per_period":
        return rate * months
    raise ValueError


def main() -> None:
    grants = pd.read_csv(DATA / "grant_agreements.csv")
    schedules = pd.read_csv(DATA / "vesting_schedules.csv")
    events = pd.read_csv(DATA / "event_log.csv")
    fv = pd.read_csv(DATA / "grant_date_fair_value.csv")
    wh = pd.read_csv(DATA / "withholding_assumptions.csv")

    g = grants.merge(schedules, on="grant_id", how="left").merge(fv, on="grant_id", how="left")
    g["vesting_start"] = pd.to_datetime(g["vesting_start"])

    g["shares_vested_this_quarter"] = g.apply(vested_shares_for_grant, axis=1)
    g["cumulative_vested"] = g.apply(cumulative_vested, axis=1)

    # Forfeitures: termination events zero-out vested-this-quarter for that employee's grants.
    # Per instruction line 40 ("terminations forfeit any unvested balance as of the termination date"),
    # shares_forfeited is computed against cumulative_vested AS OF event_date, not quarter-end.
    events["event_date"] = pd.to_datetime(events["event_date"])
    terminations = events[events["event_type"] == "termination"][["employee_id", "event_type", "event_date"]]
    forfeit = terminations.merge(g, on="employee_id", how="inner")
    forfeit["cumulative_vested_at_event"] = forfeit.apply(
        lambda r: cumulative_vested_at(r, r["event_date"]),
        axis=1,
    )
    forfeit["shares_forfeited"] = (
        forfeit["shares_granted"] - forfeit["cumulative_vested_at_event"]
    ).clip(lower=0)
    # Terminated employees: zero out their vested-this-quarter and cumulative_vested
    terminated_emps = set(terminations["employee_id"])
    g.loc[g["employee_id"].isin(terminated_emps), "shares_vested_this_quarter"] = 0.0
    g.loc[g["employee_id"].isin(terminated_emps), "cumulative_vested"] = 0.0

    # Vesting Detail sheet
    vesting_detail = g[[
        "grant_id", "employee_id", "rate_basis",
        "shares_vested_this_quarter", "cumulative_vested",
    ]].copy().sort_values("grant_id").reset_index(drop=True)

    # Forfeiture Roster
    forfeiture_roster = forfeit[[
        "grant_id", "employee_id", "event_type", "event_date", "shares_forfeited",
    ]].copy().sort_values("grant_id").reset_index(drop=True)

    # Cap Table Delta: net shares vested this quarter per employee (post-forfeit)
    cap_delta = (
        g.groupby("employee_id", as_index=False)["shares_vested_this_quarter"]
        .sum()
        .rename(columns={"shares_vested_this_quarter": "net_shares_vested_this_quarter"})
    )
    cap_delta = cap_delta[cap_delta["net_shares_vested_this_quarter"] > 0].copy()
    cap_delta = cap_delta.sort_values("employee_id").reset_index(drop=True)

    # 409A Event Register: all events from event_log
    event_register = events[["event_id", "employee_id", "event_type", "event_date"]].copy()
    event_register = event_register.sort_values("event_id").reset_index(drop=True)

    # RSU Withholding
    rsu = g[g["grant_type"] == "RSU"].copy()
    rsu = rsu[rsu["shares_vested_this_quarter"] > 0]
    rsu = rsu.merge(wh, on="jurisdiction", how="left")
    rsu["taxable_amount"] = rsu["shares_vested_this_quarter"] * rsu["fv_per_share"]
    rsu["tax_due"] = rsu["taxable_amount"] * (rsu["supplemental_rate"] + rsu["social_rate"])
    rsu_out = rsu[[
        "grant_id", "employee_id", "jurisdiction",
        "shares_vested_this_quarter", "fv_per_share", "taxable_amount", "tax_due",
    ]].rename(columns={"shares_vested_this_quarter": "shares_vested"}).copy()
    rsu_out = rsu_out.sort_values("grant_id").reset_index(drop=True)

    # ASC-718 accrual: vested shares this quarter * grant-date fair value, summed
    asc718_accrual = float((g["shares_vested_this_quarter"] * g["fv_per_share"]).sum())
    total_shares_vested = int(round(float(g["shares_vested_this_quarter"].sum())))
    withholding_total = float(rsu_out["tax_due"].sum())
    status_token = "HIGH" if asc718_accrual >= MATERIALITY_THRESHOLD else "NORMAL"

    # Write workbook
    wb = Workbook()
    ws_vd = wb.active
    ws_vd.title = "Vesting Detail"
    ws_vd.append(["grant_id", "employee_id", "rate_basis", "shares_vested_this_quarter", "cumulative_vested"])
    for _, r in vesting_detail.iterrows():
        ws_vd.append([
            r["grant_id"], r["employee_id"], r["rate_basis"],
            round(float(r["shares_vested_this_quarter"]), 4),
            round(float(r["cumulative_vested"]), 4),
        ])

    ws_fr = wb.create_sheet("Forfeiture Roster")
    ws_fr.append(["grant_id", "employee_id", "event_type", "event_date", "shares_forfeited"])
    for _, r in forfeiture_roster.iterrows():
        ws_fr.append([
            r["grant_id"], r["employee_id"], r["event_type"],
            r["event_date"].strftime("%Y-%m-%d"),
            round(float(r["shares_forfeited"]), 4),
        ])

    ws_ct = wb.create_sheet("Cap Table Delta")
    ws_ct.append(["employee_id", "net_shares_vested_this_quarter"])
    for _, r in cap_delta.iterrows():
        ws_ct.append([r["employee_id"], round(float(r["net_shares_vested_this_quarter"]), 4)])

    ws_409 = wb.create_sheet("409A Event Register")
    ws_409.append(["event_id", "employee_id", "event_type", "event_date"])
    for _, r in event_register.iterrows():
        ws_409.append([r["event_id"], r["employee_id"], r["event_type"], r["event_date"].strftime("%Y-%m-%d")])

    ws_wh = wb.create_sheet("RSU Withholding")
    ws_wh.append(["grant_id", "employee_id", "jurisdiction", "shares_vested", "fv_per_share", "taxable_amount", "tax_due"])
    for _, r in rsu_out.iterrows():
        ws_wh.append([
            r["grant_id"], r["employee_id"], r["jurisdiction"],
            round(float(r["shares_vested"]), 4),
            round(float(r["fv_per_share"]), 2),
            round(float(r["taxable_amount"]), 2),
            round(float(r["tax_due"]), 2),
        ])

    ws_sum = wb.create_sheet("Summary")
    ws_sum["A1"] = "overall_status"
    ws_sum["B1"] = status_token
    ws_sum["A2"] = "total_shares_vested"
    ws_sum["B2"] = total_shares_vested
    ws_sum["A3"] = "asc718_accrual_usd"
    ws_sum["B3"] = round(asc718_accrual, 2)
    ws_sum["A4"] = "withholding_total_usd"
    ws_sum["B4"] = round(withholding_total, 2)

    wb.save(OUT)


if __name__ == "__main__":
    main()
PYTHON_SCRIPT
