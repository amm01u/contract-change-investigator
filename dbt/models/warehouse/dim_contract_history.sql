select
    *,
    observed_at as observed_valid_from,
    cast(null as timestamptz) as observed_valid_to
from {{ ref('stg_award_observations') }}
