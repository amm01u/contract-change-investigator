select distinct cohort_version, run_id, agency_code, agency_name
from {{ ref('stg_award_observations') }}
