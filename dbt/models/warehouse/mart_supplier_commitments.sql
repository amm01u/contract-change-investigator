with supplier_totals as (
    select cohort_version, run_id, supplier_key, {{ obligation_totals() }}
    from {{ ref('fct_transaction_observations') }}
    group by cohort_version, run_id, supplier_key
),
with_denominator as (
    select *, sum(positive_obligations) over (partition by cohort_version, run_id) as cohort_positive_obligations
    from supplier_totals
)
select
    totals.cohort_version,
    totals.run_id,
    'lifetime' as reporting_period,
    totals.supplier_key,
    suppliers.supplier_uei,
    suppliers.display_name,
    totals.transaction_count,
    totals.missing_amount_count,
    totals.positive_obligations,
    totals.negative_obligations,
    totals.net_obligations,
    totals.cohort_positive_obligations,
    cast(totals.positive_obligations / nullif(totals.cohort_positive_obligations, 0)
         as decimal(18, 12)) as positive_obligation_share
from with_denominator as totals
join {{ ref('dim_supplier') }} as suppliers using (cohort_version, run_id, supplier_key)
