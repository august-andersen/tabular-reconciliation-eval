from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest

WORKBOOK = Path("/root/landed_cost_audit.xlsx")
DATA     = Path("/root/data")

REQUIRED_SHEETS_ORDERED = ["ParcelLanded", "SKUMargin", "DeMinimisExempt", "Summary"]

FLOAT_TOL = 1e-2   # ±0.01 for monetary values
PCT_TOL   = 1e-4   # ±0.0001 for ratios/pct


# ── oracle re-derivation (mirrors solve.sh exactly) ──────────────────────────
def oracle_truth() -> dict:
    parcels    = pd.read_csv(DATA / "parcels.csv")
    lines      = pd.read_csv(DATA / "parcel_lines.csv")
    surcharges = pd.read_csv(DATA / "carrier_surcharges.csv")
    config_df  = pd.read_csv(DATA / "landed_cost_config.csv")

    config: dict[str, float] = {
        row["config_key"]: float(row["config_value"])
        for _, row in config_df.iterrows()
    }
    duty_rate = config["duty_rate_default"]
    deminimis = {
        k[len("deminimis_"):]: v
        for k, v in config.items()
        if k.startswith("deminimis_")
    }

    pl = parcels.copy()
    pl["billable_weight_kg"] = pl[["actual_weight_kg", "dim_weight_kg"]].max(axis=1)
    pl["deminimis_threshold"] = pl["destination_country"].map(deminimis)
    pl["is_deminimis_exempt"] = pl["declared_value_usd"] < pl["deminimis_threshold"]
    pl["duty_usd"] = pl.apply(
        lambda r: 0.0 if r["is_deminimis_exempt"] else round(r["declared_value_usd"] * duty_rate, 4),
        axis=1,
    )
    surcharge_totals = (
        surcharges.groupby("parcel_id")["amount_usd"].sum().rename("surcharge_usd")
    )
    pl = pl.merge(surcharge_totals, on="parcel_id", how="left")
    pl["surcharge_usd"] = pl["surcharge_usd"].fillna(0.0)
    pl["total_landed_cost_usd"] = pl["declared_value_usd"] + pl["duty_usd"] + pl["surcharge_usd"]

    ln = lines.copy()
    ln["line_cost_basis"] = ln["unit_cost_usd"] * ln["quantity"]
    parcel_cost_basis = ln.groupby("parcel_id")["line_cost_basis"].sum().rename("parcel_cost_basis")
    ln = ln.merge(parcel_cost_basis, on="parcel_id", how="left")
    ln = ln.merge(pl[["parcel_id", "total_landed_cost_usd"]], on="parcel_id", how="left")
    ln["allocated_landed_cost_usd"] = (
        ln["line_cost_basis"] / ln["parcel_cost_basis"] * ln["total_landed_cost_usd"]
    )
    ln["net_margin_usd"] = (
        (ln["sale_price_usd"] - ln["unit_cost_usd"]) * ln["quantity"]
        - ln["allocated_landed_cost_usd"]
    )
    ln["margin_pct"] = ln["net_margin_usd"] / (ln["sale_price_usd"] * ln["quantity"])

    exempt = pl[pl["is_deminimis_exempt"] == True]  # noqa: E712

    total_parcels         = int(len(pl))
    total_sku_lines       = int(len(ln))
    exempt_parcel_count   = int(exempt["parcel_id"].nunique())
    total_duty_usd        = round(float(pl["duty_usd"].sum()), 4)
    total_surcharge_usd   = round(float(pl["surcharge_usd"].sum()), 4)
    total_landed_cost_usd = round(float(pl["total_landed_cost_usd"].sum()), 4)
    total_net_margin_usd  = round(float(ln["net_margin_usd"].sum()), 4)
    total_sale_value      = float((ln["sale_price_usd"] * ln["quantity"]).sum())
    overall_margin_pct    = round(total_net_margin_usd / total_sale_value, 8)

    # spot-check values for a few parcels (first 5)
    spot_parcels = pl.head(5)[["parcel_id", "total_landed_cost_usd", "is_deminimis_exempt"]].copy()

    return {
        "total_parcels":         total_parcels,
        "total_sku_lines":       total_sku_lines,
        "exempt_parcel_count":   exempt_parcel_count,
        "total_duty_usd":        total_duty_usd,
        "total_surcharge_usd":   total_surcharge_usd,
        "total_landed_cost_usd": total_landed_cost_usd,
        "total_net_margin_usd":  total_net_margin_usd,
        "overall_margin_pct":    overall_margin_pct,
        "exempt_parcel_ids":     set(exempt["parcel_id"].tolist()),
        "spot_parcels":          spot_parcels,
        "parcel_landed_df":      pl[[
            "parcel_id", "total_landed_cost_usd", "billable_weight_kg",
            "is_deminimis_exempt", "duty_usd",
        ]].copy(),
        "sku_margin_df":         ln[[
            "line_id", "parcel_id", "net_margin_usd", "margin_pct",
            "allocated_landed_cost_usd",
        ]].copy(),
        "exempt_df":             exempt[["parcel_id", "deminimis_threshold"]].rename(
            columns={"deminimis_threshold": "deminimis_threshold_usd"}
        ).copy(),
    }


