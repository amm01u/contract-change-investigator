select 1 as unexpected_result
from {{ ref('smoke_check') }}
having count(*) <> 1
    or count(net_obligation) <> 1
    or sum(net_obligation) <> cast(75.15 as decimal(12, 2))
