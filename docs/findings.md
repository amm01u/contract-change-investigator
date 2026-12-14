# What changed in 200 selected NASA contracts?

These results cover the frozen `nasa-fy2025-v1` cohort, the first 200 distinct generated IDs in lexical order from the FY2025 discovery list. They cannot be extrapolated to all NASA spending. Obligations measure commitments, not payments or delivery. FY2025 selected the contracts. The analysis uses their full available histories and assigns actions to months by action date.

The observations are the December 1 baseline responses (`20261128T075845Z-ef7a866c9702`) and December 12 refresh (`20261212T210924Z-4b1c00a0ad31`), both in 2026. Each collection spans multiple requests. The comparison uses `net_obligations_v1` in [the verified publication described in Milestone 6](milestone-6.md).

## 1. One additional action explains the entire November increase

For November 2026, the baseline had 12 actions totaling **$1,650,181.21**. The refresh had 13 totaling **$2,207,436.64**. The signed increase was **+$557,255.43**, with **$0.00** unresolved.

The sole nonzero contribution came from contract **80AFRC25FA053**, modification **P00004**. The transaction was absent in the baseline and appears with a November 30 action date in the refresh. The baseline run started November 28, but the [baseline transaction page](../samples/real/baseline.json#L332) was retrieved December 1 at 21:13 UTC, after the action date. These observations establish neither a reporting delay nor a business reason for the change.

Evidence comes from `mart_report_change_bridge` and [row 5 in the later transaction extract](../samples/real/later.json#L385).

## 2. September 2025 had the largest monthly net commitment

In the December 12 observation, September 2025 ranked first among 27 observed action months from October 2024 through December 2026. Its 118 actions added $86,934,428.05 in positive obligations and included −$178,251.52 in negative obligations. Net commitments were **$86,756,176.53**. August 2025 ranked second at $38,680,339.96.

This ranking uses `mart_monthly_obligations` ordered by net obligations. The final month is incomplete and the contracts entered the cohort at different times. This comparison alone cannot establish a seasonal pattern.

## 3. INUTEQ accounted for 15.54% of positive obligations

Across the full October 2024 through December 2026 history observed December 12, INUTEQ, LLC (UEI `NBEWZB8LQ8Z5`) ranked first among 90 supplier groups. Its **$57,063,647.09** in positive obligations represented **15.54%** of the cohort's **$367,204,168.97** positive total. After −$416,083.95 in negative actions, its net obligations were **$56,647,563.14**.

The denominator in `mart_supplier_commitments` excludes negative actions so reductions do not inflate positive shares. Supplier assignments use the award metadata observed at collection. This figure describes only the selected contracts and cannot measure agency-wide supplier concentration.
