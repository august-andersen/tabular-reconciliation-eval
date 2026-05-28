#!/usr/bin/env python3
"""
Deterministic data generator for task 10-parcel-landed-cost-margin-audit.

SEED = 42
Counts:
  parcels              700  (one month of international shipments)
  parcel_lines       ~2000  (2-4 SKU lines per parcel, exact: computed)
  fx_rates            ~90   (3 currencies × 30 days)
  carrier_surcharges  ~420  (60 % of parcels have ≥1 surcharge)
  landed_cost_config    20  (de-minimis per country + dim factor per carrier + duty)

Defects / traps injected for difficulty:
  - dim_weight_kg > actual_weight_kg for ~40 % of parcels → billable weight flips
  - ~15 % of parcels are de-minimis exempt (declared_value < threshold)
  - 3 destination currencies (GBP, EUR, CAD) with daily FX variation
    (duty declared in USD already in this dataset; FX is present for agents
     who mistakenly try to re-convert, or who need it for a variant task)
  - Surcharge allocation must be proportional to line cost; rounding differs per line
"""
from __future__ import annotations

import csv
import random
from pathlib import Path

SEED = 42
rng = random.Random(SEED)

TARGET_DIR = Path("/root/data")

# ── configuration constants ──────────────────────────────────────────────────
CARRIERS = ["DHL", "FedEx", "UPS", "PostNL"]
# dim-weight divisors (cm³/kg) — stored in landed_cost_config.csv
DIM_FACTORS: dict[str, float] = {
    "DHL":    5000.0,
    "FedEx":  5000.0,
    "UPS":    6000.0,
    "PostNL": 4000.0,
}

# destination countries + de-minimis USD thresholds + local currencies
COUNTRIES: dict[str, dict] = {
    "US":  {"threshold": 800.0,  "currency": "USD"},
    "GB":  {"threshold": 135.0,  "currency": "GBP"},
    "DE":  {"threshold": 150.0,  "currency": "EUR"},
    "CA":  {"threshold": 20.0,   "currency": "CAD"},
    "AU":  {"threshold": 1000.0, "currency": "USD"},  # AUD but declared in USD for simplicity
    "JP":  {"threshold": 10000.0,"currency": "USD"},  # JPY; declared in USD
}

DUTY_RATE_DEFAULT = 0.08  # 8 % flat duty rate on declared value

N_PARCELS = 700
SURCHARGE_TYPES = ["fuel_surcharge", "remote_area", "oversize", "signature_required"]

# ── helpers ──────────────────────────────────────────────────────────────────
def write_csv(path: Path, fieldnames: list[str], rows: list[dict]) -> None:
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        w.writerows(rows)


def random_date_in_month() -> str:
    """Returns a date string in 2025-04 (April 2025 = 'last month' if today is May 2026)."""
    day = rng.randint(1, 30)
    return f"2025-04-{day:02d}"


# ── build landed_cost_config.csv ─────────────────────────────────────────────
def build_config() -> None:
    rows = []
    # de-minimis thresholds per country
    for country, info in COUNTRIES.items():
        rows.append({"config_key": f"deminimis_{country}", "config_value": str(info["threshold"])})
    # dim-weight divisors per carrier
    for carrier, factor in DIM_FACTORS.items():
        rows.append({"config_key": f"dimfactor_{carrier}", "config_value": str(factor)})
    # flat duty rate
    rows.append({"config_key": "duty_rate_default", "config_value": str(DUTY_RATE_DEFAULT)})
    write_csv(TARGET_DIR / "landed_cost_config.csv", ["config_key", "config_value"], rows)


# ── build fx_rates.csv ────────────────────────────────────────────────────────
def build_fx_rates() -> None:
    """Daily FX for GBP, EUR, CAD across April 2025 (30 days)."""
    base_rates = {"GBP": 1.27, "EUR": 1.09, "CAD": 0.74}
    rows = []
    for day in range(1, 31):
        date_str = f"2025-04-{day:02d}"
        for currency, base in base_rates.items():
            # small daily variation ±2 %
            rate = round(base + rng.uniform(-0.025, 0.025), 6)
            rows.append({"rate_date": date_str, "currency_code": currency, "usd_per_unit": rate})
    write_csv(TARGET_DIR / "fx_rates.csv", ["rate_date", "currency_code", "usd_per_unit"], rows)


