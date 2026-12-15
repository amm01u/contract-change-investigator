select 'award' as entity, run_id, award_id as entity_id
from {{ ref('stg_award_observations') }}
group by run_id, award_id
having count(*) <> 1 or run_id is null or award_id is null
union all
select 'transaction' as entity, run_id, transaction_id
from {{ ref('stg_transaction_observations') }}
group by run_id, award_id, transaction_id
having count(*) <> 1 or run_id is null or award_id is null or transaction_id is null
