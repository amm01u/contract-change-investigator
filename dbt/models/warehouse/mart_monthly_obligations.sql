select
    cohort_version, run_id, action_month,
    {{ obligation_totals() }}
from {{ ref('fct_transaction_observations') }}
group by cohort_version, run_id, action_month