# ── build parcels.csv ─────────────────────────────────────────────────────────
def build_parcels() -> list[dict]:
    country_list = list(COUNTRIES.keys())
    rows = []
    for i in range(1, N_PARCELS + 1):
        parcel_id = f"PCL-{i:04d}"
        shipment_date = random_date_in_month()
        destination_country = rng.choice(country_list)
        carrier = rng.choice(CARRIERS)
        declared_value_usd = round(rng.uniform(5.0, 1200.0), 2)
        actual_weight_kg = round(rng.uniform(0.2, 30.0), 3)

        # Inject dim-weight > actual for ~40 % of parcels
        if rng.random() < 0.40:
            # dim-weight will be larger: simulate a large but light box
            # dim_weight = L*W*H / divisor; we just store the computed kg directly
            dim_weight_kg = round(actual_weight_kg * rng.uniform(1.2, 3.5), 3)
        else:
            dim_weight_kg = round(actual_weight_kg * rng.uniform(0.4, 0.98), 3)

        rows.append({
            "parcel_id": parcel_id,
            "shipment_date": shipment_date,
            "destination_country": destination_country,
            "carrier": carrier,
            "declared_value_usd": declared_value_usd,
            "actual_weight_kg": actual_weight_kg,
            "dim_weight_kg": dim_weight_kg,
        })
    write_csv(
        TARGET_DIR / "parcels.csv",
        ["parcel_id", "shipment_date", "destination_country", "carrier",
         "declared_value_usd", "actual_weight_kg", "dim_weight_kg"],
        rows,
    )
    return rows


# ── build parcel_lines.csv ────────────────────────────────────────────────────
def build_parcel_lines(parcel_rows: list[dict]) -> list[dict]:
    """2–4 SKU lines per parcel."""
    SKUS = [f"SKU-{j:04d}" for j in range(1, 201)]
    rows = []
    line_counter = 1
    for parcel in parcel_rows:
        n_lines = rng.randint(2, 4)
        for _ in range(n_lines):
            sku = rng.choice(SKUS)
            quantity = rng.randint(1, 8)
            unit_cost_usd = round(rng.uniform(2.0, 150.0), 2)
            # sale price is cost × markup (1.2 – 3.5)
            sale_price_usd = round(unit_cost_usd * rng.uniform(1.20, 3.50), 2)
            rows.append({
                "line_id": f"LN-{line_counter:05d}",
                "parcel_id": parcel["parcel_id"],
                "sku": sku,
                "quantity": quantity,
                "unit_cost_usd": unit_cost_usd,
                "sale_price_usd": sale_price_usd,
            })
            line_counter += 1
    write_csv(
        TARGET_DIR / "parcel_lines.csv",
        ["line_id", "parcel_id", "sku", "quantity", "unit_cost_usd", "sale_price_usd"],
        rows,
    )
    return rows


# ── build carrier_surcharges.csv ──────────────────────────────────────────────
def build_carrier_surcharges(parcel_rows: list[dict]) -> None:
    """~60 % of parcels have 1–2 surcharges."""
    rows = []
    for parcel in parcel_rows:
        if rng.random() < 0.60:
            n_surcharges = rng.randint(1, 2)
            chosen = rng.sample(SURCHARGE_TYPES, n_surcharges)
            for charge_type in chosen:
                amount = round(rng.uniform(1.50, 25.00), 2)
                rows.append({
                    "parcel_id": parcel["parcel_id"],
                    "charge_type": charge_type,
                    "amount_usd": amount,
                })
    write_csv(
        TARGET_DIR / "carrier_surcharges.csv",
        ["parcel_id", "charge_type", "amount_usd"],
        rows,
    )


# ── main ──────────────────────────────────────────────────────────────────────
def main() -> None:
    TARGET_DIR.mkdir(parents=True, exist_ok=True)
    build_config()
    build_fx_rates()
    parcel_rows = build_parcels()
    build_parcel_lines(parcel_rows)
    build_carrier_surcharges(parcel_rows)


if __name__ == "__main__":
    main()
