select
    cohort_version, run_id, supplier_key, supplier_uei,
    case when supplier_key = 'unknown' then 'Unknown UEI'
         else coalesce(min(supplier_name), supplier_uei)
    end as display_name,
    count(distinct supplier_name) as observed_name_count
from {{ ref('stg_award_observations') }}
group by cohort_version, run_id, supplier_key, supplier_uei
