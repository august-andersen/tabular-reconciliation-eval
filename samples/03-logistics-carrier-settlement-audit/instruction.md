I need the monthly carrier settlement audit closed out before the AP run tomorrow morning. We have roughly 500 carrier invoice lines to reconcile against our internal shipment manifests. Once we know which invoices match our computed payable and which are out of tolerance, AP can process the clean ones and route the disputes to the carrier relations team.

Save the completed workbook to /root/carrier_settlement_audit.xlsx.

All source files are under /root/data:
- carrier_invoices.csv — carrier-claimed invoice lines with columns: carrier_id, invoice_id, service_code, claimed_amount, accessorial_codes (space-separated list of applicable accessorial codes; may be empty)
- shipment_manifests.csv — one row per shipment belonging to an invoice: invoice_id, carrier_id, service_code, shipment_id, base_charge, fuel_factor_pct
- fuel_schedule.csv — monthly fuel surcharge rate by service code: service_code, factor_pct
- accessorials.csv — accessorial charge catalog: accessorial_code, description, charge, rounding_method
- carriers.csv — carrier master: carrier_id, carrier_name

How we compute payable for each invoice line:

For each shipment row belonging to the invoice, calculate the fuel surcharge as base_charge multiplied by fuel_factor_pct divided by 100. The shipment subtotal is base_charge plus that fuel surcharge. Sum all shipment subtotals for the invoice; carry computed_base (sum of base_charge values) and fuel_surcharge (sum of per-shipment fuel amounts) as separate columns.

For accessorials, split the accessorial_codes field on spaces and look up each code in accessorials.csv. Apply the rounding_method column from that catalog row when rounding each individual charge amount before summing them. The rounding_method column carries the literal rounding convention to use — follow it exactly when computing each charge. The accessorial_total for the invoice line is the sum of those individually rounded amounts.

Total payable = computed_base + fuel_surcharge + accessorial_total, rounded to two decimal places using the same rounding convention from the accessorials catalog. An invoice line is in dispute when the absolute difference between claimed_amount and total_payable exceeds $0.02.

If an invoice in carrier_invoices.csv has no matching shipment rows in the manifest, its computed_base, fuel_surcharge, and accessorial_total are zero.

The workbook needs four sheets in this exact order — the names are checked by our automated system:
- CarrierSummary
- InvoiceDetail
- Variances
- AccessorialBreakdown

One formatting note because the AP system reads these headers programmatically: column labels must appear exactly as listed below, starting at row 1 of each sheet.

CarrierSummary — one row per carrier, sorted by carrier_id ascending:
carrier_id, carrier_name, invoice_count, total_claimed, total_payable, net_variance

InvoiceDetail — one row per invoice line, sorted by invoice_id ascending:
invoice_id, carrier_id, service_code, claimed_amount, computed_base, fuel_surcharge, accessorial_total, total_payable, variance, status

In the status column, write DISPUTE when the absolute variance exceeds $0.02, otherwise write SETTLED.

Variances — only the DISPUTE rows, sorted by invoice_id ascending:
invoice_id, carrier_id, claimed_amount, total_payable, variance

AccessorialBreakdown — one row per accessorial code that appears anywhere across the invoices, sorted by accessorial_code ascending:
accessorial_code, description, line_count, total_charged

For CarrierSummary: total_payable is the sum of per-invoice total_payable values for that carrier; net_variance is total_claimed minus total_payable; invoice_count is the number of invoice lines for that carrier.
For AccessorialBreakdown: line_count is the number of invoice lines referencing that accessorial code; total_charged is the sum of the individually rounded charge amounts for that code across all such invoice lines.

The variance column in InvoiceDetail and Variances is claimed_amount minus total_payable (carrier amount minus our computed amount; positive means the carrier billed us more than we owe).

All carriers present in carrier_invoices.csv must appear in CarrierSummary even if their invoices are all in dispute. All accessorial codes referenced in any invoice must appear in AccessorialBreakdown even if they appear on only one line.

Make sure all monetary and count values are stored as real numbers in the cells, not as text strings.
