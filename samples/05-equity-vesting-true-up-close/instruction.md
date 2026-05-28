I need the quarterly equity close workbook for Q1 2026. Save it to
/root/equity_close_workbook.xlsx. The cap-table delta sheet goes to the
board package Friday, so this has to be reconciled end-to-end before then.

Reporting quarter is January 1 through March 31, 2026. We're a pre-IPO
company with roughly 380 active grants. Standard quarterly true-up: for
each grant, figure out how many shares vested during the quarter and roll
that through the downstream sheets finance, legal, and payroll consume.

All inputs are under /root/data:
- grant_agreements.csv — active grants: grant identifier, employee, grant
  date, type (NSO/ISO/RSU), shares granted, and jurisdiction
- vesting_schedules.csv — per-grant vesting parameters (start, cliff, rate)
- event_log.csv — the quarter's HRIS events: terminations, LOAs, milestone
  accelerations
- grant_date_fair_value.csv — ASC 718 grant-date fair value per grant, USD/sh
- withholding_assumptions.csv — payroll withholding rates by jurisdiction

Two reference files under /root/data/reference are load-bearing:
- vesting_basis_codes.csv — catalog of the vesting code conventions used in
  vesting_schedules.csv. Read this carefully before computing anything; the
  schedule rows reference codes from this catalog and you need the
  interpretation column to apply each one correctly.
- equity_close_template.csv — workbook layout: sheets the close needs and
  which columns appear on each sheet, in order. Follow it exactly; sheet
  names and column headers feed downstream automation, so don't rename or
  reorder them.

For the per-grant vesting work: apply each grant's vesting parameters per
its schedule to figure out shares vested during the quarter, honoring the
cliff (no shares credited before the cliff date; on the cliff date the full
pre-cliff accrual credits in one lump). After the cliff, vesting continues
straight-line per the schedule. Cap each grant at its total shares_granted.
The cumulative column on the vesting detail sheet is the running total of
shares vested from vesting start through quarter end, not just this quarter.

For event handling: terminations forfeit any unvested balance as of the
termination date and zero out the terminated employee's vesting-this-quarter.
The forfeiture sheet lists each terminated employee's grants with the
unvested share count being forfeited. Leaves of absence and milestone
accelerations go on the 409A register for legal but do not change vesting
math for this close; the register mirrors the event log one-for-one.

For the cap-table delta sheet: roll up net shares vested this quarter by
employee_id, post-forfeiture. Only include employees with a positive net
delta. This is what gets compared against the prior quarter's cap table to
confirm share counts moved correctly.

For RSU withholding: only RSU grants are net-settled, and only for grants
that vested this quarter. The taxable amount is the vested shares times the
grant-date fair value. Tax due combines the supplemental rate and the social
rate for the employee's jurisdiction. List every RSU grant that vested —
payroll wants the full schedule.

For the Summary sheet: column A holds the label, column B holds the value,
one per row. Include the total shares vested this quarter (integer), the
ASC 718 stock-compensation accrual in USD (vested shares this quarter times
grant-date fair value, summed across all grants), the total withholding due
in USD, and the overall close status token in B1. The materiality threshold
for the status token is documented in the template file.

Formatting notes since the downstream checker is strict: numeric cells as
real numbers (not strings); dates as ISO 8601; one row per grant on the
vesting detail; one row per terminated grant on the forfeiture sheet; one
row per employee on the cap-table delta; sheets sorted by natural key.
