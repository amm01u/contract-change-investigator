select
    totals.*,
    awards.api_transaction_count,
    awards.reported_obligation,
    totals.net_obligations - awards.reported_obligation as difference,
    case
        when totals.transaction_count <> awards.api_transaction_count then 'transaction_count_mismatch'
        when awards.reported_obligation is null then 'missing_reported_obligation'
        when totals.missing_amount_count > 0 then 'missing_transaction_amount'
        when totals.transaction_count = 0 then 'no_transactions'
        when totals.net_obligations = awards.reported_obligation then 'matched'
        else 'amount_mismatch'
    end as reconciliation_status,
    awards.source_file as award_source_file,
    awards.count_source_file
from {{ ref('mart_contract_obligations') }} as totals
join {{ ref('stg_award_observations') }} as awards using (cohort_version, run_id, award_id)
