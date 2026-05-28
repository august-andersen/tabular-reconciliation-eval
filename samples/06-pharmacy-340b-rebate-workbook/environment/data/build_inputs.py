"""Deterministic input generator for the 340B rebate reconciliation task.

Seeds /root/data/ with claims, eligible patients, the Medicaid carve-out
list, and wholesaler invoices. Reference layout / enum files go under
/root/data/reference/.

The distractor: medicaid_carve_out_list.csv contains a set of program IDs,
but it only applies to claims whose payer_program_id is in that ID set.
Most claims are commercial or self-pay. The applies_when text in the
carve-out file is the only place this scoping is stated explicitly.
"""

from __future__ import annotations

import csv
import random
from pathlib import Path

SEED = 42
DATA_DIR = Path("/root/data")
REF_DIR = DATA_DIR / "reference"

# Anti-cheat: parameterized overlap. The fraction of claims whose
# payer_program_id falls inside the carve-out list. Small enough that a
# naive "apply list as universal deny-list" agent will over-exclude.
CARVE_OUT_OVERLAP_FRACTION = 0.018

N_CLAIMS = 1100
N_PATIENTS = 260
N_NDCS = 18
REPORTING_MONTH_START = "2026-04-01"
REPORTING_MONTH_END = "2026-04-30"


