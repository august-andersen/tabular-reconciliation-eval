from __future__ import annotations

from pathlib import Path

import pandas as pd
from openpyxl import load_workbook

OUTPUT_FILE = Path("/root/rebate_reconciliation.xlsx")
DATA_DIR = Path("/root/data")
REF_DIR = DATA_DIR / "reference"


def load_output():
    assert OUTPUT_FILE.exists(), f"Missing required output: {OUTPUT_FILE}"
    return load_workbook(OUTPUT_FILE, data_only=True)


def header_map(ws, header_row=1):
    mapping = {}
    for idx, cell in enumerate(ws[header_row], start=1):
        if cell.value is not None:
            mapping[str(cell.value).strip()] = idx
    return mapping


def _layout():
    return pd.read_csv(REF_DIR / "output_layout_hint.csv").sort_values("sheet_order")


def _truth():
    """Re-derive truth from /root/data exactly as the oracle does."""
    claims = pd.read_csv(DATA_DIR / "dispensing_claims.csv")
    patients = pd.read_csv(DATA_DIR / "eligible_patient_register.csv")
    carve_out = pd.read_csv(DATA_DIR / "medicaid_carve_out_list.csv")
    wholesaler = pd.read_csv(DATA_DIR / "wholesaler_invoices.csv")

    claims["dispense_date"] = pd.to_datetime(claims["dispense_date"])
    patients["eligibility_start_date"] = pd.to_datetime(patients["eligibility_start_date"])
    patients["eligibility_end_date"] = pd.to_datetime(patients["eligibility_end_date"])

    j = claims.merge(patients, on="patient_id", how="left")
    on_register = j["eligibility_start_date"].notna()
    in_window = (j["dispense_date"] >= j["eligibility_start_date"]) & (
        j["dispense_date"] <= j["eligibility_end_date"]
    )
    patient_ok = on_register & in_window
    carve_out_ids = set(carve_out["carve_out_program_id"].tolist())
    is_carve_out = j["payer_program_id"].isin(carve_out_ids)

    eligible_claim_ids = set(j.loc[patient_ok & ~is_carve_out, "claim_id"].tolist())
    carve_excluded_claim_ids = set(j.loc[is_carve_out, "claim_id"].tolist())

    eligible_only = j[
        j["claim_id"].isin(eligible_claim_ids)
    ].merge(wholesaler, on="ndc", how="left")
    eligible_only["claim_rebate_usd"] = (
        (eligible_only["wac_price_usd"] - eligible_only["ceiling_price_usd"])
        * eligible_only["dispensed_qty"]
    )
    rollup = eligible_only.groupby("ndc", as_index=False).agg(
        eligible_claim_count=("claim_id", "count"),
        total_dispensed_qty=("dispensed_qty", "sum"),
        total_rebate_usd=("claim_rebate_usd", "sum"),
    )
    rollup["total_rebate_usd"] = rollup["total_rebate_usd"].round(2)
    top_volume_ndc = rollup.sort_values(
        ["total_dispensed_qty", "ndc"], ascending=[False, True]
    ).iloc[0]
    sum_rebate = round(float(rollup["total_rebate_usd"].sum()), 2)

    return {
        "eligible_claim_ids": eligible_claim_ids,
        "carve_excluded_claim_ids": carve_excluded_claim_ids,
        "top_volume_ndc": str(top_volume_ndc["ndc"]),
        "top_volume_ndc_rebate": float(top_volume_ndc["total_rebate_usd"]),
        "sum_rebate": sum_rebate,
        "exception_count": len(carve_excluded_claim_ids),
    }


class TestRebateWorkbook:
    def test_required_sheets_and_order(self):
        wb = load_output()
        layout = _layout()
        expected = layout["sheet_name"].tolist()
        assert wb.sheetnames[: len(expected)] == expected, (
            f"Sheet ordering mismatch. Expected first {len(expected)} to be {expected}, "
            f"got {wb.sheetnames}"
        )

    def test_claim_eligibility_headers(self):
        wb = load_output()
        layout = _layout()
        first_sheet = layout.iloc[0]
        ws = wb[first_sheet["sheet_name"]]
        expected_headers = [h.strip() for h in first_sheet["header_row_sample"].split(",")]
        actual_headers = [
            str(c.value).strip() if c.value is not None else None for c in ws[1]
        ][: len(expected_headers)]
        assert actual_headers == expected_headers, (
            f"Header row mismatch on first sheet. Expected {expected_headers}, got {actual_headers}"
        )

    def test_eligible_claim_set(self):
        truth = _truth()
        wb = load_output()
        layout = _layout()
        ws = wb[layout.iloc[0]["sheet_name"]]
        cols = header_map(ws)
        eligible = set()
        for row in ws.iter_rows(min_row=2, values_only=True):
            cid = row[cols["claim_id"] - 1]
            status = row[cols["eligibility_status"] - 1]
            if cid and status == "eligible":
                eligible.add(str(cid))
        assert eligible == truth["eligible_claim_ids"], (
            f"Eligible claim_id set mismatch. "
            f"Missing {len(truth['eligible_claim_ids'] - eligible)}, "
            f"extra {len(eligible - truth['eligible_claim_ids'])}"
        )

    def test_carve_out_exception_set_and_count(self):
        truth = _truth()
        wb = load_output()
        layout = _layout()
        # Sheet 3 from layout
        ws = wb[layout.iloc[2]["sheet_name"]]
        cols = header_map(ws)
        cids = set()
        for row in ws.iter_rows(min_row=2, values_only=True):
            cid = row[cols["claim_id"] - 1]
            if cid:
                cids.add(str(cid))
        assert cids == truth["carve_excluded_claim_ids"], (
            f"Carve-out exception claim_id set mismatch. "
            f"Missing {len(truth['carve_excluded_claim_ids'] - cids)}, "
            f"extra {len(cids - truth['carve_excluded_claim_ids'])}"
        )
        assert len(cids) == truth["exception_count"], (
            f"Exception count mismatch: got {len(cids)}, expected {truth['exception_count']}"
        )

    def test_top_volume_ndc_rebate(self):
        truth = _truth()
        wb = load_output()
        layout = _layout()
        ws = wb[layout.iloc[1]["sheet_name"]]
        cols = header_map(ws)
        found = None
        for row in ws.iter_rows(min_row=2, values_only=True):
            ndc = row[cols["ndc"] - 1]
            if str(ndc) == truth["top_volume_ndc"]:
                found = float(row[cols["total_rebate_usd"] - 1])
                break
        assert found is not None, (
            f"Top volume NDC {truth['top_volume_ndc']} not present in NDC rollup sheet"
        )
        assert abs(found - truth["top_volume_ndc_rebate"]) < 0.01, (
            f"Top volume NDC rebate mismatch: expected {truth['top_volume_ndc_rebate']}, got {found}"
        )

    def test_summary_sum_rebate(self):
        truth = _truth()
        wb = load_output()
        layout = _layout()
        ws = wb[layout.iloc[3]["sheet_name"]]
        rows = {}
        for row in ws.iter_rows(min_row=2, values_only=True):
            if row[0] is None:
                continue
            rows[str(row[0]).strip()] = row[1]
        assert "sum_rebate_usd" in rows, (
            f"Summary missing sum_rebate_usd row; found rows: {list(rows.keys())}"
        )
        got = float(rows["sum_rebate_usd"])
        assert abs(got - truth["sum_rebate"]) < 0.01, (
            f"sum_rebate_usd mismatch: expected {truth['sum_rebate']}, got {got}"
        )
