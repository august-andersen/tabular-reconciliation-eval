#!/usr/bin/env python3
"""
Oracle solver for task 01-saas-revenue-recognition-monthly-close.

Reads all CSVs from /root/data, applies ASC-606 recognition rules per
recognition_rules.csv, and writes /root/revrec_close_november.xlsx.

Sheet order:
  Summary | RevRecBySubscription | DeferredWaterfall | Amendments | Exceptions
"""
from __future__ import annotations

from pathlib import Path

import pandas as pd
import openpyxl
from openpyxl import Workbook

DATA = Path("/root/data")
OUT  = Path("/root/revrec_close_november.xlsx")

PERIOD_DAYS  = 30    # November 2024
PERIOD_START = "2024-11-01"
PERIOD_END   = "2024-11-30"

# ── load tables ──────────────────────────────────────────────────────────────
subs    = pd.read_csv(DATA / "subscriptions.csv",          dtype=str)
billing = pd.read_csv(DATA / "billing_events.csv",         dtype=str)
amd     = pd.read_csv(DATA / "amendments.csv",             dtype=str)
def_op  = pd.read_csv(DATA / "deferred_balance_opening.csv", dtype=str)

# Numeric casts
subs["arr"]                  = pd.to_numeric(subs["arr"])
billing["amount"]            = pd.to_numeric(billing["amount"])
amd["old_arr"]               = pd.to_numeric(amd["old_arr"])
amd["new_arr"]               = pd.to_numeric(amd["new_arr"])
def_op["opening_deferred_balance"] = pd.to_numeric(def_op["opening_deferred_balance"])

# ── identify paused subscriptions ────────────────────────────────────────────
paused_mask = subs["status"] == "paused"

def parse_day(date_str: str) -> int:
    """Extract day-of-month integer from YYYY-MM-DD string."""
    return int(date_str.split("-")[2]) if date_str and date_str.strip() else 0

subs["pause_day"]  = subs["pause_date"].apply(
    lambda s: parse_day(s) if (isinstance(s, str) and s.strip()) else 0
)
subs["resume_day"] = subs["resume_date"].apply(
    lambda s: parse_day(s) if (isinstance(s, str) and s.strip()) else 0
)

# ── identify clash amendments (amendment_date within a pause window) ─────────
# Build pause window lookup: sub_id -> (pause_day, resume_day)
pause_windows: dict[str, tuple[int, int]] = {}
for _, row in subs[paused_mask].iterrows():
    pause_windows[row["subscription_id"]] = (
        int(row["pause_day"]),
        int(row["resume_day"]),
    )

def is_in_pause_window(sub_id: str, amd_date: str) -> bool:
    if sub_id not in pause_windows:
        return False
    amd_day = parse_day(amd_date)
    pday, rday = pause_windows[sub_id]
    return pday <= amd_day <= rday

clash_amd_ids: set[str] = set()
for _, row in amd.iterrows():
    if is_in_pause_window(row["subscription_id"], row["amendment_date"]):
        clash_amd_ids.add(row["amendment_id"])

# ── compute recognized revenue per subscription ──────────────────────────────
# Rule RR-02: paused subs recognize nothing on pause days; deferred held.
# Rule RR-03: post-resume, recognize at daily rate from resume_date.
# Rule RR-04/05: non-clash amendments → prospective new ARR from amendment_date.
# Rule RR-06: clash amendments → hold, status = Held.

# Build effective ARR timeline for non-clash amendments (per sub)
# For simplicity: take the last non-clash amendment effective in the period
# (if multiple, use the latest amendment_date).
non_clash_amd = amd[~amd["amendment_id"].isin(clash_amd_ids)].copy()
non_clash_amd["amd_day"] = non_clash_amd["amendment_date"].apply(parse_day)
# Keep only amendments in November period (day 1-30)
non_clash_amd = non_clash_amd[(non_clash_amd["amd_day"] >= 1) &
                               (non_clash_amd["amd_day"] <= 30)]
