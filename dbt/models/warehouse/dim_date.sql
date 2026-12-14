with date_bounds as (
    select min(action_date) as first_date, max(action_date) as last_date
    from {{ ref('stg_transaction_observations') }}
)
select
    cast(calendar.day as date) as date_day,
    cast(date_trunc('month', calendar.day) as date) as action_month,
    year(calendar.day) as calendar_year,
    year(calendar.day) + case when month(calendar.day) >= 10 then 1 else 0 end as federal_fiscal_year
from date_bounds
cross join lateral generate_series(first_date, last_date, interval '1 day') as calendar(day)
