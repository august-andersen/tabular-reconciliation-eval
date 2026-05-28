from __future__ import annotations

"""
Verifier for task 01-saas-revenue-recognition-monthly-close.

Tests:
  1. Workbook exists, opens cleanly.
  2. Sheet names and order match exactly.
  3. RevRecBySubscription header row matches expected columns.
  4. DeferredWaterfall row-level invariant: opening + billed - recognized = closing (tol 0.01 per row).
  5. Total period recognized revenue in Summary B2 matches oracle truth (tol 0.01).
  6. Summary C2 close-status enum is exactly one of {Open, Closed, Held}.
  7. Set of subscription_ids with pause_applied=True matches oracle truth (exact set equality).
  8. Set of subscription_ids in Exceptions sheet matches oracle truth (exact set equality).
"""

from pathlib import Path

import pandas as pd
import openpyxl

WORKBOOK = Path("/root/revrec_close_november.xlsx")
DATA     = Path("/root/data")

EXPECTED_SHEETS = ["Summary", "RevRecBySubscription", "DeferredWaterfall", "Amendments", "Exceptions"]

REV_REC_HEADERS = [
    "subscription_id", "customer_id", "product_line", "arr",
    "recognized_revenue", "pause_applied", "close_status"
]

WATERFALL_HEADERS = [
    "product_line", "opening_deferred", "billed_in_period",
    "recognized_in_period", "closing_deferred"
]

AMENDMENTS_HEADERS = [
    "amendment_id", "subscription_id", "amendment_type",
    "old_arr", "new_arr", "amendment_date", "overlaps_pause"
]

VALID_CLOSE_STATUS = {"Open", "Closed", "Held"}

PERIOD_DAYS = 30


# ── oracle truth derivation ──────────────────────────────────────────────────

def parse_day(date_str) -> int:
    """Extract day-of-month from YYYY-MM-DD string; return 0 if missing."""
    if not isinstance(date_str, str) or not date_str.strip():
        return 0
    try:
        return int(date_str.strip().split("-")[2])
    except (IndexError, ValueError):
        return 0


def is_in_pause_window(pause_day: int, resume_day: int, amd_day: int) -> bool:
    if pause_day == 0:
        return False
    return pause_day <= amd_day <= resume_day