# ── fixtures ──────────────────────────────────────────────────────────────────
@pytest.fixture(scope="module")
def workbook_sheets():
    assert WORKBOOK.exists(), f"Missing output workbook: {WORKBOOK}"
    return pd.read_excel(WORKBOOK, sheet_name=None, engine="openpyxl")


@pytest.fixture(scope="module")
def truth():
    return oracle_truth()


# ── tests ─────────────────────────────────────────────────────────────────────
class TestWorkbookStructure:

    def test_workbook_exists(self):
        assert WORKBOOK.exists(), f"Output file not found: {WORKBOOK}"

    def test_sheet_names_ordered(self, workbook_sheets):
        """Sheets must appear in exact order: ParcelLanded, SKUMargin, DeMinimisExempt, Summary."""
        actual_sheets = list(workbook_sheets.keys())
        assert actual_sheets == REQUIRED_SHEETS_ORDERED, (
            f"Sheet order mismatch.\n  Expected: {REQUIRED_SHEETS_ORDERED}\n  Got: {actual_sheets}"
        )


class TestParcelLanded:

    def test_required_columns(self, workbook_sheets):
        df = workbook_sheets["ParcelLanded"]
        required = [
            "parcel_id", "shipment_date", "destination_country", "carrier",
            "declared_value_usd", "billable_weight_kg", "duty_usd", "surcharge_usd",
            "total_landed_cost_usd", "is_deminimis_exempt",
        ]
        for col in required:
            assert col in df.columns, f"ParcelLanded missing column: {col}"

    def test_row_count(self, workbook_sheets, truth):
        df = workbook_sheets["ParcelLanded"]
        assert len(df) == truth["total_parcels"], (
            f"ParcelLanded row count: expected {truth['total_parcels']}, got {len(df)}"
        )

    def test_total_landed_cost_per_parcel(self, workbook_sheets, truth):
        """Per-parcel total_landed_cost_usd must match oracle to within ±0.01."""
        df = workbook_sheets["ParcelLanded"].copy()
        expected_df = truth["parcel_landed_df"]
        merged = df[["parcel_id", "total_landed_cost_usd"]].merge(
            expected_df.rename(columns={"total_landed_cost_usd": "expected"}),
            on="parcel_id",
        )
        assert len(merged) == truth["total_parcels"], (
            "parcel_id set mismatch between agent output and oracle"
        )
        diff = (merged["total_landed_cost_usd"] - merged["expected"]).abs()
        worst = diff.max()
        assert worst <= FLOAT_TOL, (
            f"ParcelLanded total_landed_cost_usd max deviation {worst:.6f} > {FLOAT_TOL}"
        )

    def test_sum_total_landed_cost(self, workbook_sheets, truth):
        """Sum of all parcel total_landed_cost_usd must match oracle to within ±0.01."""
        df = workbook_sheets["ParcelLanded"]
        got = float(df["total_landed_cost_usd"].sum())
        assert abs(got - truth["total_landed_cost_usd"]) <= FLOAT_TOL, (
            f"Sum total_landed_cost_usd: expected {truth['total_landed_cost_usd']}, got {got}"
        )

    def test_sum_duty_usd(self, workbook_sheets, truth):
        df = workbook_sheets["ParcelLanded"]
        got = float(df["duty_usd"].sum())
        assert abs(got - truth["total_duty_usd"]) <= FLOAT_TOL, (
            f"Sum duty_usd: expected {truth['total_duty_usd']}, got {got}"
        )

    def test_sum_surcharge_usd(self, workbook_sheets, truth):
        df = workbook_sheets["ParcelLanded"]
        got = float(df["surcharge_usd"].sum())
        assert abs(got - truth["total_surcharge_usd"]) <= FLOAT_TOL, (
            f"Sum surcharge_usd: expected {truth['total_surcharge_usd']}, got {got}"
        )

    def test_per_row_billable_weight(self, workbook_sheets, truth):
        """Per-parcel billable_weight_kg must match max(actual, dim) to within ±0.01."""
        df = workbook_sheets["ParcelLanded"][["parcel_id", "billable_weight_kg"]].copy()
        expected = truth["parcel_landed_df"][["parcel_id", "billable_weight_kg"]].rename(
            columns={"billable_weight_kg": "expected_billable"}
        )
        merged = df.merge(expected, on="parcel_id")
        assert len(merged) == truth["total_parcels"], (
            "parcel_id set mismatch on billable_weight_kg check"
        )
        diff = (merged["billable_weight_kg"].astype(float) - merged["expected_billable"]).abs()
        worst = diff.max()
        assert worst <= FLOAT_TOL, (
            f"ParcelLanded billable_weight_kg max deviation {worst:.6f} > {FLOAT_TOL}"
        )

    def test_per_row_is_deminimis_exempt(self, workbook_sheets, truth):
        """Per-parcel is_deminimis_exempt boolean must match oracle exactly."""
        df = workbook_sheets["ParcelLanded"][["parcel_id", "is_deminimis_exempt"]].copy()
        expected = truth["parcel_landed_df"][["parcel_id", "is_deminimis_exempt"]].rename(
            columns={"is_deminimis_exempt": "expected_exempt"}
        )
        merged = df.merge(expected, on="parcel_id")
        assert len(merged) == truth["total_parcels"], (
            "parcel_id set mismatch on is_deminimis_exempt check"
        )
        # coerce truthy values (True/False/'TRUE'/'FALSE'/1/0) to bool
        def _as_bool(v):
            if isinstance(v, bool):
                return v
            if isinstance(v, (int, float)):
                return bool(v)
            return str(v).strip().lower() in ("true", "1", "yes", "t")
        got_bool = merged["is_deminimis_exempt"].apply(_as_bool)
        exp_bool = merged["expected_exempt"].apply(_as_bool)
        mismatches = int((got_bool != exp_bool).sum())
        assert mismatches == 0, (
            f"ParcelLanded is_deminimis_exempt: {mismatches} row(s) disagree with oracle"
        )

    def test_per_row_duty_usd(self, workbook_sheets, truth):
        """Per-parcel duty_usd must match oracle to within ±0.01."""
        df = workbook_sheets["ParcelLanded"][["parcel_id", "duty_usd"]].copy()
        expected = truth["parcel_landed_df"][["parcel_id", "duty_usd"]].rename(
            columns={"duty_usd": "expected_duty"}
        )
        merged = df.merge(expected, on="parcel_id")
        assert len(merged) == truth["total_parcels"], (
            "parcel_id set mismatch on duty_usd check"
        )
        diff = (merged["duty_usd"].astype(float) - merged["expected_duty"]).abs()
        worst = diff.max()
        assert worst <= FLOAT_TOL, (
            f"ParcelLanded per-row duty_usd max deviation {worst:.6f} > {FLOAT_TOL}"
        )


