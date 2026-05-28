#!/usr/bin/env python3
"""
Deterministic data generator for task 12-logistics-carrier-settlement-audit.

SEED = 42

Row counts:
  carriers              10   (C001 .. C010)
  carrier_invoices     500   (INV-0001 .. INV-0500)
  shipment_manifests  2000   (SHP-000001 .. SHP-002000)
  fuel_schedule          5   (one per service code)
  accessorials           8   (AC-01 .. AC-08, all rounding_method=bankers)

Design invariants:
  - Exactly 8 accessorial codes; all catalog rows have rounding_method=bankers.
  - ~30% of invoice lines carry 1-2 accessorial codes; the rest are empty.
  - Fuel factor is per-shipment (pulled from fuel_schedule by service_code).
  - Banker's rounding on individual accessorial charges before summation
    produces amounts that differ from standard (half-up) rounding on ~15% of
    invoice lines — enough to make rounding_method a meaningful differentiator.
  - Invoice claimed_amount is set to our computed payable ± a small injected
    delta for ~25% of invoices (DISPUTE_FRACTION), keeping ±0.02 threshold.
"""
from __future__ import annotations

import csv
import math
import random
from decimal import ROUND_HALF_EVEN, ROUND_HALF_UP, Decimal
from pathlib import Path

SEED = 42
rng = random.Random(SEED)

TARGET_DIR = Path("/root/data")

# ── counts ────────────────────────────────────────────────────────────────────
N_CARRIERS = 10
N_INVOICES = 500
N_MANIFESTS = 2000
N_SERVICE_CODES = 5
N_ACCESSORIAL_CODES = 8

# ~25% of invoices will have a claimed_amount that diverges from payable
DISPUTE_FRACTION = 0.25

BANKERS = "bankers"  # rounding_method literal in accessorials.csv


def bankers_round(x: Decimal, places: int = 2) -> Decimal:
    q = Decimal(10) ** -places
    return x.quantize(q, rounding=ROUND_HALF_EVEN)