def compute_oracle_truth() -> dict:
    """
    Re-derives all verifier-asserted values from the data CSVs using the same
    logic as solve.py. Called inside the container where /root/data is available.
    """
    subs    = pd.read_csv(DATA / "subscriptions.csv",           dtype=str)
    billing = pd.read_csv(DATA / "billing_events.csv",          dtype=str)
    amd     = pd.read_csv(DATA / "amendments.csv",              dtype=str)
    def_op  = pd.read_csv(DATA / "deferred_balance_opening.csv", dtype=str)

    subs["arr"]                        = pd.to_numeric(subs["arr"])
    billing["amount"]                  = pd.to_numeric(billing["amount"])
    amd["old_arr"]                     = pd.to_numeric(amd["old_arr"])
    amd["new_arr"]                     = pd.to_numeric(amd["new_arr"])
    def_op["opening_deferred_balance"] = pd.to_numeric(def_op["opening_deferred_balance"])

    # Identify paused subs
    paused_mask = subs["status"] == "paused"
    subs["pause_day"]  = subs["pause_date"].apply(parse_day)
    subs["resume_day"] = subs["resume_date"].apply(parse_day)

    # Build pause window lookup
    pause_windows: dict[str, tuple[int, int]] = {}
    for _, row in subs[paused_mask].iterrows():
        pause_windows[row["subscription_id"]] = (
            int(row["pause_day"]), int(row["resume_day"])
        )

    # Identify clash amendments
    def amd_is_clash(row) -> bool:
        sid = row["subscription_id"]
        if sid not in pause_windows:
            return False
        amd_day = parse_day(row["amendment_date"])
        pday, rday = pause_windows[sid]
        return pday <= amd_day <= rday

    amd["is_clash"] = amd.apply(amd_is_clash, axis=1)
    clash_amd_ids = set(amd[amd["is_clash"]]["amendment_id"].tolist())

    # Subs held due to clash
    sub_ids_held = set(amd[amd["is_clash"]]["subscription_id"].tolist())

    # Build latest non-clash amendment per sub
    non_clash_amd = amd[~amd["is_clash"]].copy()
    non_clash_amd["amd_day"] = non_clash_amd["amendment_date"].apply(parse_day)
    non_clash_amd = non_clash_amd[
        (non_clash_amd["amd_day"] >= 1) & (non_clash_amd["amd_day"] <= 30)
    ]
    latest_amd = (
        non_clash_amd
        .sort_values("amd_day")
        .groupby("subscription_id")
        .last()
        .reset_index()
    )
    latest_amd_dict: dict[str, dict] = {
        row["subscription_id"]: {"new_arr": row["new_arr"], "amd_day": int(row["amd_day"])}
        for _, row in latest_amd.iterrows()
    }

    # Opening deferred lookup
    op_lookup: dict[str, float] = {
        row["subscription_id"]: float(row["opening_deferred_balance"])
        for _, row in def_op.iterrows()
    }

    # Billing totals per sub
    billing_totals: dict[str, float] = (
        billing.groupby("subscription_id")["amount"]
        .sum()
        .to_dict()
    )

    records = []
    for _, row in subs.iterrows():
        sid        = row["subscription_id"]
        arr        = float(row["arr"])
        is_paused  = (row["status"] == "paused")
        pause_day  = int(row["pause_day"])
        resume_day = int(row["resume_day"])
        is_held    = sid in sub_ids_held
        product_line = row["product_line"]

        # Compute recognized
        if is_held:
            recognized = 0.0
        else:
            recognized = 0.0
            amd_info = latest_amd_dict.get(sid)
            daily_rate = arr / 365.0
            for day in range(1, PERIOD_DAYS + 1):
                if is_paused and pause_day <= day <= resume_day:
                    continue
                if amd_info and day >= amd_info["amd_day"]:
                    rate = amd_info["new_arr"] / 365.0
                else:
                    rate = daily_rate
                recognized += rate

        recognized = round(recognized, 2)
        pause_applied = is_paused and not is_held

        opening_deferred = op_lookup.get(sid, 0.0)
        billed           = round(float(billing_totals.get(sid, 0.0)), 2)
        closing_deferred = round(opening_deferred + billed - recognized, 2)

        if is_held:
            close_status = "Held"
        else:
            close_status = "Closed"

        records.append({
            "subscription_id":    sid,
            "product_line":       product_line,
            "recognized_revenue": recognized,
            "pause_applied":      pause_applied,
            "close_status":       close_status,
            "opening_deferred":   round(opening_deferred, 2),
            "billed_in_period":   billed,
            "closing_deferred":   closing_deferred,
        })

    df = pd.DataFrame(records)

    total_recognized = round(float(df["recognized_revenue"].sum()), 2)

    any_held = (df["close_status"] == "Held").any()
    overall_close_status = "Open" if any_held else "Closed"

    paused_sub_ids = set(
        df[df["pause_applied"] == True]["subscription_id"].tolist()  # noqa: E712
    )

    exception_sub_ids = set(df[df["close_status"] == "Held"]["subscription_id"].tolist())

    # Waterfall by product_line
    waterfall = (
        df.groupby("product_line")
        .agg(
            opening_deferred=("opening_deferred", "sum"),
            billed_in_period=("billed_in_period", "sum"),
            recognized_in_period=("recognized_revenue", "sum"),
        )
        .reset_index()
    )
    waterfall["closing_deferred"] = (
        waterfall["opening_deferred"] +
        waterfall["billed_in_period"] -
        waterfall["recognized_in_period"]
    ).round(2)
    waterfall["opening_deferred"]     = waterfall["opening_deferred"].round(2)
    waterfall["billed_in_period"]     = waterfall["billed_in_period"].round(2)
    waterfall["recognized_in_period"] = waterfall["recognized_in_period"].round(2)

    return {
        "total_recognized":      total_recognized,
        "overall_close_status":  overall_close_status,
        "paused_sub_ids":        paused_sub_ids,
        "exception_sub_ids":     exception_sub_ids,
        "waterfall":             waterfall,
    }


# ── helpers ──────────────────────────────────────────────────────────────────

def load_workbook():
    assert WORKBOOK.exists(), f"Missing required output: {WORKBOOK}"
    return openpyxl.load_workbook(WORKBOOK, data_only=True)


def read_sheet_df(wb, sheet_name: str) -> pd.DataFrame:
    ws = wb[sheet_name]
    rows = list(ws.iter_rows(values_only=True))
    assert len(rows) >= 1, f"Sheet '{sheet_name}' is empty"
    headers = [str(h) if h is not None else "" for h in rows[0]]
    data = rows[1:]
    return pd.DataFrame(data, columns=headers)


# ── tests ────────────────────────────────────────────────────────────────────

