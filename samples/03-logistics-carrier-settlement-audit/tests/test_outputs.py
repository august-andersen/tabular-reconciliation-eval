from __future__ import annotations

from pathlib import Path

import pandas as pd

WORKBOOK = Path("/root/carrier_settlement_audit.xlsx")

# ── load-bearing constants (derived from SEED=42 build_inputs.py + solve.sh) ──
EXPECTED_SHEET_ORDER = ["CarrierSummary", "InvoiceDetail", "Variances", "AccessorialBreakdown"]

EXPECTED_DISPUTE_COUNT = 125  # hard-coded in build_inputs.py DISPUTE_FRACTION

EXPECTED_DISPUTE_IDS = {
    'INV-0003','INV-0013','INV-0024','INV-0026','INV-0033','INV-0038','INV-0040',
    'INV-0042','INV-0044','INV-0048','INV-0055','INV-0063','INV-0069','INV-0071',
    'INV-0076','INV-0078','INV-0079','INV-0082','INV-0087','INV-0091','INV-0100',
    'INV-0102','INV-0110','INV-0113','INV-0116','INV-0119','INV-0121','INV-0123',
    'INV-0125','INV-0126','INV-0127','INV-0128','INV-0133','INV-0140','INV-0141',
    'INV-0142','INV-0146','INV-0147','INV-0159','INV-0163','INV-0164','INV-0170',
    'INV-0172','INV-0197','INV-0205','INV-0209','INV-0213','INV-0218','INV-0219',
    'INV-0226','INV-0227','INV-0229','INV-0231','INV-0234','INV-0238','INV-0239',
    'INV-0243','INV-0244','INV-0249','INV-0254','INV-0259','INV-0264','INV-0266',
    'INV-0267','INV-0272','INV-0277','INV-0278','INV-0281','INV-0286','INV-0287',
    'INV-0295','INV-0305','INV-0313','INV-0314','INV-0318','INV-0321','INV-0323',
    'INV-0325','INV-0327','INV-0336','INV-0338','INV-0340','INV-0342','INV-0345',
    'INV-0353','INV-0356','INV-0357','INV-0362','INV-0366','INV-0368','INV-0369',
    'INV-0377','INV-0381','INV-0385','INV-0387','INV-0393','INV-0394','INV-0395',
    'INV-0399','INV-0407','INV-0408','INV-0411','INV-0412','INV-0413','INV-0415',
    'INV-0418','INV-0420','INV-0435','INV-0436','INV-0440','INV-0441','INV-0447',
    'INV-0451','INV-0454','INV-0459','INV-0460','INV-0462','INV-0466','INV-0467',
    'INV-0472','INV-0476','INV-0482','INV-0483','INV-0486','INV-0492',
}

# CarrierSummary total_payable per carrier (±0.02 tolerance)
EXPECTED_CARRIER_PAYABLE = {
    "C001": 95366.29,
    "C002": 97706.18,
    "C003": 80728.53,
    "C004": 98476.20,
    "C005": 84425.88,
    "C006": 111535.68,
    "C007": 100383.65,
    "C008": 99424.13,
    "C009": 81819.39,
    "C010": 90998.01,
}

# AccessorialBreakdown total_charged per code (±0.02 tolerance)
EXPECTED_ACCESSORIAL_TOTALS = {
    "AC-01": 170.40,
    "AC-02": 376.32,
    "AC-03": 570.58,
    "AC-04": 156.64,
    "AC-05": 375.44,
    "AC-06": 192.82,
    "AC-07": 558.00,
    "AC-08": 289.00,
}


# ── helpers ────────────────────────────────────────────────────────────────────

def load_sheet(name: str) -> pd.DataFrame:
    assert WORKBOOK.exists(), f"Missing output file: {WORKBOOK}"
    return pd.read_excel(WORKBOOK, sheet_name=name)


# ── test class ────────────────────────────────────────────────────────────────