# For each sub, take the latest amendment
latest_amd = (
    non_clash_amd
    .sort_values("amd_day")
    .groupby("subscription_id")
    .last()
    .reset_index()
)
latest_amd_dict: dict[str, dict] = {
    row["subscription_id"]: {
        "new_arr": row["new_arr"],
        "amd_day": int(row["amd_day"]),
    }
    for _, row in latest_amd.iterrows()
}

def compute_recognized(sid: str, arr: float, is_paused: bool,
                        pause_day: int, resume_day: int,
                        is_held: bool) -> tuple[float, bool]:
    """
    Returns (recognized_amount, pause_applied).
    For held subs: recognized = 0.
    For paused subs: skip pause window days, recognize before+after.
    For amended subs: apply prospective rate from amendment_date.
    """
    if is_held:
        return 0.0, False

    daily_rate = arr / 365.0  # base rate (may be overridden by amendment)

    # Check for non-clash amendment
    amd_info = latest_amd_dict.get(sid)

    recognized = 0.0
    for day in range(1, PERIOD_DAYS + 1):
        if is_paused and pause_day <= day <= resume_day:
            # RR-02: halt recognition during pause
            continue
        # Determine rate for this day
        if amd_info and day >= amd_info["amd_day"]:
            rate = amd_info["new_arr"] / 365.0
        else:
            rate = daily_rate
        recognized += rate

    pause_applied = is_paused
    return round(recognized, 6), pause_applied

# ── build per-subscription results ──────────────────────────────────────────
# Identify subs with clash amendments → status = Held
sub_ids_held: set[str] = set(
    amd[amd["amendment_id"].isin(clash_amd_ids)]["subscription_id"].tolist()
)

records = []
for _, row in subs.iterrows():
    sid = row["subscription_id"]
    arr = float(row["arr"])
    is_paused = (row["status"] == "paused")
    pause_day  = int(row["pause_day"])
    resume_day = int(row["resume_day"])
    is_held    = sid in sub_ids_held
    product_line = row["product_line"]

    recognized, pause_applied = compute_recognized(
        sid, arr, is_paused, pause_day, resume_day, is_held
    )

    # Opening deferred
    op_row = def_op[def_op["subscription_id"] == sid]
    opening_deferred = float(op_row["opening_deferred_balance"].iloc[0]) if len(op_row) > 0 else 0.0

    # Billed in period (sum of billing events for this sub)
    sub_billing = billing[billing["subscription_id"] == sid]["amount"].sum()
    billed = round(float(sub_billing), 6)

    # Closing deferred = opening + billed - recognized (for active/paused)
    # For held: closing = opening + billed (no recognition)
    closing_deferred = round(opening_deferred + billed - recognized, 6)

    # Close status
    if is_held:
        close_status = "Held"
    elif pause_applied:
        close_status = "Closed"  # paused but processed → Closed
    else:
        close_status = "Closed"  # all non-held subscriptions close normally

    records.append({
        "subscription_id":    sid,
        "customer_id":        row["customer_id"],
        "product_line":       product_line,
        "arr":                arr,
        "recognized_revenue": round(recognized, 2),
        "pause_applied":      pause_applied,
        "close_status":       close_status,
        "opening_deferred":   round(opening_deferred, 2),
        "billed_in_period":   round(billed, 2),
        "closing_deferred":   round(closing_deferred, 2),
    })

rev_rec_df = pd.DataFrame(records)

# ── Summary values ───────────────────────────────────────────────────────────
total_recognized = round(float(rev_rec_df["recognized_revenue"].sum()), 2)

# Close status: if any sub is Held → Overall = Open; else Closed
any_held = (rev_rec_df["close_status"] == "Held").any()
overall_close_status = "Open" if any_held else "Closed"

# ── RevRecBySubscription sheet ───────────────────────────────────────────────
# Columns: subscription_id, customer_id, product_line, arr,
#          recognized_revenue, pause_applied, close_status
rev_rec_out = rev_rec_df[[
    "subscription_id", "customer_id", "product_line", "arr",
    "recognized_revenue", "pause_applied", "close_status"
]].copy()

