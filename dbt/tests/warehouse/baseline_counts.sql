with awards as (
    select run_id, count(*) as awards from {{ ref('stg_award_observations') }} group by run_id
),
transactions as (
    select run_id, count(*) as transactions,
        count(*) filter (where signed_obligation > 0) as positive,
        count(*) filter (where signed_obligation = 0) as zero,
        count(*) filter (where signed_obligation < 0) as negative
    from {{ ref('stg_transaction_observations') }}
    group by run_id
)
select runs.run_id
from {{ ref('ingestion_runs') }} as runs
left join awards using (run_id)
left join transactions using (run_id)
where coalesce(awards.awards, 0) <> runs.expected_awards
   or coalesce(transactions.transactions, 0) <> runs.expected_transactions
   or coalesce(transactions.positive, 0) <> runs.expected_positive
   or coalesce(transactions.zero, 0) <> runs.expected_zero
   or coalesce(transactions.negative, 0) <> runs.expected_negative
union all
select 'expected exactly one baseline'
from {{ ref('ingestion_runs') }}
having count(*) <> 1
