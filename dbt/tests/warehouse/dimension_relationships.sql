select contracts.run_id, contracts.award_id
from {{ ref('dim_contract_history') }} as contracts
left join {{ ref('dim_agency') }} as agencies using (cohort_version, run_id, agency_code)
left join {{ ref('dim_supplier') }} as suppliers using (cohort_version, run_id, supplier_key)
group by contracts.run_id, contracts.award_id
having count(*) <> 1 or count(agencies.agency_code) <> 1 or count(suppliers.supplier_key) <> 1
