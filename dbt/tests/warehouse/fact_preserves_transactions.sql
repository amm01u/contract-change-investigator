with staged as (
    select cohort_version, run_id, award_id, transaction_id, action_date, signed_obligation, obligation_sign
    from {{ ref('stg_transaction_observations') }}
),
fact as (
    select cohort_version, run_id, award_id, transaction_id, action_date, signed_obligation, obligation_sign
    from {{ ref('fct_transaction_observations') }}
)
(select * from staged except all select * from fact)
union all
(select * from fact except all select * from staged)
