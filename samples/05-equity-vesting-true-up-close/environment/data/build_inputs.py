#!/usr/bin/env python3
"""Generate Q1 2026 equity close inputs deterministically.

Layout under /root/data/:
  grant_agreements.csv
  vesting_schedules.csv
  event_log.csv
  grant_date_fair_value.csv
  withholding_assumptions.csv
  reference/vesting_basis_codes.csv
  reference/equity_close_template.csv

SEED is fixed; the same numbers must come out on every container build.
"""
from __future__ import annotations

import csv
import random
import shutil
from pathlib import Path

SEED = 42
TARGET = Path("/root/data")
REF = TARGET / "reference"
SOURCE = Path("/tmp/task-data")

# Quarter under reconciliation
QUARTER_START = "2026-01-01"
QUARTER_END = "2026-03-31"

# Employee jurisdictions for withholding lookup
JURISDICTIONS = ["CA", "NY", "WA", "TX", "MA"]

# Termination/LOA/milestone event mix (~12 events over ~380 grants)
EVENT_TYPES = ["termination", "loa_start", "milestone_acceleration"]


def _isodate_from_offset(months_before_quarter_end: int) -> str:
    """Return an ISO date roughly N months before quarter end (1st of month)."""
    # quarter end = 2026-03-31; subtract months and roll to month-1
    base_year, base_month = 2026, 3
    total = base_year * 12 + (base_month - 1) - months_before_quarter_end
    y, m = divmod(total, 12)
    m += 1
    return f"{y:04d}-{m:02d}-01"


def build_grants_and_schedules(rng: random.Random) -> tuple[list[dict], list[dict], list[dict]]:
    grants: list[dict] = []
    schedules: list[dict] = []
    fair_values: list[dict] = []

    # Cohort split: 230 monthly_pct, 114 annual_pct_bps, 36 shares_per_period = 380
    cohort_plan = (
        [("monthly_pct", 230)],
        [("annual_pct_bps", 114)],
        [("shares_per_period", 36)],
    )

    grant_counter = 1000

    for cohort_group in cohort_plan:
        for basis, count in cohort_group:
            for _ in range(count):
                grant_id = f"G-{grant_counter}"
                emp_id = f"E-{rng.randint(200, 1200):04d}"
                grant_counter += 1

                # Vesting start: 6-48 months before quarter end (so cliffs land variously)
                start_offset = rng.randint(6, 48)
                vesting_start = _isodate_from_offset(start_offset)

                # Cliff: 12 months for ~80%, 0 for ~20%
                cliff_months = 12 if rng.random() < 0.80 else 0

                # Grant type mix
                gtype = rng.choices(["NSO", "ISO", "RSU"], weights=[35, 25, 40])[0]

                # Share count: cohort-tuned to keep cap-table delta meaningful
                if basis == "shares_per_period":
                    shares_granted = rng.choice([2400, 3600, 4800, 6000])
                else:
                    shares_granted = rng.choice([2000, 4000, 8000, 12000, 20000])

                # Vesting rate values stored in the SAME column with different units:
                if basis == "monthly_pct":
                    # 4-year ratable monthly ≈ 2.0833. Add some 3-yr (≈2.7778) and 5-yr (≈1.6667).
                    rate = rng.choice([2.0833, 2.7778, 1.6667, 2.0833, 2.0833])
                elif basis == "annual_pct_bps":
                    # 25.00% / yr = 2500 bps; also 20% (2000) and 33.33% (3333)
                    rate = rng.choice([2500, 2000, 3333, 2500])
                else:  # shares_per_period
                    # Absolute shares per month
                    rate = round(shares_granted / 48.0, 2)

                grants.append(
                    {
                        "grant_id": grant_id,
                        "employee_id": emp_id,
                        "grant_date": vesting_start,
                        "grant_type": gtype,
                        "shares_granted": shares_granted,
                    }
                )
                schedules.append(
                    {
                        "grant_id": grant_id,
                        "vesting_start": vesting_start,
                        "cliff_months": cliff_months,
                        "vesting_rate": rate,
                        "rate_basis": basis,
                    }
                )
                # Grant-date fair value (random per grant, $1.50–$28.00)
                fv = round(rng.uniform(1.50, 28.00), 2)
                fair_values.append({"grant_id": grant_id, "fv_per_share": fv})

    return grants, schedules, fair_values


def build_events(rng: random.Random, grants: list[dict]) -> list[dict]:
    """Generate ~14 events: terminations, LOAs, milestone accelerations."""
    events: list[dict] = []
    # Pick 14 random employees (with possible overlaps avoided) and assign event types
    chosen_emps: list[str] = []
    # Build deterministic unique employee list preserving first-seen order.
    seen: set[str] = set()
    pool: list[str] = []
    for g in grants:
        e = g["employee_id"]
        if e not in seen:
            seen.add(e)
            pool.append(e)
    rng.shuffle(pool)
    chosen_emps = pool[:14]

    for i, emp in enumerate(chosen_emps):
        etype = rng.choices(EVENT_TYPES, weights=[7, 4, 3])[0]
        # event_date within Q1 2026
        month = rng.choice([1, 2, 3])
        day = rng.randint(5, 27)
        events.append(
            {
                "event_id": f"EV-{2000 + i}",
                "employee_id": emp,
                "event_type": etype,
                "event_date": f"2026-{month:02d}-{day:02d}",
            }
        )
    return events


