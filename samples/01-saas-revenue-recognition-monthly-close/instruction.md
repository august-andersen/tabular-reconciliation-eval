We need the November 2024 revenue recognition close package ready for the controller's sign-off by Friday.

The auditor wants a single workbook that ties the subscription roster, billing events, deferred-revenue rollforward, and contract amendments into a clean ASC-606 close package. Save the workbook to /root/revrec_close_november.xlsx.

All input files are under /root/data:
- subscriptions.csv — ~400 active subscriptions with contract terms:
  subscription_id, customer_id, arr, product_line, billing_frequency, contract_start, status, pause_date, resume_date
- billing_events.csv — ~1,200 invoice, credit, and refund events during November:
  event_id, subscription_id, event_type, event_date, amount
- amendments.csv — ~60 contract amendments (upgrades and downgrades) executed this period:
  amendment_id, subscription_id, amendment_type, old_arr, new_arr, amendment_date
- deferred_balance_opening.csv — each subscription's opening deferred-revenue balance as of October 31:
  subscription_id, opening_deferred_balance
- recognition_rules.csv — the full ASC-606 rule table covering recognition and deferred treatment per condition; this is the authoritative policy reference for all recognition decisions in this close
- chart_of_accounts.csv — GL account mapping by product line: product_line, revenue_gl, deferred_gl

The period covers 2024-11-01 through 2024-11-30 (30 days). A handful of subscriptions were paused
mid-period under our standard credit-and-resume policy: recognition halts on the pause date, the deferred balance is held without change, and there is no straight-line proration across the pause window.

For everything else — amendment treatment, exception conditions, override precedence — consult
recognition_rules.csv directly.

The workbook must have exactly five sheets in this order. Sheet names are checked by our automated close process, so please make sure they are exact.

**Sheet 1 — Summary**
The period-level rollup the controller signs.
Row 1 headers: metric, period_recognized_revenue, close_status
Row 2 values: a period label, total recognized revenue for November (float, 2 dp), and the close-status token.
The close-status token must be exactly one of: Open, Closed, Held
Use Open if any subscription remains held pending review; Closed when the period reconciles cleanly.

**Sheet 2 — RevRecBySubscription**
One row per subscription showing what was recognized in the period.
Column headers in this order:
subscription_id, customer_id, product_line, arr, recognized_revenue, pause_applied, close_status
recognized_revenue is the amount recognized in November (float, 2 dp).
pause_applied is True or False. Per-subscription close_status is Open, Closed, or Held.

**Sheet 3 — DeferredWaterfall**
The deferred-revenue rollforward that ties to the balance sheet, aggregated by product line.
Column headers in this order:
product_line, opening_deferred, billed_in_period, recognized_in_period, closing_deferred
All values are floats rounded to 2 decimal places.
The row-level invariant must hold: opening_deferred + billed_in_period − recognized_in_period = closing_deferred.
The controller will verify this tie-out independently, so the arithmetic must reconcile exactly.

**Sheet 4 — Amendments**
One row per amendment from amendments.csv.
Column headers in this order:
amendment_id, subscription_id, amendment_type, old_arr, new_arr, amendment_date, overlaps_pause
overlaps_pause is True if the amendment_date falls within that subscription's pause window, otherwise False.

**Sheet 5 — Exceptions**
Subscriptions flagged for CFO review because their recognition treatment cannot be finalized automatically.
Column headers in this order:
subscription_id, exception_reason, close_status
Include every subscription whose amendment date overlaps its pause window.
exception_reason for these rows is amendment_overlaps_pause_window. close_status is Held.

Store all monetary values as real numbers in the cells, not as strings.
