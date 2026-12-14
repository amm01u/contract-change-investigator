select
    transactions.*,
    dates.action_month,
    dates.federal_fiscal_year,
    contracts.agency_code,
    contracts.supplier_key,
    contracts.supplier_name as supplier_name_as_observed
from {{ ref('stg_transaction_observations') }} as transactions
join {{ ref('dim_contract_history') }} as contracts using (cohort_version, run_id, award_id)
join {{ ref('dim_date') }} as dates on dates.date_day = transactions.action_date