def build_withholding() -> list[dict]:
    return [
        {"jurisdiction": "CA", "supplemental_rate": 0.1023, "social_rate": 0.0765},
        {"jurisdiction": "NY", "supplemental_rate": 0.1090, "social_rate": 0.0765},
        {"jurisdiction": "WA", "supplemental_rate": 0.0000, "social_rate": 0.0765},
        {"jurisdiction": "TX", "supplemental_rate": 0.0000, "social_rate": 0.0765},
        {"jurisdiction": "MA", "supplemental_rate": 0.0500, "social_rate": 0.0765},
    ]


def assign_jurisdictions(rng: random.Random, grants: list[dict]) -> dict[str, str]:
    """Each unique employee_id gets a stable jurisdiction (carried alongside grants
    via the employee_id; we expose it on the grant_agreements row so the agent
    has a join key)."""
    juris_by_emp: dict[str, str] = {}
    for g in grants:
        emp = g["employee_id"]
        if emp not in juris_by_emp:
            juris_by_emp[emp] = rng.choice(JURISDICTIONS)
    return juris_by_emp


def write_csv(path: Path, rows: list[dict], fieldnames: list[str]) -> None:
    with path.open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow(row)


def write_reference_files() -> None:
    # rate_basis enum semantics — terse, no over-explanation, no per-grant values
    REF.mkdir(parents=True, exist_ok=True)
    with (REF / "vesting_basis_codes.csv").open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["code", "unit", "period", "interpretation"])
        w.writerow(
            ["monthly_pct", "percent", "month",
             "Stored as percent value (e.g., 2.0833 means 2.0833 percent of shares_granted per month)."]
        )
        w.writerow(
            ["annual_pct_bps", "basis_points", "year",
             "Stored as basis points per year (e.g., 2500 means 25.00 percent of shares_granted per year). Divide by 10000 for decimal."]
        )
        w.writerow(
            ["shares_per_period", "shares", "month",
             "Stored as an absolute share count vesting each month. No percent conversion."]
        )

    # Workbook scaffold: sheet name + headers per sheet
    with (REF / "equity_close_template.csv").open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["sheet", "columns_in_order"])
        w.writerow(
            ["Vesting Detail",
             "grant_id|employee_id|rate_basis|shares_vested_this_quarter|cumulative_vested"]
        )
        w.writerow(
            ["Forfeiture Roster",
             "grant_id|employee_id|event_type|event_date|shares_forfeited"]
        )
        w.writerow(
            ["Cap Table Delta",
             "employee_id|net_shares_vested_this_quarter"]
        )
        w.writerow(
            ["409A Event Register",
             "event_id|employee_id|event_type|event_date"]
        )
        w.writerow(
            ["RSU Withholding",
             "grant_id|employee_id|jurisdiction|shares_vested|fv_per_share|taxable_amount|tax_due"]
        )
        w.writerow(
            ["Summary",
             "A column holds labels (overall_status, total_shares_vested, asc718_accrual_usd, withholding_total_usd); B column holds values. A1=overall_status, B1=close_status_token. Materiality threshold for status token: if asc718_accrual_usd >= 250000 then HIGH else NORMAL."]
        )


def main() -> None:
    rng = random.Random(SEED)
    TARGET.mkdir(parents=True, exist_ok=True)
    REF.mkdir(parents=True, exist_ok=True)

    grants, schedules, fair_values = build_grants_and_schedules(rng)
    events = build_events(rng, grants)
    withholding = build_withholding()
    juris_by_emp = assign_jurisdictions(rng, grants)

    # Attach jurisdiction to each grant agreement
    for g in grants:
        g["jurisdiction"] = juris_by_emp[g["employee_id"]]

    write_csv(
        TARGET / "grant_agreements.csv",
        grants,
        ["grant_id", "employee_id", "grant_date", "grant_type", "shares_granted", "jurisdiction"],
    )
    write_csv(
        TARGET / "vesting_schedules.csv",
        schedules,
        ["grant_id", "vesting_start", "cliff_months", "vesting_rate", "rate_basis"],
    )
    write_csv(
        TARGET / "event_log.csv",
        events,
        ["event_id", "employee_id", "event_type", "event_date"],
    )
    write_csv(
        TARGET / "grant_date_fair_value.csv",
        fair_values,
        ["grant_id", "fv_per_share"],
    )
    write_csv(
        TARGET / "withholding_assumptions.csv",
        withholding,
        ["jurisdiction", "supplemental_rate", "social_rate"],
    )
    write_reference_files()


if __name__ == "__main__":
    main()
