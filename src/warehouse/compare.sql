-- Both reports use one month and definition. Retain out-of-period keys for date moves.
create or replace table award_checks as
select a.run_id, a.award_id, a.reported_obligation, a.source_file,
       count(t.transaction_id) as records, a.api_transaction_count,
       coalesce(sum(t.signed_obligation), 0) as known_net,
       count(t.transaction_id) - count(t.signed_obligation) as unknown_amounts,
       unknown_amounts > 0 or known_net is distinct from a.reported_obligation as unresolved
from landing.awards a
left join landing.transactions t using (run_id, award_id)
where a.run_id in (select old_run from comparison union select new_run from comparison)
group by a.run_id, a.award_id, a.reported_obligation, a.source_file, a.api_transaction_count;

create or replace temp view observations as
select t.*, nullif(trim(a.supplier_uei), '') as supplier_uei, a.supplier_name, a.agency_code, a.agency_name,
       a.description as award_description, a.source_file as award_source,
       a.source_sha256 as award_hash, a.observed_at as award_observed_at,
       date_trunc('month', t.action_date) = p.period_start as in_period
from landing.transactions t join landing.awards a using (run_id, award_id)
cross join comparison p;

create or replace table fct_transaction_changes as
with paired as (
    select award_id, transaction_id, o as prior, n as current_record,
           o.run_id is not null and n.run_id is not null as matched
    from (select * from observations where run_id = (select old_run from comparison)) o
    full outer join
         (select * from observations where run_id = (select new_run from comparison)) n
    using (award_id, transaction_id)
), flags as (
    select *,
        prior.run_id is null as newly_observed,
        current_record.run_id is null as missing_in_new,
        matched and prior.signed_obligation is distinct from current_record.signed_obligation as amount_changed,
        matched and prior.action_date is distinct from current_record.action_date as date_changed,
        matched and (prior.supplier_uei, prior.supplier_name, prior.agency_code, prior.agency_name)
            is distinct from (current_record.supplier_uei, current_record.supplier_name,
                              current_record.agency_code, current_record.agency_name) as grouping_changed,
        matched and (prior.description, prior.action_type, prior.action_type_description,
                     prior.modification_number, prior.award_description)
            is distinct from (current_record.description, current_record.action_type,
                              current_record.action_type_description, current_record.modification_number,
                              current_record.award_description) as metadata_changed
    from paired
)
select *, metadata_changed and not (amount_changed or date_changed or grouping_changed) as metadata_only,
       case when newly_observed then 'Possibly reported late. Execution timing unconfirmed.'
            when missing_in_new then 'Absent from observation. Deletion unconfirmed.' end as uncertainty
from flags;

create or replace table mart_report_change_bridge as
select p.*, c.*,
       case when prior.in_period then prior.signed_obligation else 0 end as old_contribution,
       case when current_record.in_period then current_record.signed_obligation else 0 end as new_contribution,
       new_contribution - old_contribution as contribution
from fct_transaction_changes c cross join comparison p;

-- Recompute independently from landing, before any joins to dimensions or matching.
create or replace table comparison_summary as
with totals as (
    select r.run_id, count(t.transaction_id) as records,
           count(t.transaction_id) - count(t.signed_obligation) as unknowns,
           case when unknowns = 0 then coalesce(sum(t.signed_obligation), 0) end as net
    from landing.ingestion_runs r cross join comparison p
    left join landing.transactions t on r.run_id = t.run_id
        and t.action_date >= p.period_start and t.action_date < p.period_start + interval '1 month'
    group by r.run_id
), bridge as (
    select count(*) as keys_compared,
           coalesce(sum(old_contribution), 0) as bridge_old,
           coalesce(sum(new_contribution), 0) as bridge_new,
           count(*) filter (where newly_observed) as added,
           count(*) filter (where missing_in_new) as missing,
           count(*) filter (where amount_changed or date_changed or metadata_changed or grouping_changed) as revised,
           count(*) - count(contribution) as unresolved_records,
           coalesce(sum(contribution), 0) as explained
    from mart_report_change_bridge
), results as (
    select p.*, o.records as old_records, n.records as new_records,
           o.net as old_total, n.net as new_total, n.net - o.net as difference,
           b.*, difference - explained as residual,
           (select count(*) from award_checks where unresolved) as lifetime_warnings
    from comparison p join totals o on o.run_id = p.old_run
    join totals n on n.run_id = p.new_run cross join bridge b
)
select *, case when residual = 0 and bridge_old = old_total and bridge_new = new_total
                    and unresolved_records = 0 and lifetime_warnings = 0
               then 'verified' else 'partial' end as status
from results;
