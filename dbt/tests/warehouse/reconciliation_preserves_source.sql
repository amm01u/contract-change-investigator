with expected as (
    select a.cohort_version, a.run_id, a.award_id, a.reported_obligation,
        a.api_transaction_count, count(t.transaction_id) as transaction_count,
        sum(t.signed_obligation) as net_obligations,
        sum(t.signed_obligation) - a.reported_obligation as difference
    from {{ ref('stg_award_observations') }} as a
    left join {{ ref('stg_transaction_observations') }} as t using (cohort_version, run_id, award_id)
    group by a.cohort_version, a.run_id, a.award_id, a.reported_obligation, a.api_transaction_count
),
actual as (
    select cohort_version, run_id, award_id, reported_obligation, api_transaction_count, transaction_count,
        net_obligations, difference
    from {{ ref('mart_reconciliation_status') }}
)
(select * from expected except all select * from actual)
union all
(select * from actual except all select * from expected)
