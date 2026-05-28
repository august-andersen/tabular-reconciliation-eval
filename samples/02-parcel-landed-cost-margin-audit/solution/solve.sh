#!/bin/bash
set -e

python3 <<'PYTHON_SCRIPT'
from __future__ import annotations

from pathlib import Path

import pandas as pd

DATA = Path("/root/data")
OUT  = Path("/root/landed_cost_audit.xlsx")

# ── load inputs ───────────────────────────────────────────────────────────────
parcels    = pd.read_csv(DATA / "parcels.csv")
lines      = pd.read_csv(DATA / "parcel_lines.csv")
surcharges = pd.read_csv(DATA / "carrier_surcharges.csv")
config_df  = pd.read_csv(DATA / "landed_cost_config.csv")

# ── parse config ──────────────────────────────────────────────────────────────
config: dict[str, float] = {
    row["config_key"]: float(row["config_value"])
    for _, row in config_df.iterrows()
}

duty_rate = config["duty_rate_default"]

# de-minimis thresholds keyed by country
deminimis: dict[str, float] = {
    k[len("deminimis_"):]: v
    for k, v in config.items()
    if k.startswith("deminimis_")
}

# ── ParcelLanded ──────────────────────────────────────────────────────────────
pl = parcels.copy()

# billable weight: max of actual vs dim_weight
pl["billable_weight_kg"] = pl[["actual_weight_kg", "dim_weight_kg"]].max(axis=1)

# de-minimis exemption
pl["deminimis_threshold"] = pl["destination_country"].map(deminimis)
pl["is_deminimis_exempt"] = pl["declared_value_usd"] < pl["deminimis_threshold"]

# duty
pl["duty_usd"] = pl.apply(
    lambda r: 0.0 if r["is_deminimis_exempt"] else round(r["declared_value_usd"] * duty_rate, 4),
    axis=1,
)

# surcharge per parcel
surcharge_totals = (
    surcharges.groupby("parcel_id")["amount_usd"]
    .sum()
    .rename("surcharge_usd")
)
pl = pl.merge(surcharge_totals, on="parcel_id", how="left")
pl["surcharge_usd"] = pl["surcharge_usd"].fillna(0.0)

# total landed cost
pl["total_landed_cost_usd"] = pl["declared_value_usd"] + pl["duty_usd"] + pl["surcharge_usd"]

# drop helper column
pl_out = pl[[
    "parcel_id", "shipment_date", "destination_country", "carrier",
    "declared_value_usd", "billable_weight_kg", "duty_usd", "surcharge_usd",
    "total_landed_cost_usd", "is_deminimis_exempt",
]].copy()

# ── SKUMargin ─────────────────────────────────────────────────────────────────
ln = lines.copy()

# cost basis per line  (unit_cost × quantity)
ln["line_cost_basis"] = ln["unit_cost_usd"] * ln["quantity"]

# parcel-level total cost basis for proportional allocation
parcel_cost_basis = (
    ln.groupby("parcel_id")["line_cost_basis"]
    .sum()
    .rename("parcel_cost_basis")
)
ln = ln.merge(parcel_cost_basis, on="parcel_id", how="left")

# join total_landed_cost_usd
ln = ln.merge(
    pl[["parcel_id", "total_landed_cost_usd"]],
    on="parcel_id",
    how="left",
)

# allocation
ln["allocated_landed_cost_usd"] = (
    ln["line_cost_basis"] / ln["parcel_cost_basis"] * ln["total_landed_cost_usd"]
)

# margin
ln["net_margin_usd"] = (
    (ln["sale_price_usd"] - ln["unit_cost_usd"]) * ln["quantity"]
    - ln["allocated_landed_cost_usd"]
)
ln["margin_pct"] = ln["net_margin_usd"] / (ln["sale_price_usd"] * ln["quantity"])

ln_out = ln[[
    "line_id", "parcel_id", "sku", "quantity", "unit_cost_usd", "sale_price_usd",
    "allocated_landed_cost_usd", "net_margin_usd", "margin_pct",
]].copy()

# ── DeMinimisExempt ───────────────────────────────────────────────────────────
exempt = pl[pl["is_deminimis_exempt"] == True][  # noqa: E712
    ["parcel_id", "destination_country", "declared_value_usd"]
].copy()
exempt = exempt.merge(
    pl[["parcel_id", "deminimis_threshold"]].rename(
        columns={"deminimis_threshold": "deminimis_threshold_usd"}
    ),
    on="parcel_id",
    how="left",
)
exempt_out = exempt[["parcel_id", "destination_country", "declared_value_usd", "deminimis_threshold_usd"]].copy()

# ── Summary ───────────────────────────────────────────────────────────────────
total_parcels           = int(len(pl_out))
total_sku_lines         = int(len(ln_out))
exempt_parcel_count     = int(exempt_out["parcel_id"].nunique())
total_duty_usd          = round(float(pl_out["duty_usd"].sum()), 4)
total_surcharge_usd     = round(float(pl_out["surcharge_usd"].sum()), 4)
total_landed_cost_usd   = round(float(pl_out["total_landed_cost_usd"].sum()), 4)
total_net_margin_usd    = round(float(ln_out["net_margin_usd"].sum()), 4)
total_sale_value        = float((ln["sale_price_usd"] * ln["quantity"]).sum())
overall_margin_pct      = round(total_net_margin_usd / total_sale_value, 8)

summary_out = pd.DataFrame([
    {"metric": "total_parcels",          "value": total_parcels},
    {"metric": "total_sku_lines",        "value": total_sku_lines},
    {"metric": "exempt_parcel_count",    "value": exempt_parcel_count},
    {"metric": "total_duty_usd",         "value": total_duty_usd},
    {"metric": "total_surcharge_usd",    "value": total_surcharge_usd},
    {"metric": "total_landed_cost_usd",  "value": total_landed_cost_usd},
    {"metric": "total_net_margin_usd",   "value": total_net_margin_usd},
    {"metric": "overall_margin_pct",     "value": overall_margin_pct},
])

# ── write workbook ────────────────────────────────────────────────────────────
with pd.ExcelWriter(OUT, engine="openpyxl") as writer:
    pl_out.to_excel(writer,     sheet_name="ParcelLanded",     index=False)
    ln_out.to_excel(writer,     sheet_name="SKUMargin",        index=False)
    exempt_out.to_excel(writer, sheet_name="DeMinimisExempt",  index=False)
    summary_out.to_excel(writer,sheet_name="Summary",          index=False)

PYTHON_SCRIPT