class TestRevRecWorkbook:

    def test_workbook_exists_and_opens(self):
        """Workbook must exist and be a valid xlsx."""
        wb = load_workbook()
        assert wb is not None, "Workbook failed to open"

    def test_sheet_names_and_order(self):
        """Sheet names must be exactly ['Summary', 'RevRecBySubscription', 'DeferredWaterfall', 'Amendments', 'Exceptions']."""
        wb = load_workbook()
        assert list(wb.sheetnames) == EXPECTED_SHEETS, (
            f"Sheet names/order mismatch.\n"
            f"  Expected: {EXPECTED_SHEETS}\n"
            f"  Got:      {list(wb.sheetnames)}"
        )

    def test_rev_rec_header_row(self):
        """RevRecBySubscription must have the exact required column headers in order."""
        wb  = load_workbook()
        df  = read_sheet_df(wb, "RevRecBySubscription")
        got = list(df.columns)
        assert got == REV_REC_HEADERS, (
            f"RevRecBySubscription header mismatch.\n"
            f"  Expected: {REV_REC_HEADERS}\n"
            f"  Got:      {got}"
        )

    def test_waterfall_invariant(self):
        """DeferredWaterfall: opening + billed - recognized = closing per row (tol 0.01)."""
        wb  = load_workbook()
        df  = read_sheet_df(wb, "DeferredWaterfall")
        got_cols = list(df.columns)
        assert got_cols == WATERFALL_HEADERS, (
            f"DeferredWaterfall header mismatch.\n"
            f"  Expected: {WATERFALL_HEADERS}\n"
            f"  Got:      {got_cols}"
        )
        tol = 0.01
        for i, row in df.iterrows():
            try:
                op  = float(row["opening_deferred"])
                bil = float(row["billed_in_period"])
                rec = float(row["recognized_in_period"])
                cl  = float(row["closing_deferred"])
            except (TypeError, ValueError) as e:
                raise AssertionError(
                    f"DeferredWaterfall row {i} has non-numeric values: {e}"
                )
            computed_closing = op + bil - rec
            assert abs(computed_closing - cl) <= tol, (
                f"DeferredWaterfall invariant violation on row {i} "
                f"(product_line={row['product_line']}): "
                f"opening({op}) + billed({bil}) - recognized({rec}) = {computed_closing:.4f} "
                f"!= closing({cl:.4f}), diff={abs(computed_closing - cl):.6f}"
            )

    def test_summary_total_recognized_revenue(self):
        """Summary B2 must match oracle total recognized revenue (tol 0.01)."""
        wb    = load_workbook()
        ws    = wb["Summary"]
        truth = compute_oracle_truth()
        got_val = ws["B2"].value
        assert got_val is not None, "Summary B2 is empty; expected total recognized revenue"
        try:
            got = float(got_val)
        except (TypeError, ValueError):
            raise AssertionError(
                f"Summary B2 is not numeric: {got_val!r}"
            )
        expect = truth["total_recognized"]
        assert abs(got - expect) <= 0.01, (
            f"Summary B2 (period recognized revenue) mismatch: "
            f"expected {expect}, got {got}, diff={abs(got - expect):.4f}"
        )

    def test_summary_close_status_enum(self):
        """Summary C2 must be exactly one of Open, Closed, Held and match oracle truth."""
        wb    = load_workbook()
        ws    = wb["Summary"]
        truth = compute_oracle_truth()
        got   = ws["C2"].value
        assert got is not None, "Summary C2 is empty; expected close-status token"
        got_str = str(got).strip()
        assert got_str in VALID_CLOSE_STATUS, (
            f"Summary C2 close-status '{got_str}' is not one of {VALID_CLOSE_STATUS}"
        )
        expect = truth["overall_close_status"]
        assert got_str == expect, (
            f"Summary C2 close-status mismatch: expected '{expect}', got '{got_str}'"
        )

    def test_pause_applied_set(self):
        """Set of subscription_ids with pause_applied=True must match oracle truth exactly."""
        wb    = load_workbook()
        df    = read_sheet_df(wb, "RevRecBySubscription")
        truth = compute_oracle_truth()

        # Parse pause_applied column; accept True/False/true/false/TRUE/FALSE/1/0
        def parse_bool(v) -> bool:
            if isinstance(v, bool):
                return v
            if isinstance(v, (int, float)):
                return bool(v)
            if isinstance(v, str):
                return v.strip().lower() in ("true", "1", "yes")
            return False

        df["pause_applied_bool"] = df["pause_applied"].apply(parse_bool)
        got_paused = set(df[df["pause_applied_bool"]]["subscription_id"].tolist())
        expect_paused = truth["paused_sub_ids"]
        assert got_paused == expect_paused, (
            f"pause_applied set mismatch.\n"
            f"  Expected count: {len(expect_paused)}\n"
            f"  Got count:      {len(got_paused)}\n"
            f"  Missing:        {expect_paused - got_paused}\n"
            f"  Extra:          {got_paused - expect_paused}"
        )

    def test_exceptions_set(self):
        """Set of subscription_ids in Exceptions sheet must match oracle truth exactly."""
        wb    = load_workbook()
        df    = read_sheet_df(wb, "Exceptions")
        truth = compute_oracle_truth()
        got_exc    = set(df["subscription_id"].dropna().astype(str).tolist())
        expect_exc = truth["exception_sub_ids"]
        assert got_exc == expect_exc, (
            f"Exceptions subscription_id set mismatch.\n"
            f"  Expected count: {len(expect_exc)}\n"
            f"  Got count:      {len(got_exc)}\n"
            f"  Missing:        {expect_exc - got_exc}\n"
            f"  Extra:          {got_exc - expect_exc}"
        )

    def test_waterfall_recognized_by_product_line(self):
        """DeferredWaterfall recognized_in_period must match oracle per product line (tol 0.05)."""
        wb    = load_workbook()
        df    = read_sheet_df(wb, "DeferredWaterfall")
        truth = compute_oracle_truth()
        truth_wf = truth["waterfall"].set_index("product_line")
        tol = 0.05
        for _, row in df.iterrows():
            pl = row["product_line"]
            assert pl in truth_wf.index, (
                f"DeferredWaterfall has unexpected product_line {pl!r}"
            )
            try:
                got_rec = float(row["recognized_in_period"])
            except (TypeError, ValueError):
                raise AssertionError(
                    f"DeferredWaterfall.recognized_in_period for {pl!r} is non-numeric: "
                    f"{row['recognized_in_period']!r}"
                )
            expect_rec = float(truth_wf.loc[pl, "recognized_in_period"])
            assert abs(got_rec - expect_rec) <= tol, (
                f"DeferredWaterfall.recognized_in_period mismatch for product_line={pl!r}: "
                f"expected {expect_rec:.2f}, got {got_rec:.2f}, "
                f"diff={abs(got_rec - expect_rec):.4f}"
            )
        # Also confirm every oracle product_line is represented in the sheet
        got_pls = set(df["product_line"].dropna().astype(str).tolist())
        expect_pls = set(truth_wf.index.astype(str).tolist())
        assert got_pls == expect_pls, (
            f"DeferredWaterfall product_line set mismatch.\n"
            f"  Expected: {expect_pls}\n"
            f"  Got:      {got_pls}"
        )

    def test_amendments_sheet_shape_and_overlaps(self):
        """Amendments sheet: header row, row count = amendments.csv, and overlaps_pause set
        matches oracle clash-amendment set."""
        wb = load_workbook()
        df = read_sheet_df(wb, "Amendments")
        got_cols = list(df.columns)
        assert got_cols == AMENDMENTS_HEADERS, (
            f"Amendments header mismatch.\n"
            f"  Expected: {AMENDMENTS_HEADERS}\n"
            f"  Got:      {got_cols}"
        )

        # Row count should match amendments.csv
        src = pd.read_csv(DATA / "amendments.csv", dtype=str)
        assert len(df) == len(src), (
            f"Amendments row count mismatch: expected {len(src)}, got {len(df)}"
        )

        # overlaps_pause set must match the oracle's clash-amendment set
        subs    = pd.read_csv(DATA / "subscriptions.csv", dtype=str)
        amd_src = pd.read_csv(DATA / "amendments.csv",    dtype=str)
        paused_mask = subs["status"] == "paused"
        pause_windows: dict[str, tuple[int, int]] = {}
        for _, row in subs[paused_mask].iterrows():
            pause_windows[row["subscription_id"]] = (
                parse_day(row["pause_date"]), parse_day(row["resume_date"])
            )

        def _is_clash(row) -> bool:
            sid = row["subscription_id"]
            if sid not in pause_windows:
                return False
            return is_in_pause_window(
                pause_windows[sid][0], pause_windows[sid][1],
                parse_day(row["amendment_date"])
            )

        amd_src["is_clash"] = amd_src.apply(_is_clash, axis=1)
        expect_clash = set(amd_src[amd_src["is_clash"]]["amendment_id"].tolist())

        def _parse_bool(v) -> bool:
            if isinstance(v, bool):
                return v
            if isinstance(v, (int, float)):
                return bool(v)
            if isinstance(v, str):
                return v.strip().lower() in ("true", "1", "yes")
            return False

        df["overlaps_pause_bool"] = df["overlaps_pause"].apply(_parse_bool)
        got_clash = set(
            df[df["overlaps_pause_bool"]]["amendment_id"].dropna().astype(str).tolist()
        )
        assert got_clash == expect_clash, (
            f"Amendments.overlaps_pause set mismatch.\n"
            f"  Expected count: {len(expect_clash)}\n"
            f"  Got count:      {len(got_clash)}\n"
            f"  Missing:        {expect_clash - got_clash}\n"
            f"  Extra:          {got_clash - expect_clash}"
        )
