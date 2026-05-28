#!/bin/bash
set -e

python3 <<'PYTHON_SCRIPT'
from __future__ import annotations

from decimal import ROUND_HALF_EVEN, Decimal
from pathlib import Path

import pandas as pd

DATA = Path("/root/data")
OUT  = Path("/root/carrier_settlement_audit.xlsx")

DISPUTE_THRESHOLD = Decimal("0.02")
TWO   = Decimal("0.01")  # quantize target for 2 dp


def bankers_round(x: Decimal) -> Decimal:
    return x.quantize(TWO, rounding=ROUND_HALF_EVEN)


# ── load tables ───────────────────────────────────────────────────────────────
carriers   = pd.read_csv(DATA / "carriers.csv",           dtype=str)
invoices   = pd.read_csv(DATA / "carrier_invoices.csv",   dtype=str)
manifests  = pd.read_csv(DATA / "shipment_manifests.csv", dtype=str)
accessorials = pd.read_csv(DATA / "accessorials.csv",     dtype=str)

# Build lookup dicts
carrier_name_map: dict[str, str] = dict(
    zip(carriers["carrier_id"], carriers["carrier_name"])
)
acc_charge_map: dict[str, Decimal] = {
    row["accessorial_code"]: Decimal(row["charge"])
    for _, row in accessorials.iterrows()
}
acc_desc_map: dict[str, str] = dict(
    zip(accessorials["accessorial_code"], accessorials["description"])
)

# ── compute per-invoice payable ───────────────────────────────────────────────
# Group manifests by invoice_id for fast lookup
manifest_groups = manifests.groupby("invoice_id")

invoice_detail_rows: list[dict] = []
# Accumulate accessorial stats
acc_line_counts: dict[str, int]    = {}
acc_total_charged: dict[str, Decimal] = {}

for _, inv_row in invoices.iterrows():
    inv_id      = inv_row["invoice_id"]
    carrier_id  = inv_row["carrier_id"]
    svc_code    = inv_row["service_code"]
    claimed_amt = Decimal(inv_row["claimed_amount"])
    acc_codes_raw = str(inv_row["accessorial_codes"]) if pd.notna(inv_row["accessorial_codes"]) else ""
    acc_codes = [c.strip() for c in acc_codes_raw.split() if c.strip()]

    # Shipment-level aggregation
    computed_base  = Decimal("0")
    fuel_surcharge = Decimal("0")

    if inv_id in manifest_groups.groups:
        grp = manifest_groups.get_group(inv_id)
        for _, mrow in grp.iterrows():
            base    = Decimal(mrow["base_charge"])
            factor  = Decimal(mrow["fuel_factor_pct"])
            fuel    = bankers_round(base * factor / Decimal("100"))
            computed_base  += base
            fuel_surcharge += fuel

    # Accessorial total
    accessorial_total = Decimal("0")
    for code in acc_codes:
        raw_charge     = acc_charge_map[code]
        rounded_charge = bankers_round(raw_charge)
        accessorial_total += rounded_charge
        acc_line_counts[code]    = acc_line_counts.get(code, 0) + 1
        acc_total_charged[code]  = acc_total_charged.get(code, Decimal("0")) + rounded_charge

    total_payable_raw = computed_base + fuel_surcharge + accessorial_total
    total_payable     = bankers_round(total_payable_raw)

    variance = claimed_amt - total_payable
    status   = "DISPUTE" if abs(variance) > DISPUTE_THRESHOLD else "SETTLED"

    invoice_detail_rows.append({
        "invoice_id":       inv_id,
        "carrier_id":       carrier_id,
        "service_code":     svc_code,
        "claimed_amount":   float(claimed_amt),
        "computed_base":    float(computed_base),
        "fuel_surcharge":   float(fuel_surcharge),
        "accessorial_total": float(accessorial_total),
        "total_payable":    float(total_payable),
        "variance":         float(variance),
        "status":           status,
    })

detail_df = pd.DataFrame(invoice_detail_rows).sort_values("invoice_id").reset_index(drop=True)

# ── CarrierSummary ────────────────────────────────────────────────────────────
summary_rows = []
for cid in sorted(carriers["carrier_id"].tolist()):
    cname  = carrier_name_map[cid]
    subset = detail_df[detail_df["carrier_id"] == cid]
    inv_count      = len(subset)
    total_claimed  = round(float(subset["claimed_amount"].sum()), 2)
    total_payable  = round(float(subset["total_payable"].sum()), 2)
    net_variance   = round(total_claimed - total_payable, 2)
    summary_rows.append({
        "carrier_id":    cid,
        "carrier_name":  cname,
        "invoice_count": inv_count,
        "total_claimed": total_claimed,
        "total_payable": total_payable,
        "net_variance":  net_variance,
    })
summary_df = pd.DataFrame(summary_rows)

# ── Variances ─────────────────────────────────────────────────────────────────
variances_df = (
    detail_df[detail_df["status"] == "DISPUTE"]
    [["invoice_id", "carrier_id", "claimed_amount", "total_payable", "variance"]]
    .copy()
    .sort_values("invoice_id")
    .reset_index(drop=True)
)

# ── AccessorialBreakdown ──────────────────────────────────────────────────────
acc_rows = []
for code in sorted(acc_line_counts.keys()):
    acc_rows.append({
        "accessorial_code": code,
        "description":      acc_desc_map[code],
        "line_count":       acc_line_counts[code],
        "total_charged":    round(float(acc_total_charged[code]), 2),
    })
acc_df = pd.DataFrame(acc_rows) if acc_rows else pd.DataFrame(
    columns=["accessorial_code", "description", "line_count", "total_charged"]
)

# ── write workbook ────────────────────────────────────────────────────────────
with pd.ExcelWriter(OUT, engine="openpyxl") as writer:
    summary_df.to_excel(writer, sheet_name="CarrierSummary",      index=False)
    detail_df.to_excel(writer,  sheet_name="InvoiceDetail",       index=False)
    variances_df.to_excel(writer, sheet_name="Variances",         index=False)
    acc_df.to_excel(writer,     sheet_name="AccessorialBreakdown", index=False)

print(f"Written: {OUT}")
print(f"  CarrierSummary rows:      {len(summary_df)}")
print(f"  InvoiceDetail rows:       {len(detail_df)}")
print(f"  Variances (disputes):     {len(variances_df)}")
print(f"  AccessorialBreakdown rows:{len(acc_df)}")

PYTHON_SCRIPT