class TestSKUMargin:

    def test_required_columns(self, workbook_sheets):
        df = workbook_sheets["SKUMargin"]
        required = [
            "line_id", "parcel_id", "sku", "quantity", "unit_cost_usd", "sale_price_usd",
            "allocated_landed_cost_usd", "net_margin_usd", "margin_pct",
        ]
        for col in required:
            assert col in df.columns, f"SKUMargin missing column: {col}"

    def test_row_count(self, workbook_sheets, truth):
        df = workbook_sheets["SKUMargin"]
        assert len(df) == truth["total_sku_lines"], (
            f"SKUMargin row count: expected {truth['total_sku_lines']}, got {len(df)}"
        )

    def test_total_net_margin(self, workbook_sheets, truth):
        """Sum of net_margin_usd across all SKU lines must match oracle to within ±0.01."""
        df = workbook_sheets["SKUMargin"]
        got = float(df["net_margin_usd"].sum())
        assert abs(got - truth["total_net_margin_usd"]) <= FLOAT_TOL, (
            f"Total net_margin_usd: expected {truth['total_net_margin_usd']}, got {got}"
        )

    def test_per_line_net_margin(self, workbook_sheets, truth):
        """Per-line net_margin_usd must match oracle to within ±0.01."""
        df = workbook_sheets["SKUMargin"][["line_id", "net_margin_usd"]].copy()
        expected = truth["sku_margin_df"][["line_id", "net_margin_usd"]].rename(
            columns={"net_margin_usd": "expected_margin"}
        )
        merged = df.merge(expected, on="line_id")
        assert len(merged) == truth["total_sku_lines"], (
            "line_id set mismatch between agent output and oracle"
        )
        diff = (merged["net_margin_usd"] - merged["expected_margin"]).abs()
        worst = diff.max()
        assert worst <= FLOAT_TOL, (
            f"SKUMargin per-line net_margin_usd max deviation {worst:.6f} > {FLOAT_TOL}"
        )

    def test_per_line_allocated_landed_cost(self, workbook_sheets, truth):
        """Per-line allocated_landed_cost_usd must match oracle to within ±0.01."""
        df = workbook_sheets["SKUMargin"][["line_id", "allocated_landed_cost_usd"]].copy()
        expected = truth["sku_margin_df"][["line_id", "allocated_landed_cost_usd"]].rename(
            columns={"allocated_landed_cost_usd": "expected_alloc"}
        )
        merged = df.merge(expected, on="line_id")
        assert len(merged) == truth["total_sku_lines"], (
            "line_id set mismatch on allocated_landed_cost_usd check"
        )
        diff = (merged["allocated_landed_cost_usd"].astype(float) - merged["expected_alloc"]).abs()
        worst = diff.max()
        assert worst <= FLOAT_TOL, (
            f"SKUMargin per-line allocated_landed_cost_usd max deviation {worst:.6f} > {FLOAT_TOL}"
        )

    def test_per_line_margin_pct(self, workbook_sheets, truth):
        """Per-line margin_pct must match oracle to within ±1e-4."""
        df = workbook_sheets["SKUMargin"][["line_id", "margin_pct"]].copy()
        expected = truth["sku_margin_df"][["line_id", "margin_pct"]].rename(
            columns={"margin_pct": "expected_pct"}
        )
        merged = df.merge(expected, on="line_id")
        assert len(merged) == truth["total_sku_lines"], (
            "line_id set mismatch on margin_pct check"
        )
        diff = (merged["margin_pct"].astype(float) - merged["expected_pct"]).abs()
        worst = diff.max()
        assert worst <= PCT_TOL, (
            f"SKUMargin per-line margin_pct max deviation {worst:.6f} > {PCT_TOL}"
        )


