#!/usr/bin/env python3
"""
Deterministic data generator for task 01-saas-revenue-recognition-monthly-close.

SEED = 42
Period: November 2024 (2024-11-01 through 2024-11-30, 30 days)

Row counts (targets):
  subscriptions           ~400  (exact: 400)
  billing_events          ~1200 (exact: 1200)
  amendments              ~60   (exact: 60)
  deferred_balance_opening ~400 (one row per subscription)

Defects injected:
  - 18 subscriptions paused mid-period (recognition halts at pause date)
  - 12 amendments overlap a pause window (→ Exceptions sheet, CFO review)
  - All amendments shift the recognition curve (upgrade/downgrade changes MRR)
"""
from __future__ import annotations

import csv
import random
from pathlib import Path

SEED = 42
rng = random.Random(SEED)

TARGET_DIR = Path("/root/data")

# ── period constants ─────────────────────────────────────────────────────────
PERIOD_START = "2024-11-01"
PERIOD_END   = "2024-11-30"
PERIOD_DAYS  = 30

# ── counts ───────────────────────────────────────────────────────────────────
N_SUBSCRIPTIONS    = 400
N_BILLING_EVENTS   = 1200
N_AMENDMENTS       = 60
N_PAUSED           = 18   # subscriptions paused mid-November (load-bearing)
N_AMENDMENT_CLASH  = 12   # amendments overlapping a pause window (load-bearing)

# ── product lines ─────────────────────────────────────────────────────────────
PRODUCT_LINES = ["Core", "Analytics", "Enterprise", "Support"]

# ── billing frequency ────────────────────────────────────────────────────────
BILLING_FREQS = ["monthly", "quarterly", "annual"]

# ── GL accounts per product line (chart_of_accounts.csv) ────────────────────
GL_ACCOUNTS = {
    "Core":       {"revenue": "4000", "deferred": "2300"},
    "Analytics":  {"revenue": "4100", "deferred": "2310"},
    "Enterprise": {"revenue": "4200", "deferred": "2320"},
    "Support":    {"revenue": "4300", "deferred": "2330"},
}