class TestCarrierSettlementAudit:

    def test_workbook_exists(self):
        assert WORKBOOK.exists(), f"Missing output: {WORKBOOK}"

    def test_sheet_order(self):
        """Sheets must appear in the exact prescribed order."""
        import openpyxl
        wb = openpyxl.load_workbook(WORKBOOK)
        assert wb.sheetnames == EXPECTED_SHEET_ORDER, (
            f"Sheet order mismatch.\n  Expected: {EXPECTED_SHEET_ORDER}\n  Got: {wb.sheetnames}"
        )

    def test_carrier_summary_columns(self):
        df = load_sheet("CarrierSummary")
        expected = ["carrier_id", "carrier_name", "invoice_count",
                    "total_claimed", "total_payable", "net_variance"]
        assert list(df.columns) == expected, (
            f"CarrierSummary columns mismatch.\n  Expected: {expected}\n  Got: {list(df.columns)}"
        )

    def test_invoice_detail_columns(self):
        df = load_sheet("InvoiceDetail")
        expected = ["invoice_id", "carrier_id", "service_code", "claimed_amount",
                    "computed_base", "fuel_surcharge", "accessorial_total",
                    "total_payable", "variance", "status"]
        assert list(df.columns) == expected, (
            f"InvoiceDetail columns mismatch.\n  Expected: {expected}\n  Got: {list(df.columns)}"
        )

    def test_variances_columns(self):
        df = load_sheet("Variances")
        expected = ["invoice_id", "carrier_id", "claimed_amount", "total_payable", "variance"]
        assert list(df.columns) == expected, (
            f"Variances columns mismatch.\n  Expected: {expected}\n  Got: {list(df.columns)}"
        )

    def test_accessorial_breakdown_columns(self):
        df = load_sheet("AccessorialBreakdown")
        expected = ["accessorial_code", "description", "line_count", "total_charged"]
        assert list(df.columns) == expected, (
            f"AccessorialBreakdown columns mismatch.\n  Expected: {expected}\n  Got: {list(df.columns)}"
        )

    def test_variances_invoice_ids_set(self):
        """Variances sheet invoice_id set must match oracle exactly."""
        df = load_sheet("Variances")
        got = set(df["invoice_id"].astype(str).tolist())
        assert got == EXPECTED_DISPUTE_IDS, (
            f"Variances invoice_id set mismatch.\n"
            f"  Missing: {EXPECTED_DISPUTE_IDS - got}\n"
            f"  Extra:   {got - EXPECTED_DISPUTE_IDS}"
        )

    def test_variances_dispute_count(self):
        """Variances sheet must have exactly {EXPECTED_DISPUTE_COUNT} rows."""
        df = load_sheet("Variances")
        assert len(df) == EXPECTED_DISPUTE_COUNT, (
            f"Dispute count mismatch: expected {EXPECTED_DISPUTE_COUNT}, got {len(df)}"
        )

    def test_carrier_summary_total_payable_per_carrier(self):
        """CarrierSummary total_payable per carrier must match oracle within ±0.02."""
        df = load_sheet("CarrierSummary")
        for _, row in df.iterrows():
            cid = str(row["carrier_id"])
            if cid not in EXPECTED_CARRIER_PAYABLE:
                continue
            expected = EXPECTED_CARRIER_PAYABLE[cid]
            got = float(row["total_payable"])
            assert abs(got - expected) <= 0.02, (
                f"CarrierSummary total_payable for {cid}: expected {expected}, got {got}"
            )

    def test_accessorial_breakdown_totals(self):
        """AccessorialBreakdown total_charged per code must match oracle within ±0.02."""
        df = load_sheet("AccessorialBreakdown")
        for _, row in df.iterrows():
            code = str(row["accessorial_code"])
            if code not in EXPECTED_ACCESSORIAL_TOTALS:
                continue
            expected = EXPECTED_ACCESSORIAL_TOTALS[code]
            got = float(row["total_charged"])
            assert abs(got - expected) <= 0.02, (
                f"AccessorialBreakdown total_charged for {code}: expected {expected}, got {got}"
            )

    def test_invoice_detail_status_values(self):
        """status column must only contain 'DISPUTE' or 'SETTLED'."""
        df = load_sheet("InvoiceDetail")
        bad = df[~df["status"].isin(["DISPUTE", "SETTLED"])]
        assert len(bad) == 0, (
            f"InvoiceDetail has {len(bad)} rows with invalid status values: "
            f"{bad['status'].unique().tolist()}"
        )

    def test_invoice_detail_sorted_by_invoice_id(self):
        """InvoiceDetail must be sorted by invoice_id ascending."""
        df = load_sheet("InvoiceDetail")
        ids = df["invoice_id"].astype(str).tolist()
        assert ids == sorted(ids), "InvoiceDetail is not sorted by invoice_id ascending"

    def test_variances_sorted_by_invoice_id(self):
        """Variances must be sorted by invoice_id ascending."""
        df = load_sheet("Variances")
        ids = df["invoice_id"].astype(str).tolist()
        assert ids == sorted(ids), "Variances is not sorted by invoice_id ascending"

    def test_carrier_summary_sorted_by_carrier_id(self):
        """CarrierSummary must be sorted by carrier_id ascending."""
        df = load_sheet("CarrierSummary")
        ids = df["carrier_id"].astype(str).tolist()
        assert ids == sorted(ids), "CarrierSummary is not sorted by carrier_id ascending"

    def test_accessorial_breakdown_sorted_by_code(self):
        """AccessorialBreakdown must be sorted by accessorial_code ascending."""
        df = load_sheet("AccessorialBreakdown")
        codes = df["accessorial_code"].astype(str).tolist()
        assert codes == sorted(codes), "AccessorialBreakdown is not sorted by accessorial_code ascending"

    def test_all_carriers_present_in_summary(self):
        """All 10 carriers must appear in CarrierSummary."""
        df = load_sheet("CarrierSummary")
        got = set(df["carrier_id"].astype(str).tolist())
        expected = set(EXPECTED_CARRIER_PAYABLE.keys())
        missing = expected - got
        assert not missing, f"CarrierSummary is missing carrier_ids: {missing}"

    def test_monetary_values_are_numeric(self):
        """Monetary columns must contain numeric values, not strings."""
        for sheet, col in [
            ("CarrierSummary",       "total_payable"),
            ("InvoiceDetail",        "total_payable"),
            ("Variances",            "total_payable"),
            ("AccessorialBreakdown", "total_charged"),
        ]:
            df = load_sheet(sheet)
            assert pd.api.types.is_numeric_dtype(df[col]), (
                f"{sheet}[{col}] is not numeric (dtype={df[col].dtype})"
            )
