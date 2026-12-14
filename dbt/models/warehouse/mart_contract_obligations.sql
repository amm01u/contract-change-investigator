with transaction_totals as (
    select cohort_version, run_id, award_id, {{ obligation_totals() }}
    from {{ ref('fct_transaction_observations') }}
    group by cohort_version, run_id, award_id
)
select
    contracts.cohort_version,
    contracts.run_id,
    contracts.award_id,
    contracts.piid,
    coalesce(totals.transaction_count, 0) as transaction_count,
    coalesce(totals.missing_amount_count, 0) as missing_amount_count,
    totals.positive_obligations,
    totals.negative_obligations,
    totals.net_obligations
from {{ ref('dim_contract_history') }} as contracts
left join transaction_totals as totals using (cohort_version, run_id, award_id)
