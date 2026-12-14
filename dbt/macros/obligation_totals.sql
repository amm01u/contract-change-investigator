{% macro obligation_totals() %}
    count(*) as transaction_count,
    count(*) filter (where signed_obligation is null) as missing_amount_count,
    sum(signed_obligation) as net_obligations,
    case when count(signed_obligation) > 0
         then coalesce(sum(signed_obligation) filter (where signed_obligation > 0), 0)
    end as positive_obligations,
    case when count(signed_obligation) > 0
         then coalesce(sum(signed_obligation) filter (where signed_obligation < 0), 0)
    end as negative_obligations
{% endmacro %}
