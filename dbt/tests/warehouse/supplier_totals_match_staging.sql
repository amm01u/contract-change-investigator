with expected as (
    select s.cohort_version, s.run_id, s.supplier_key,
        count(*) as transaction_count,
        count(*) - count(t.signed_obligation) as missing_amount_count,
        sum(t.signed_obligation) as net_obligations,
        sum(case when t.signed_obligation <= 0 then 0 else t.signed_obligation end) as positive_obligations,
        sum(case when t.signed_obligation >= 0 then 0 else t.signed_obligation end) as negative_obligations
    from {{ ref('stg_transaction_observations') }} as t
    join {{ ref('stg_award_observations') }} as s using (cohort_version, run_id, award_id)
    group by s.cohort_version, s.run_id, s.supplier_key
),
actual as (
    select cohort_version, run_id, supplier_key, transaction_count, missing_amount_count,
        net_obligations, positive_obligations, negative_obligations
    from {{ ref('mart_supplier_commitments') }}
)
(select * from expected except all select * from actual)
union all
(select * from actual except all select * from expected)
