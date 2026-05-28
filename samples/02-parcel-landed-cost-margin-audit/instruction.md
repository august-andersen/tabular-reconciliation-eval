I need the landed-cost margin audit for last month's international parcel shipments. Save the
workbook to /root/landed_cost_audit.xlsx.

All input files are under /root/data:
- parcels.csv — one row per parcel: parcel_id, shipment_date, destination_country,
  carrier, declared_value_usd, actual_weight_kg, dim_weight_kg
- parcel_lines.csv — one row per SKU in each parcel: line_id, parcel_id, sku,
  quantity, unit_cost_usd, sale_price_usd
- fx_rates.csv — daily rates: rate_date, currency_code, usd_per_unit. Currency reference for the reporting period; the parcels and config thresholds are denominated as documented in their respective columns.
- carrier_surcharges.csv — accessorial charges: parcel_id, charge_type, amount_usd
- landed_cost_config.csv — reference table: config_key, config_value. Keys present are
  de_minimis thresholds keyed by destination_country (e.g. config_key=deminimis_US),
  dim-weight divisors keyed by carrier (e.g. config_key=dimfactor_DHL), and the import
  duty rate (config_key=duty_rate_default).

The workbook needs four sheets in this order. Sheet names must match exactly.

Sheet 1: ParcelLanded
One row per parcel. Columns:
parcel_id, shipment_date, destination_country, carrier, declared_value_usd,
billable_weight_kg, duty_usd, surcharge_usd, total_landed_cost_usd, is_deminimis_exempt

billable_weight_kg is whichever of actual_weight_kg or dim_weight_kg is greater.
duty_usd applies the duty rate from landed_cost_config.csv to declared_value_usd,
and is set to 0 for parcels where is_deminimis_exempt is True.
is_deminimis_exempt is True when declared_value_usd is below the destination country's
de-minimis threshold from landed_cost_config.csv, otherwise False.
surcharge_usd is the sum of all carrier_surcharges rows for that parcel.
total_landed_cost_usd = declared_value_usd + duty_usd + surcharge_usd.

Sheet 2: SKUMargin
One row per parcel-line. Columns:
line_id, parcel_id, sku, quantity, unit_cost_usd, sale_price_usd,
allocated_landed_cost_usd, net_margin_usd, margin_pct

Allocate each parcel's total_landed_cost_usd to its lines in proportion to each line's
share of that parcel's total unit_cost_usd * quantity.
net_margin_usd = (sale_price_usd - unit_cost_usd) * quantity - allocated_landed_cost_usd.
margin_pct = net_margin_usd / (sale_price_usd * quantity).

Sheet 3: DeMinimisExempt
One row per exempt parcel. Columns:
parcel_id, destination_country, declared_value_usd, deminimis_threshold_usd

Sheet 4: Summary
A key-value table. Columns: metric, value. Rows in this order:
total_parcels, total_sku_lines, exempt_parcel_count, total_duty_usd,
total_surcharge_usd, total_landed_cost_usd, total_net_margin_usd, overall_margin_pct

overall_margin_pct = total_net_margin_usd / sum of (sale_price_usd * quantity) across all lines.

All monetary and percentage values must be stored as real numbers, not text.
