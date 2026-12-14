select
    runs.cohort_version,
    transactions.*,
    case when signed_obligation is null then 'missing'
         when signed_obligation > 0 then 'positive'
         when signed_obligation < 0 then 'negative'
         else 'zero'
    end as obligation_sign
from {{ source('landing', 'transactions') }} as transactions
join {{ ref('ingestion_runs') }} as runs using (run_id)
