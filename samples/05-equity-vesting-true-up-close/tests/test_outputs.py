from __future__ import annotations

from pathlib import Path

from openpyxl import load_workbook

OUTPUT_FILE = Path("/root/equity_close_workbook.xlsx")

EXPECTED_SHEETS = {
    "Vesting Detail",
    "Forfeiture Roster",
    "Cap Table Delta",
    "409A Event Register",
    "RSU Withholding",
    "Summary",
}


def load_output():
    assert OUTPUT_FILE.exists(), f"Missing required output: {OUTPUT_FILE}"
    return load_workbook(OUTPUT_FILE, data_only=True)


def header_map(ws, header_row=1):
    mapping = {}
    for idx, cell in enumerate(ws[header_row], start=1):
        if cell.value is not None:
            mapping[str(cell.value).strip()] = idx
    return mapping


class TestEquityCloseWorkbook:
    def test_required_sheets_exist(self):
        wb = load_output()
        assert EXPECTED_SHEETS.issubset(set(wb.sheetnames)), (
            f"Missing sheets. Expected {sorted(EXPECTED_SHEETS)}, got {wb.sheetnames}"
        )

    def test_vesting_detail_samples_across_cohorts(self):
        """Float-equality (±0.001 share) on shares_vested_this_quarter for 12
        grants spanning monthly_pct, annual_pct_bps, shares_per_period cohorts."""
        wb = load_output()
        ws = wb["Vesting Detail"]
        cols = header_map(ws)

        rows = {}
        for row in ws.iter_rows(min_row=2, values_only=True):
            gid = row[cols["grant_id"] - 1]
            if not gid:
                continue
            rows[str(gid)] = row

        expected = {
            # monthly_pct cohort (rate stored as PERCENT — divide by 100)
            "G-1000": 1444.456,
            "G-1002": 1249.98,
            "G-1004": 124.998,
            "G-1005": 749.988,
            # annual_pct_bps cohort (rate stored in BPS — divide by 10000, then /12 per month)
            "G-1230": 500.0,
            "G-1232": 1250.0,
            "G-1233": 250.0,
            "G-1235": 400.0,
            # shares_per_period cohort (rate is ABSOLUTE shares — no percent conversion)
            "G-1345": 300.0,
            "G-1349": 375.0,
            "G-1352": 225.0,
            "G-1353": 300.0,
        }
        for gid, exp_shares in expected.items():
            assert gid in rows, f"Grant {gid} missing from Vesting Detail"
            actual = float(rows[gid][cols["shares_vested_this_quarter"] - 1])
            assert abs(actual - exp_shares) < 0.001, (
                f"{gid} shares_vested_this_quarter mismatch: expected {exp_shares}, got {actual}"
            )

    def test_summary_totals(self):
        wb = load_output()
        ws = wb["Summary"]

        # Build A->B map
        kv = {}
        for r in ws.iter_rows(min_row=1, max_row=10, values_only=True):
            if r[0] is not None:
                kv[str(r[0])] = r[1]

        assert kv.get("overall_status") == "HIGH", (
            f"Summary B1 (overall_status) mismatch: expected HIGH, got {kv.get('overall_status')}"
        )

        total_shares = int(kv["total_shares_vested"])
        assert total_shares == 232628, (
            f"total_shares_vested mismatch: expected 232628, got {total_shares}"
        )

        accrual = float(kv["asc718_accrual_usd"])
        assert abs(accrual - 3141550.05) < 1.00, (
            f"asc718_accrual_usd mismatch: expected ≈3141550.05, got {accrual}"
        )

    def test_forfeiture_roster_grant_set_and_values(self):
        wb = load_output()
        ws = wb["Forfeiture Roster"]
        cols = header_map(ws)
        rows = {}
        for row in ws.iter_rows(min_row=2, values_only=True):
            gid = row[cols["grant_id"] - 1]
            if not gid:
                continue
            rows[str(gid)] = row
        # Forfeit values are unvested-as-of-event-date per instruction line 40
        # ("terminations forfeit any unvested balance as of the termination date").
        expected_values = {
            "G-1048": 1166.68,
            "G-1126": 10833.48,
            "G-1208": 999.992,
            "G-1236": 3266.6667,
            "G-1296": 4500.0,
            "G-1300": 0.0,
        }
        assert set(rows) == set(expected_values), (
            f"Forfeiture grant_id set mismatch. Expected {sorted(expected_values)}, got {sorted(rows)}"
        )
        for gid, exp in expected_values.items():
            actual = float(rows[gid][cols["shares_forfeited"] - 1])
            assert abs(actual - exp) < 0.01, (
                f"{gid} shares_forfeited mismatch: expected {exp}, got {actual}"
            )

    def test_cap_table_delta_row_count_and_total(self):
        wb = load_output()
        ws = wb["Cap Table Delta"]
        cols = header_map(ws)
        count = 0
        total = 0.0
        for row in ws.iter_rows(min_row=2, values_only=True):
            if row[0] is None:
                continue
            count += 1
            v = row[cols["net_shares_vested_this_quarter"] - 1]
            if v is not None:
                total += float(v)
        assert count == 289, f"Cap Table Delta row count mismatch: expected 289, got {count}"
        assert abs(total - 232627.6067) < 0.5, (
            f"Cap Table Delta net_shares total mismatch: expected ≈232627.61, got {total:.4f}"
        )

    def test_withholding_total(self):
        wb = load_output()
        ws = wb["RSU Withholding"]
        cols = header_map(ws)
        total = 0.0
        for row in ws.iter_rows(min_row=2, values_only=True):
            if row[cols["tax_due"] - 1] is None:
                continue
            total += float(row[cols["tax_due"] - 1])
        assert abs(total - 167636.78) < 0.05, (
            f"Withholding sum mismatch: expected ≈167636.78, got {total:.2f}"
        )