def write_csv(path: Path, header: list[str], rows: list[list]) -> None:
    with open(path, "w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(header)
        writer.writerows(rows)


# ── carriers ─────────────────────────────────────────────────────────────────
CARRIER_NAMES = [
    "Apex Freight",
    "BlueLine Logistics",
    "Cascade Carriers",
    "Delta Transport",
    "Eagle Express",
    "FastLane Shipping",
    "Global Moves",
    "Harbor Freight Lines",
    "Interstate Cargo",
    "Jetway Distribution",
]


def build_carriers() -> list[str]:
    rows = []
    ids = []
    for i in range(1, N_CARRIERS + 1):
        cid = f"C{i:03d}"
        ids.append(cid)
        rows.append([cid, CARRIER_NAMES[i - 1]])
    write_csv(TARGET_DIR / "carriers.csv", ["carrier_id", "carrier_name"], rows)
    return ids


# ── fuel schedule ─────────────────────────────────────────────────────────────
SERVICE_CODES = ["GROUND", "EXPRESS", "FREIGHT", "LTL", "OVERNIGHT"]
FUEL_FACTORS = [8.5, 12.0, 6.75, 7.25, 15.0]


def build_fuel_schedule() -> dict[str, float]:
    rows = []
    schedule = {}
    for sc, ff in zip(SERVICE_CODES, FUEL_FACTORS):
        rows.append([sc, ff])
        schedule[sc] = ff
    write_csv(TARGET_DIR / "fuel_schedule.csv", ["service_code", "factor_pct"], rows)
    return schedule


# ── accessorials ─────────────────────────────────────────────────────────────
ACCESSORIAL_DESCRIPTIONS = [
    "Residential Delivery",
    "Lift Gate Service",
    "Inside Delivery",
    "Signature Required",
    "Saturday Delivery",
    "Oversize Handling",
    "Hazmat Fee",
    "Address Correction",
]

# Charges intentionally chosen so that x.xx5 values occur frequently,
# making banker's rounding differ from half-up rounding on many lines.
# These are per-unit charges applied once per invoice referencing the code.
ACCESSORIAL_CHARGES = [
    "4.255",  # rounds to 4.26 (bankers: 4.26 — last significant digit is 5 with preceding even 2)
    "7.835",  # rounds to 7.84 (bankers: 7.84 — preceding is 3 odd → rounds up)
    "12.145", # rounds to 12.14 (bankers: 12.14 — preceding is 4 even → rounds down)
    "3.565",  # rounds to 3.56 (bankers: 3.56 — preceding is 6 even → rounds down)
    "9.875",  # rounds to 9.88 (bankers: 9.88 — preceding is 7 odd → rounds up)
    "6.225",  # rounds to 6.22 (bankers: 6.22 — preceding is 2 even → rounds down)
    "15.495", # rounds to 15.50 (bankers: 15.50 — preceding is 9 odd → rounds up) -- actually 15.49 half-up rounds to 15.50, bankers: preceding digit of 9 is odd → up → 15.50, same
    "8.505",  # rounds to 8.50 (bankers: 8.50 — preceding is 0 even → rounds down)
]


def build_accessorials() -> dict[str, Decimal]:
    rows = []
    charges = {}
    for i in range(1, N_ACCESSORIAL_CODES + 1):
        code = f"AC-{i:02d}"
        desc = ACCESSORIAL_DESCRIPTIONS[i - 1]
        charge_str = ACCESSORIAL_CHARGES[i - 1]
        rows.append([code, desc, charge_str, BANKERS])
        charges[code] = Decimal(charge_str)
    write_csv(
        TARGET_DIR / "accessorials.csv",
        ["accessorial_code", "description", "charge", "rounding_method"],
        rows,
    )
    return charges


# ── invoices + manifests ──────────────────────────────────────────────────────
def build_invoices_and_manifests(
    carrier_ids: list[str],
    fuel_schedule: dict[str, float],
    accessorial_charges: dict[str, Decimal],
) -> None:
    acc_codes = sorted(accessorial_charges.keys())

    # Distribute manifests across invoices (2000 manifests / 500 invoices = 4 avg)
    # Use a distribution where most invoices get 3-5 manifests
    manifest_counts: list[int] = []
    total_assigned = 0
    for i in range(N_INVOICES):
        if i < N_INVOICES - 1:
            n = rng.randint(2, 6)
            manifest_counts.append(n)
            total_assigned += n
        else:
            # Last invoice gets whatever remains to hit exactly N_MANIFESTS
            remaining = N_MANIFESTS - total_assigned
            manifest_counts.append(max(1, remaining))

    # Determine which invoices are disputes (claimed ≠ payable)
    dispute_positions = set(
        rng.sample(range(N_INVOICES), int(N_INVOICES * DISPUTE_FRACTION))
    )

    invoice_rows = []
    manifest_rows = []
    manifest_counter = 1

    for idx in range(N_INVOICES):
        inv_id = f"INV-{idx + 1:04d}"
        carrier_id = rng.choice(carrier_ids)
        service_code = rng.choice(SERVICE_CODES)

        # Assign accessorial codes (empty string if none)
        # ~30% of invoices get 1 code, ~15% get 2 codes, rest get none
        r = rng.random()
        if r < 0.15:
            num_acc = 2
        elif r < 0.45:
            num_acc = 1
        else:
            num_acc = 0
        inv_acc_codes = rng.sample(acc_codes, num_acc) if num_acc > 0 else []
        accessorial_codes_str = " ".join(sorted(inv_acc_codes))

        # Build manifest rows for this invoice
        n_manifests = manifest_counts[idx]
        computed_base = Decimal("0")
        fuel_total = Decimal("0")

        for _ in range(n_manifests):
            shp_id = f"SHP-{manifest_counter:06d}"
            manifest_counter += 1
            base_charge = Decimal(str(round(rng.uniform(50.0, 800.0), 2)))
            # fuel_factor_pct from fuel_schedule by service code
            factor_pct = Decimal(str(fuel_schedule[service_code]))
            fuel_charge = (base_charge * factor_pct / Decimal("100")).quantize(
                Decimal("0.01"), rounding=ROUND_HALF_EVEN
            )
            manifest_rows.append(
                [inv_id, carrier_id, service_code, shp_id,
                 str(base_charge), str(factor_pct)]
            )
            computed_base += base_charge
            fuel_total += fuel_charge

        # Compute accessorial total using banker's rounding per charge
        acc_total = Decimal("0")
        for code in inv_acc_codes:
            raw_charge = accessorial_charges[code]
            rounded_charge = bankers_round(raw_charge, 2)
            acc_total += rounded_charge

        total_payable_raw = computed_base + fuel_total + acc_total
        total_payable = bankers_round(total_payable_raw, 2)

        # Set claimed_amount
        if idx in dispute_positions:
            # Inject a delta that pushes outside the $0.02 tolerance
            # Use +/- 0.05 to 0.50 so the difference is clear
            delta_sign = rng.choice([-1, 1])
            delta = Decimal(str(round(rng.uniform(0.05, 0.50), 2)))
            claimed_amount = total_payable + delta_sign * delta
            # Ensure claimed_amount is positive
            if claimed_amount <= 0:
                claimed_amount = total_payable + delta
        else:
            # Claimed matches payable exactly (no dispute)
            claimed_amount = total_payable

        invoice_rows.append(
            [carrier_id, inv_id, service_code,
             str(claimed_amount), accessorial_codes_str]
        )

    write_csv(
        TARGET_DIR / "carrier_invoices.csv",
        ["carrier_id", "invoice_id", "service_code", "claimed_amount", "accessorial_codes"],
        invoice_rows,
    )
    write_csv(
        TARGET_DIR / "shipment_manifests.csv",
        ["invoice_id", "carrier_id", "service_code", "shipment_id", "base_charge", "fuel_factor_pct"],
        manifest_rows,
    )


def main() -> None:
    TARGET_DIR.mkdir(parents=True, exist_ok=True)
    carrier_ids = build_carriers()
    fuel_schedule = build_fuel_schedule()
    accessorial_charges = build_accessorials()
    build_invoices_and_manifests(carrier_ids, fuel_schedule, accessorial_charges)


if __name__ == "__main__":
    main()
