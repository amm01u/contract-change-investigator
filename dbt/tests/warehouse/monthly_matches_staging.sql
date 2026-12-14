with expected as (
    select
        cohort_version, run_id, cast(date_trunc('month', action_date) as date) as action_month,
        count(*) as transaction_count,
        count(*) - count(signed_obligation) as missing_amount_count,
        sum(signed_obligation) as net_obligations,
        sum(case when signed_obligation <= 0 then 0 else signed_obligation end) as positive_obligations,
        sum(case when signed_obligation >= 0 then 0 else signed_obligation end) as negative_obligations
    from {{ ref('stg_transaction_observations') }}
    group by cohort_version, run_id, action_month
),
actual as (
    select cohort_version, run_id, action_month, transaction_count, missing_amount_count,
        net_obligations, positive_obligations, negative_obligations
    from {{ ref('mart_monthly_obligations') }}
)
(select * from expected except all select * from actual)
union all
(select * from actual except all select * from expected)