# ── DeferredWaterfall sheet ──────────────────────────────────────────────────
# Aggregate by product_line: opening, billed, recognized, closing
# Invariant: opening + billed - recognized = closing (per row)
waterfall = (
    rev_rec_df
    .groupby("product_line", as_index=False)
    .agg(
        opening_deferred=("opening_deferred", "sum"),
        billed_in_period=("billed_in_period", "sum"),
        recognized_revenue=("recognized_revenue", "sum"),
    )
)
waterfall["closing_deferred"] = (
    waterfall["opening_deferred"] +
    waterfall["billed_in_period"] -
    waterfall["recognized_revenue"]
).round(2)
waterfall["opening_deferred"]  = waterfall["opening_deferred"].round(2)
waterfall["billed_in_period"]  = waterfall["billed_in_period"].round(2)
waterfall["recognized_revenue"] = waterfall["recognized_revenue"].round(2)
waterfall = waterfall.rename(columns={"recognized_revenue": "recognized_in_period"})
waterfall = waterfall.sort_values("product_line").reset_index(drop=True)

# ── Amendments sheet ─────────────────────────────────────────────────────────
# All 60 amendments with a column indicating whether they're a clash
amd_out = amd.copy()
amd_out["overlaps_pause"] = amd_out["amendment_id"].isin(clash_amd_ids)
amd_out = amd_out[[
    "amendment_id", "subscription_id", "amendment_type",
    "old_arr", "new_arr", "amendment_date", "overlaps_pause"
]]

# ── Exceptions sheet ─────────────────────────────────────────────────────────
# Subscriptions requiring CFO review: those whose amendments overlap a pause window
exception_sub_ids = sorted(sub_ids_held)
exceptions_df = pd.DataFrame({
    "subscription_id": exception_sub_ids,
    "exception_reason": ["amendment_overlaps_pause_window"] * len(exception_sub_ids),
    "close_status": ["Held"] * len(exception_sub_ids),
})

# ── write workbook ───────────────────────────────────────────────────────────
wb = Workbook()

def write_df_to_sheet(ws, df: pd.DataFrame) -> None:
    ws.append(list(df.columns))
    for row in df.itertuples(index=False):
        ws.append(list(row))

# Sheet 1: Summary
ws_summary = wb.active
ws_summary.title = "Summary"
ws_summary["A1"] = "period_recognized_revenue"
ws_summary["B1"] = "close_status"
ws_summary["A2"] = total_recognized
ws_summary["B2"] = None   # placeholder for C2
ws_summary["C1"] = "close_status"
ws_summary["C2"] = overall_close_status
# Clean up: B2 should be empty (A2 = recognized, C2 = close_status enum)
# Per verifier: B2 = period recognized revenue, C2 = close_status enum
# Re-layout to match verifier spec from README:
#   Summary cell B2 = period recognized revenue
#   Summary cell C2 = close_status enum
ws_summary["A1"] = "metric"
ws_summary["B1"] = "period_recognized_revenue"
ws_summary["C1"] = "close_status"
ws_summary["A2"] = "November 2024"
ws_summary["B2"] = total_recognized
ws_summary["C2"] = overall_close_status

# Sheet 2: RevRecBySubscription
ws_rev = wb.create_sheet("RevRecBySubscription")
write_df_to_sheet(ws_rev, rev_rec_out)

# Sheet 3: DeferredWaterfall
ws_water = wb.create_sheet("DeferredWaterfall")
write_df_to_sheet(ws_water, waterfall)

# Sheet 4: Amendments
ws_amd = wb.create_sheet("Amendments")
write_df_to_sheet(ws_amd, amd_out)

# Sheet 5: Exceptions
ws_exc = wb.create_sheet("Exceptions")
write_df_to_sheet(ws_exc, exceptions_df)

wb.save(OUT)
print(f"Wrote {OUT}")
print(f"  total_recognized = {total_recognized}")
print(f"  overall_close_status = {overall_close_status}")
print(f"  pause_applied subs = {rev_rec_df['pause_applied'].sum()}")
print(f"  exception subs (Held) = {len(exception_sub_ids)}")