class TestDeMinimisExempt:

    def test_required_columns(self, workbook_sheets):
        df = workbook_sheets["DeMinimisExempt"]
        required = ["parcel_id", "destination_country", "declared_value_usd", "deminimis_threshold_usd"]
        for col in required:
            assert col in df.columns, f"DeMinimisExempt missing column: {col}"

    def test_exempt_parcel_set(self, workbook_sheets, truth):
        """Set of exempt parcel_ids must match oracle exactly."""
        df = workbook_sheets["DeMinimisExempt"]
        got_ids = set(df["parcel_id"].astype(str).tolist())
        expected_ids = {str(x) for x in truth["exempt_parcel_ids"]}
        assert got_ids == expected_ids, (
            f"DeMinimisExempt parcel_id set mismatch.\n"
            f"  Missing: {expected_ids - got_ids}\n"
            f"  Extra:   {got_ids - expected_ids}"
        )

    def test_deminimis_threshold_value(self, workbook_sheets, truth):
        """Per-row deminimis_threshold_usd must match the config threshold for the destination country."""
        df = workbook_sheets["DeMinimisExempt"][["parcel_id", "deminimis_threshold_usd"]].copy()
        expected = truth["exempt_df"].rename(
            columns={"deminimis_threshold_usd": "expected_threshold"}
        )
        merged = df.merge(expected, on="parcel_id")
        assert len(merged) == len(truth["exempt_parcel_ids"]), (
            "parcel_id set mismatch on deminimis_threshold_usd check"
        )
        diff = (merged["deminimis_threshold_usd"].astype(float) - merged["expected_threshold"]).abs()
        worst = diff.max()
        assert worst <= FLOAT_TOL, (
            f"DeMinimisExempt per-row deminimis_threshold_usd max deviation {worst:.6f} > {FLOAT_TOL}"
        )


