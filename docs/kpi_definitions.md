# KPI definitions

All monetary amounts are in INR. "Month" = calendar month; portfolio snapshots are taken at month-end.
Source tables: `marts.fct_loan_monthly` (loan × month) and `marts.fct_repayment` (one row per accepted payment).

## Portfolio at risk (PAR30, PAR90)

```
PAR30(t) = Σ outstanding_principal(i, t)  where days_past_due(i, t) > 30
           ──────────────────────────────────────────────────────────────
                     Σ outstanding_principal(i, t)  over all loans i reporting at t

PAR90(t) = same, with days_past_due(i, t) > 90
```

- `days_past_due` = days between month-end and the due date of the oldest unpaid instalment (FIFO).
- The entire outstanding principal of a delinquent loan counts as at-risk, not only the overdue instalment.
- Loans written off (`DPD > 360`) or fully repaid leave the active reporting denominator.
- Model: `kpi.kpi_par` (month × branch × product × segment; additive numerators and denominators preserved for exact roll-ups).

## Collection efficiency

```
Collection efficiency (vs scheduled due)(t) = Σ amount_paid(i, t)
                                              ──────────────────────────────────────────────
                                              Σ instalment_due(i, t)

Total collection efficiency (incl. arrears)(t) = Σ amount_paid(i, t)
                                                 ───────────────────────────────────────────
                                                 Σ (instalment_due(i, t) + overdue_opening(i, t))
```

- **Scheduled-demand CE** compares total cash collected (including recovered arrears) against current-month scheduled instalments, so branches recovering prior arrears can exceed 100%.
- **Total-demand CE** includes opening arrears in the denominator and is bounded within `[0%, 100%]`.
- Months with missing source data (`BR18`, Aug-2024) are left null rather than set to 0%.
- Model: `kpi.kpi_collection_efficiency` (month × branch × product × segment).

## Repayment vintage curve

```
Vintage(c, m) = Σ principal repaid by loans of cohort c from disbursement through months-on-book m
                ─────────────────────────────────────────────────────────────────────────────────
                Σ loan_amount disbursed to cohort c
```

- Cohort `c` = calendar disbursement month; `m` = months since disbursement (first instalment month = 1).
- Monthly principal repaid = previous outstanding principal − current outstanding principal.
- Measured on principal rather than total cash collected so interest charges do not push curves above 100%.
- Model: `kpi.kpi_vintage` (cohort × months on book); dynamically sliceable by branch, product, and segment from `marts.fct_loan_monthly`.

## Digital share of collections & growth

```
Digital share by value(t) = Σ amount_inr where channel ∈ {UPI, BANK_TRANSFER}  /  Σ amount_inr(t)
Digital share by count(t) = count where channel ∈ {UPI, BANK_TRANSFER}         /  count(t)

Share MoM growth(t)  = share(t) / share(t − 1)  − 1      Share YoY growth(t)  = share(t) / share(t − 12)  − 1
Volume MoM growth(t) = dig(t)   / dig(t − 1)    − 1      Volume YoY growth(t) = dig(t)   / dig(t − 12)    − 1
```

- Both share growth (relative change in digital share) and digital collection volume growth (relative change in digital INR value and transaction count) are reported.
- YoY metrics begin in Feb-2024 once 12 prior months exist; orphan payments (`qa.qa_quarantined_repayments`) are excluded.
- Model: `kpi.kpi_digital_share` (month).

## Average payment size by channel

```
Avg payment size(channel, t) = Σ amount_inr via channel in t  /  number of accepted payments via channel in t
```

- Cash amounts arrive in paise from the branch cash system and are converted to INR (`/ 100`) in `staging.stg_repayments`.
- Multi-month averages always aggregate `Σ value / Σ count` rather than averaging monthly averages.
- Model: `kpi.kpi_payment_size_by_channel` (month × channel).
