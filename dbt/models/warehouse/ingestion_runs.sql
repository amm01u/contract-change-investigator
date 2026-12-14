select *
from {{ source('landing', 'ingestion_runs') }}
