select
    runs.cohort_version,
    awards.* exclude (supplier_uei),
    nullif(trim(awards.supplier_uei), '') as supplier_uei,
    case when nullif(trim(awards.supplier_uei), '') is null then 'unknown'
         else 'uei:' || trim(awards.supplier_uei)
    end as supplier_key
from {{ source('landing', 'awards') }} as awards
join {{ ref('ingestion_runs') }} as runs using (run_id)
