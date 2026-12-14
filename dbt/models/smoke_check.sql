{{ config(materialized='table') }}

with sample_actions(signed_obligation) as (
    values (cast(100.25 as decimal(12, 2))),
           (cast(-25.10 as decimal(12, 2)))
)

select sum(signed_obligation) as net_obligation
from sample_actions