def main() -> None:
    rng = random.Random(SEED)
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    REF_DIR.mkdir(parents=True, exist_ok=True)

    # --- NDC catalog ----------------------------------------------------
    ndcs = [f"NDC-{10000 + i}" for i in range(N_NDCS)]

    # --- payer programs -------------------------------------------------
    # Carve-out program IDs: only THESE program IDs are subject to the
    # Medicaid duplicate-discount rule.
    carve_out_ids = [f"MED-MC-{200 + i}" for i in range(6)]
    commercial_ids = [f"COM-{300 + i}" for i in range(8)]
    self_pay_ids = ["CASH-001"]
    medicare_ids = [f"MCR-{400 + i}" for i in range(3)]
    # Medicaid fee-for-service (NOT in carve-out — distractor lookalike):
    medicaid_ffs_ids = [f"MED-FFS-{500 + i}" for i in range(2)]

    other_ids = commercial_ids + self_pay_ids + medicare_ids + medicaid_ffs_ids

    # --- eligible patient register --------------------------------------
    patients = []
    eligible_set = set()
    for i in range(N_PATIENTS):
        pid = f"P-{1000 + i}"
        # 75% eligible across the reporting month, 25% with windows that
        # either expired before or start after the reporting window.
        roll = rng.random()
        if roll < 0.75:
            start = "2024-01-01"
            end = "2099-12-31"
            eligible_set.add(pid)
        elif roll < 0.88:
            # eligibility ended before reporting month
            start = "2023-06-15"
            end = "2026-02-28"
        else:
            # eligibility starts after reporting month
            start = "2026-06-01"
            end = "2099-12-31"
        patients.append(
            {
                "patient_id": pid,
                "eligibility_start_date": start,
                "eligibility_end_date": end,
            }
        )

    # --- dispensing claims ----------------------------------------------
    # We control how many claims land on carve-out program IDs via the
    # overlap fraction. The remaining claims spread across the other
    # payer pools (commercial-heavy, with some medicare / medicaid-ffs /
    # cash) so that an agent who treats the carve-out list as a universal
    # deny-list will incorrectly exclude many non-carve-out Medicaid /
    # commercial claims if they confuse the program pools.
    n_carve_out_claims = int(round(N_CLAIMS * CARVE_OUT_OVERLAP_FRACTION))
    n_other_claims = N_CLAIMS - n_carve_out_claims

    claims = []
    claim_idx = 0

    # carve-out claims (small set)
    for _ in range(n_carve_out_claims):
        claim_idx += 1
        claims.append(_make_claim(claim_idx, rng, ndcs, patients, carve_out_ids))

    # other claims
    for _ in range(n_other_claims):
        claim_idx += 1
        claims.append(_make_claim(claim_idx, rng, ndcs, patients, other_ids))

    rng.shuffle(claims)

    # --- carve-out list -------------------------------------------------
    # Distractor file: lists program IDs but the applies_when column
    # explicitly states the scoping rule.
    plan_names = [
        "Statewide Medicaid Managed Care - Coastal",
        "Statewide Medicaid Managed Care - Inland",
        "Northern Region Medicaid HMO",
        "Eastern Region Medicaid HMO",
        "Pediatric Medicaid Plus",
        "Dual Eligible Medicaid MCO",
    ]
    applies_when_text = (
        "Apply only to claims whose payer_program_id equals this carve_out_program_id; "
        "do not apply to other payer programs."
    )
    carve_out_rows = [
        {
            "carve_out_program_id": pid,
            "plan_name": plan_names[i],
            "applies_when": applies_when_text,
        }
        for i, pid in enumerate(carve_out_ids)
    ]

    # --- wholesaler invoices --------------------------------------------
    wholesaler_rows = []
    for i, ndc in enumerate(ndcs):
        wac = round(rng.uniform(18.0, 320.0), 2)
        ceiling = round(wac * rng.uniform(0.42, 0.78), 2)
        wholesaler_rows.append(
            {
                "ndc": ndc,
                "ceiling_price_usd": ceiling,
                "wac_price_usd": wac,
                "invoice_id": f"INV-2026-04-{100 + i:03d}",
            }
        )

    # --- write inputs ---------------------------------------------------
    _write_csv(
        DATA_DIR / "dispensing_claims.csv",
        [
            "claim_id",
            "dispense_date",
            "ndc",
            "patient_id",
            "prescriber_id",
            "payer_program_id",
            "contract_pharmacy_flag",
            "dispensed_qty",
            "ingredient_cost_usd",
        ],
        claims,
    )
    _write_csv(
        DATA_DIR / "eligible_patient_register.csv",
        ["patient_id", "eligibility_start_date", "eligibility_end_date"],
        patients,
    )
    _write_csv(
        DATA_DIR / "medicaid_carve_out_list.csv",
        ["carve_out_program_id", "plan_name", "applies_when"],
        carve_out_rows,
    )
    _write_csv(
        DATA_DIR / "wholesaler_invoices.csv",
        ["ndc", "ceiling_price_usd", "wac_price_usd", "invoice_id"],
        wholesaler_rows,
    )

    # --- reference files (layout hint + enum tokens) --------------------
    layout_rows = [
        {"sheet_order": 1, "sheet_name": "Claim Eligibility",
         "header_row_sample": "claim_id,dispense_date,ndc,patient_id,payer_program_id,eligibility_status"},
        {"sheet_order": 2, "sheet_name": "NDC Rebate Detail",
         "header_row_sample": "ndc,eligible_claim_count,total_dispensed_qty,total_rebate_usd"},
        {"sheet_order": 3, "sheet_name": "Duplicate Discount Exceptions",
         "header_row_sample": "claim_id,patient_id,payer_program_id,carve_out_program_id,plan_name"},
        {"sheet_order": 4, "sheet_name": "Wholesaler Reconciliation",
         "header_row_sample": "metric,value"},
    ]
    _write_csv(
        REF_DIR / "output_layout_hint.csv",
        ["sheet_order", "sheet_name", "header_row_sample"],
        layout_rows,
    )

    disposition_rows = [
        {"eligibility_status_token": "eligible",
         "definition": "Patient on register within window, payer not in carve-out scope."},
        {"eligibility_status_token": "ineligible_patient",
         "definition": "Patient not on register or dispense_date outside patient window."},
        {"eligibility_status_token": "carve_out_excluded",
         "definition": "Payer program id falls inside the carve-out list scope."},
    ]
    _write_csv(
        REF_DIR / "disposition_codes.csv",
        ["eligibility_status_token", "definition"],
        disposition_rows,
    )


def _make_claim(idx, rng, ndcs, patients, payer_pool):
    pid = rng.choice(patients)["patient_id"]
    ndc = rng.choice(ndcs)
    day = rng.randint(1, 30)
    return {
        "claim_id": f"CLM-{2026040000 + idx}",
        "dispense_date": f"2026-04-{day:02d}",
        "ndc": ndc,
        "patient_id": pid,
        "prescriber_id": f"PR-{rng.randint(700, 799)}",
        "payer_program_id": rng.choice(payer_pool),
        "contract_pharmacy_flag": rng.choice(["Y", "N"]),
        "dispensed_qty": rng.randint(15, 180),
        "ingredient_cost_usd": round(rng.uniform(12.0, 450.0), 2),
    }


def _write_csv(path: Path, fields: list[str], rows: list[dict]) -> None:
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        for r in rows:
            w.writerow(r)


if __name__ == "__main__":
    main()
