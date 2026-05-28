I need the monthly 340B rebate reconciliation workbook done before the wholesaler clawback meeting on Wednesday.
Save it to /root/rebate_reconciliation.xlsx.

We're reconciling April 2026 dispensing for the covered entity. The compliance team needs to know:
which claims qualify for 340B pricing this month,
what we're owed in rebates per drug,
which claims had to be excluded under the duplicate-discount rule,
and a short summary the wholesaler's AR team will want for the meeting.

Everything you need is under /root/data:

- dispensing_claims.csv — every Rx the contract pharmacies dispensed last month
- eligible_patient_register.csv — the qualifying-patient roster the compliance team maintains, with effective windows
- medicaid_carve_out_list.csv — Medicaid managed-care plan IDs the duplicate-discount carve-out applies to
  (read the file's notes for the scoping rule — it's not a blanket deny-list, I'll explain why below)
- wholesaler_invoices.csv — ceiling price and WAC per NDC for the month, plus invoice IDs
- reference/output_layout_hint.csv — the workbook layout the compliance team's automated checker expects
  (sheet ordering and header rows)
- reference/disposition_codes.csv — the per-claim status tokens we want on the eligibility sheet

The layout file is load-bearing. Sheet names, sheet order, and header rows have to match it exactly,
because our QA bot keys off them. Status values on the eligibility sheet should come from the disposition codes file.

About the carve-out file:
the duplicate-discount rule under 340B says we can't claim a manufacturer rebate on a drug
that the state Medicaid program is already getting a rebate on.
In practice, only claims paid through specific Medicaid managed-care plans fall into that situation —
those plan IDs are what the carve-out file lists.
Commercial plans, cash-pay, Medicare, and even straight Medicaid fee-for-service that isn't in the carve-out list
are NOT subject to it. The applicability rule is spelled out in the file itself.

For eligibility:
a claim qualifies for 340B pricing when the patient is on the register,
the dispense date falls inside the patient's effective window,
and the payer program isn't one the carve-out scopes to.
If the carve-out scopes to the payer program, the claim goes on the exception list instead —
those are the ones we have to flag to the wholesaler so they back out the duplicate discount.
The carve-out check applies regardless of patient register status: if the payer program is in the
carve-out, the claim lands on the exception list even when the patient isn't on the register.

For the per-drug rebate roll-up, only eligible claims count.
The rebate on a claim is (WAC price − ceiling price) × dispensed quantity, summed per NDC.
The wholesaler invoice file gives you WAC and ceiling per NDC.

For the wholesaler reconciliation summary, the AR team wants a short metric-and-value table:
total claims processed, eligible claim count, count of duplicate-discount exceptions,
distinct NDCs that earned a rebate, and the total rebate dollars across all NDCs.

A couple of practical notes:
all dollar values should be stored as numbers, not strings;
round monetary totals to the cent;
and please don't reorder or rename the sheets — the layout file is what the checker uses.
