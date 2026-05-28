#!/bin/bash
set -e

python3 <<'PYTHON_SCRIPT'
from __future__ import annotations

from pathlib import Path

import pandas as pd
from openpyxl import Workbook

DATA_DIR = Path("/root/data")
REF_DIR = DATA_DIR / "reference"
OUTPUT_FILE = Path("/root/rebate_reconciliation.xlsx")


def main() -> None:
    claims = pd.read_csv(DATA_DIR / "dispensing_claims.csv")
    patients = pd.read_csv(DATA_DIR / "eligible_patient_register.csv")
    carve_out = pd.read_csv(DATA_DIR / "medicaid_carve_out_list.csv")
    wholesaler = pd.read_csv(DATA_DIR / "wholesaler_invoices.csv")
    layout = pd.read_csv(REF_DIR / "output_layout_hint.csv").sort_values("sheet_order")

    claims["dispense_date"] = pd.to_datetime(claims["dispense_date"])
    patients["eligibility_start_date"] = pd.to_datetime(patients["eligibility_start_date"])
    patients["eligibility_end_date"] = pd.to_datetime(patients["eligibility_end_date"])

    # join claims to patient register on patient_id
    j = claims.merge(patients, on="patient_id", how="left")

    on_register = j["eligibility_start_date"].notna()
    in_window = (j["dispense_date"] >= j["eligibility_start_date"]) & (
        j["dispense_date"] <= j["eligibility_end_date"]
    )
    patient_ok = on_register & in_window

    carve_out_ids = set(carve_out["carve_out_program_id"].tolist())
    is_carve_out = j["payer_program_id"].isin(carve_out_ids)

    def status(row_ok, carve):
        if carve:
            return "carve_out_excluded"
        if not row_ok:
            return "ineligible_patient"
        return "eligible"

    j["eligibility_status"] = [
        status(pok, co) for pok, co in zip(patient_ok, is_carve_out)
    ]

    # Sheet 1: Claim Eligibility
    claim_elig = j[[
        "claim_id",
        "dispense_date",
        "ndc",
        "patient_id",
        "payer_program_id",
        "eligibility_status",
    ]].copy()
    claim_elig["dispense_date"] = claim_elig["dispense_date"].dt.strftime("%Y-%m-%d")
    claim_elig = claim_elig.sort_values("claim_id").reset_index(drop=True)

    # Sheet 2: NDC Rebate Detail (only for eligible claims)
    eligible_only = j[j["eligibility_status"] == "eligible"].copy()
    eligible_with_ws = eligible_only.merge(wholesaler, on="ndc", how="left")
    eligible_with_ws["rebate_per_unit"] = (
        eligible_with_ws["wac_price_usd"] - eligible_with_ws["ceiling_price_usd"]
    )
    eligible_with_ws["claim_rebate_usd"] = (
        eligible_with_ws["rebate_per_unit"] * eligible_with_ws["dispensed_qty"]
    )

    ndc_rollup = (
        eligible_with_ws.groupby("ndc", as_index=False)
        .agg(
            eligible_claim_count=("claim_id", "count"),
            total_dispensed_qty=("dispensed_qty", "sum"),
            total_rebate_usd=("claim_rebate_usd", "sum"),
        )
        .sort_values("ndc")
        .reset_index(drop=True)
    )
    ndc_rollup["total_rebate_usd"] = ndc_rollup["total_rebate_usd"].round(2)

    # Sheet 3: Duplicate Discount Exceptions (carve_out_excluded only)
    co_rows = j[j["eligibility_status"] == "carve_out_excluded"].merge(
        carve_out.rename(columns={"carve_out_program_id": "payer_program_id"}),
        on="payer_program_id",
        how="left",
    )
    co_rows["carve_out_program_id"] = co_rows["payer_program_id"]
    exceptions = co_rows[[
        "claim_id",
        "patient_id",
        "payer_program_id",
        "carve_out_program_id",
        "plan_name",
    ]].sort_values("claim_id").reset_index(drop=True)

    # Sheet 4: Wholesaler Reconciliation summary
    sum_rebate = round(float(ndc_rollup["total_rebate_usd"].sum()), 2)
    eligible_count = int(len(eligible_only))
    exception_count = int(len(exceptions))
    total_claims = int(len(claims))
    distinct_ndcs = int(ndc_rollup["ndc"].nunique())

    summary_rows = [
        ("total_claims_processed", total_claims),
        ("eligible_claim_count", eligible_count),
        ("duplicate_discount_exception_count", exception_count),
        ("distinct_ndcs_rebated", distinct_ndcs),
        ("sum_rebate_usd", sum_rebate),
    ]

    # Write workbook
    wb = Workbook()
    ws1 = wb.active
    ws1.title = "Claim Eligibility"
    ws1.append([
        "claim_id",
        "dispense_date",
        "ndc",
        "patient_id",
        "payer_program_id",
        "eligibility_status",
    ])
    for _, r in claim_elig.iterrows():
        ws1.append([
            r["claim_id"],
            r["dispense_date"],
            r["ndc"],
            r["patient_id"],
            r["payer_program_id"],
            r["eligibility_status"],
        ])

    ws2 = wb.create_sheet("NDC Rebate Detail")
    ws2.append([
        "ndc",
        "eligible_claim_count",
        "total_dispensed_qty",
        "total_rebate_usd",
    ])
    for _, r in ndc_rollup.iterrows():
        ws2.append([
            r["ndc"],
            int(r["eligible_claim_count"]),
            int(r["total_dispensed_qty"]),
            round(float(r["total_rebate_usd"]), 2),
        ])

    ws3 = wb.create_sheet("Duplicate Discount Exceptions")
    ws3.append([
        "claim_id",
        "patient_id",
        "payer_program_id",
        "carve_out_program_id",
        "plan_name",
    ])
    for _, r in exceptions.iterrows():
        ws3.append([
            r["claim_id"],
            r["patient_id"],
            r["payer_program_id"],
            r["carve_out_program_id"],
            r["plan_name"],
        ])

    ws4 = wb.create_sheet("Wholesaler Reconciliation")
    ws4.append(["metric", "value"])
    for name, val in summary_rows:
        ws4.append([name, val])

    wb.save(OUTPUT_FILE)


if __name__ == "__main__":
    main()
PYTHON_SCRIPT