class TestSummary:

    def _get_summary_value(self, df: "pd.DataFrame", metric: str) -> float:
        row = df[df["metric"] == metric]
        assert len(row) == 1, f"Summary metric '{metric}' not found or duplicated"
        return float(row.iloc[0]["value"])

    def test_required_columns(self, workbook_sheets):
        df = workbook_sheets["Summary"]
        assert "metric" in df.columns, "Summary missing column: metric"
        assert "value"  in df.columns, "Summary missing column: value"

    def test_required_metrics_present(self, workbook_sheets):
        df = workbook_sheets["Summary"]
        required = [
            "total_parcels", "total_sku_lines", "exempt_parcel_count",
            "total_duty_usd", "total_surcharge_usd", "total_landed_cost_usd",
            "total_net_margin_usd", "overall_margin_pct",
        ]
        present = set(df["metric"].astype(str).tolist())
        for m in required:
            assert m in present, f"Summary missing metric row: {m}"

    def test_total_parcels(self, workbook_sheets, truth):
        df = workbook_sheets["Summary"]
        got = int(self._get_summary_value(df, "total_parcels"))
        assert got == truth["total_parcels"], (
            f"Summary total_parcels: expected {truth['total_parcels']}, got {got}"
        )

    def test_exempt_parcel_count(self, workbook_sheets, truth):
        df = workbook_sheets["Summary"]
        got = int(self._get_summary_value(df, "exempt_parcel_count"))
        assert got == truth["exempt_parcel_count"], (
            f"Summary exempt_parcel_count: expected {truth['exempt_parcel_count']}, got {got}"
        )

    def test_total_landed_cost_usd(self, workbook_sheets, truth):
        df = workbook_sheets["Summary"]
        got = self._get_summary_value(df, "total_landed_cost_usd")
        assert abs(got - truth["total_landed_cost_usd"]) <= FLOAT_TOL, (
            f"Summary total_landed_cost_usd: expected {truth['total_landed_cost_usd']}, got {got}"
        )

    def test_total_net_margin_usd(self, workbook_sheets, truth):
        df = workbook_sheets["Summary"]
        got = self._get_summary_value(df, "total_net_margin_usd")
        assert abs(got - truth["total_net_margin_usd"]) <= FLOAT_TOL, (
            f"Summary total_net_margin_usd: expected {truth['total_net_margin_usd']}, got {got}"
        )

    def test_overall_margin_pct(self, workbook_sheets, truth):
        df = workbook_sheets["Summary"]
        got = self._get_summary_value(df, "overall_margin_pct")
        assert abs(got - truth["overall_margin_pct"]) <= PCT_TOL, (
            f"Summary overall_margin_pct: expected {truth['overall_margin_pct']}, got {got}"
        )

    def test_metric_row_order(self, workbook_sheets):
        """Summary metrics must appear in the required order."""
        df = workbook_sheets["Summary"]
        expected_order = [
            "total_parcels", "total_sku_lines", "exempt_parcel_count",
            "total_duty_usd", "total_surcharge_usd", "total_landed_cost_usd",
            "total_net_margin_usd", "overall_margin_pct",
        ]
        actual_metrics = df["metric"].astype(str).tolist()
        # check that the expected metrics appear in the right relative order
        indices = []
        for m in expected_order:
            try:
                indices.append(actual_metrics.index(m))
            except ValueError:
                pass  # missing-metric test handles this separately
        assert indices == sorted(indices), (
            f"Summary metric rows not in required order.\n  Actual order: {actual_metrics}"
        )