def write_csv(path: Path, header: list[str], rows: list[list]) -> None:
    with open(path, "w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(header)
        writer.writerows(rows)


def fmt_sub(i: int) -> str:
    return f"SUB-{i:05d}"


def fmt_cust(i: int) -> str:
    return f"CUST-{i:04d}"


def fmt_event(i: int) -> str:
    return f"EVT-{i:06d}"


def fmt_amendment(i: int) -> str:
    return f"AMD-{i:04d}"


def random_day(start: int = 1, end: int = 30) -> int:
    return rng.randint(start, end)


def day_str(day: int) -> str:
    return f"2024-11-{day:02d}"


# ── recognition_rules.csv (static, written once) ─────────────────────────────
def write_recognition_rules() -> None:
    """
    The recognition rules table used by both the agent and the oracle.
    Each row encodes a rule name, its conditions, and recognition treatment.
    """
    header = [
        "rule_id", "rule_name", "condition", "recognition_treatment",
        "deferred_treatment", "notes"
    ]
    rows = [
        [
            "RR-01", "straight_line_active",
            "status=active AND no_pause",
            "daily_straight_line: arr/365",
            "reduce_by_recognized",
            "Standard ASC-606 straight-line over contract term"
        ],
        [
            "RR-02", "pause_halt",
            "status=paused",
            "halt: recognized=0 for paused days",
            "hold: deferred unchanged during pause",
            "Recognition halts on pause_date; deferred balance held; no proration across pause window"
        ],
        [
            "RR-03", "resume_post_pause",
            "status=active AND prior_pause=True",
            "daily_straight_line: arr/365 from resume_date",
            "reduce_by_recognized from resume_date",
            "Contract term does not extend; remaining recognition compressed"
        ],
        [
            "RR-04", "upgrade_amendment",
            "amendment_type=upgrade",
            "prospective: new_arr/365 from amendment_date",
            "recalculate_deferred at new_arr from amendment_date",
            "Prospective treatment; no catch-up entry"
        ],
        [
            "RR-05", "downgrade_amendment",
            "amendment_type=downgrade",
            "prospective: new_arr/365 from amendment_date",
            "reduce_deferred to new_arr from amendment_date",
            "Prospective treatment; recognize credit memo in period"
        ],
        [
            "RR-06", "amendment_pause_overlap",
            "amendment_date overlaps pause_window",
            "exception: hold recognition pending CFO review",
            "hold",
            "Flag to Exceptions sheet; close_status=Held"
        ],
    ]
    write_csv(TARGET_DIR / "recognition_rules.csv", header, rows)


# ── chart_of_accounts.csv ────────────────────────────────────────────────────
def write_chart_of_accounts() -> None:
    header = ["product_line", "revenue_gl", "deferred_gl"]
    rows = [
        [pl, GL_ACCOUNTS[pl]["revenue"], GL_ACCOUNTS[pl]["deferred"]]
        for pl in PRODUCT_LINES
    ]
    write_csv(TARGET_DIR / "chart_of_accounts.csv", header, rows)


# ── subscriptions.csv ────────────────────────────────────────────────────────
def build_subscriptions() -> tuple[list[str], list[str], dict[str, dict]]:
    """
    Returns (sub_ids, paused_sub_ids, sub_meta).
    sub_meta: sub_id -> {arr, product_line, billing_freq, pause_day, resume_day}
    """
    sub_ids = [fmt_sub(i) for i in range(1, N_SUBSCRIPTIONS + 1)]
    paused_sub_ids = rng.sample(sub_ids, N_PAUSED)
    paused_set = set(paused_sub_ids)

    sub_meta: dict[str, dict] = {}
    rows = []
    for sid in sub_ids:
        cust_id = fmt_cust(rng.randint(1, 200))
        arr = round(rng.uniform(6000.0, 120000.0), 2)
        product_line = rng.choice(PRODUCT_LINES)
        billing_freq = rng.choice(BILLING_FREQS)
        contract_start = f"2024-{rng.randint(1, 10):02d}-01"

        is_paused = sid in paused_set
        # pause_day in [3, 20], resume_day in [pause_day+2, 28]
        pause_day = random_day(3, 20) if is_paused else None
        resume_day = (
            min(pause_day + rng.randint(2, 8), 28) if is_paused else None
        )

        status = "paused" if is_paused else "active"
        pause_date  = day_str(pause_day)  if is_paused else ""
        resume_date = day_str(resume_day) if is_paused else ""

        sub_meta[sid] = {
            "arr": arr,
            "product_line": product_line,
            "billing_freq": billing_freq,
            "is_paused": is_paused,
            "pause_day": pause_day,
            "resume_day": resume_day,
        }

        rows.append([
            sid, cust_id, arr, product_line, billing_freq,
            contract_start, status, pause_date, resume_date
        ])

    write_csv(
        TARGET_DIR / "subscriptions.csv",
        [
            "subscription_id", "customer_id", "arr", "product_line",
            "billing_frequency", "contract_start", "status",
            "pause_date", "resume_date"
        ],
        rows,
    )
    return sub_ids, paused_sub_ids, sub_meta


# ── deferred_balance_opening.csv ─────────────────────────────────────────────
def build_deferred_opening(
    sub_ids: list[str], sub_meta: dict[str, dict]
) -> dict[str, float]:
    """Opening deferred balance (as of 2024-10-31) per subscription."""
    deferred_opening: dict[str, float] = {}
    rows = []
    for sid in sub_ids:
        arr = sub_meta[sid]["arr"]
        # Opening deferred is roughly 1–10 months of remaining ARR
        months_remaining = rng.randint(1, 10)
        opening_bal = round(arr / 12 * months_remaining, 2)
        deferred_opening[sid] = opening_bal
        rows.append([sid, opening_bal])

    write_csv(
        TARGET_DIR / "deferred_balance_opening.csv",
        ["subscription_id", "opening_deferred_balance"],
        rows,
    )
    return deferred_opening


# ── amendments.csv ───────────────────────────────────────────────────────────
def build_amendments(
    sub_ids: list[str],
    sub_meta: dict[str, dict],
    paused_sub_ids: list[str],
) -> set[str]:
    """
    60 amendments total; exactly N_AMENDMENT_CLASH overlap a pause window.
    Returns set of amendment_ids that overlap a pause window.
    """
    paused_set = set(paused_sub_ids)
    non_paused = [s for s in sub_ids if s not in paused_set]

    # First build the clash amendments (must target a paused sub)
    clash_subs = rng.choices(paused_sub_ids, k=N_AMENDMENT_CLASH)
    # Then build remaining amendments from non-paused subs
    non_clash_count = N_AMENDMENTS - N_AMENDMENT_CLASH
    non_clash_subs = rng.choices(non_paused, k=non_clash_count)

    all_sub_assignments = clash_subs + non_clash_subs
    rng.shuffle(all_sub_assignments)

    clash_amend_ids: set[str] = set()
    clash_remaining = N_AMENDMENT_CLASH

    rows = []
    for i, sid in enumerate(all_sub_assignments, start=1):
        amd_id = fmt_amendment(i)
        is_clash = (sid in paused_set) and (clash_remaining > 0)

        meta = sub_meta[sid]
        amd_type = rng.choice(["upgrade", "downgrade"])
        old_arr = meta["arr"]
        if amd_type == "upgrade":
            new_arr = round(old_arr * rng.uniform(1.05, 1.40), 2)
        else:
            new_arr = round(old_arr * rng.uniform(0.60, 0.95), 2)

        if is_clash and meta["is_paused"]:
            # Amendment date falls within pause window
            pday = meta["pause_day"]
            rday = meta["resume_day"]
            if pday < rday:
                amd_day = rng.randint(pday, min(pday + 3, rday))
            else:
                amd_day = pday
            clash_remaining -= 1
            clash_amend_ids.add(amd_id)
        else:
            # Non-clash: pick a day outside any pause window
            if meta["is_paused"]:
                pday = meta["pause_day"]
                rday = meta["resume_day"]
                # Day before pause or after resume
                options = list(range(1, pday)) + list(range(rday + 1, 30))
                amd_day = rng.choice(options) if options else 30
            else:
                amd_day = random_day(1, 28)

        amd_date = day_str(amd_day)
        rows.append([amd_id, sid, amd_type, old_arr, new_arr, amd_date])

    write_csv(
        TARGET_DIR / "amendments.csv",
        ["amendment_id", "subscription_id", "amendment_type",
         "old_arr", "new_arr", "amendment_date"],
        rows,
    )
    return clash_amend_ids


# ── billing_events.csv ───────────────────────────────────────────────────────
def build_billing_events(
    sub_ids: list[str], sub_meta: dict[str, dict]
) -> None:
    """~1200 invoice/credit/refund events in November."""
    event_types = ["invoice", "credit", "refund"]
    # Weight invoice heavily
    weights = [0.75, 0.15, 0.10]

    rows = []
    for i in range(1, N_BILLING_EVENTS + 1):
        eid = fmt_event(i)
        sid = rng.choice(sub_ids)
        arr = sub_meta[sid]["arr"]
        etype = rng.choices(event_types, weights=weights, k=1)[0]
        event_day = random_day(1, 30)
        event_date = day_str(event_day)

        if etype == "invoice":
            amount = round(arr / 12, 2)
        elif etype == "credit":
            amount = -round(arr / 12 * rng.uniform(0.1, 0.5), 2)
        else:
            amount = -round(arr / 12 * rng.uniform(0.05, 0.2), 2)

        rows.append([eid, sid, etype, event_date, round(amount, 2)])

    write_csv(
        TARGET_DIR / "billing_events.csv",
        ["event_id", "subscription_id", "event_type", "event_date", "amount"],
        rows,
    )


# ── oracle helper: compute recognized revenue per subscription ────────────────
def compute_recognition(
    sub_ids: list[str],
    sub_meta: dict[str, dict],
    amendments_rows: list[dict],
    clash_amend_ids: set[str],
) -> dict[str, dict]:
    """
    Returns per-subscription recognition dict:
      {sub_id: {recognized, pause_applied, close_status, product_line,
                opening_deferred, closing_deferred, billed_in_period}}
    """
    # Build amendment lookup (non-clash only, sorted by date for multi-amendment subs)
    amd_by_sub: dict[str, list[dict]] = {}
    for row in amendments_rows:
        if row["amendment_id"] not in clash_amend_ids:
            sid = row["subscription_id"]
            amd_by_sub.setdefault(sid, []).append(row)
    # Sort each sub's amendments by date
    for sid in amd_by_sub:
        amd_by_sub[sid].sort(key=lambda r: r["amendment_date"])

    return {}  # placeholder — actual logic lives in solve.py


def main() -> None:
    TARGET_DIR.mkdir(parents=True, exist_ok=True)

    write_recognition_rules()
    write_chart_of_accounts()

    sub_ids, paused_sub_ids, sub_meta = build_subscriptions()
    deferred_opening = build_deferred_opening(sub_ids, sub_meta)
    clash_amend_ids = build_amendments(sub_ids, sub_meta, paused_sub_ids)
    build_billing_events(sub_ids, sub_meta)

    # NOTE: prior versions wrote `task_meta.json` (n_paused, n_amendment_clash, etc.)
    # into TARGET_DIR. Removed: the agent could read it via `ls /root/data/` and infer
    # exact counts of paused subs / clash amendments, narrowing the FM-1/FM-7 search.


if __name__ == "__main__":
    main()
