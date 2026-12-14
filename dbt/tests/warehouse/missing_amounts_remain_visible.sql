with fixture(bucket, signed_obligation) as (
    values ('mixed', cast(10 as decimal(24, 2))), ('mixed', null), ('missing', null), ('zero', 0)
),
actual as (
    select bucket, {{ obligation_totals() }}
    from fixture
    group by bucket
),
expected(bucket, transaction_count, missing_amount_count, net_obligations, positive_obligations, negative_obligations) as (
    values ('mixed', 2, 1, 10, 10, 0), ('missing', 1, 1, null, null, null), ('zero', 1, 0, 0, 0, 0)
)
(select * from expected except all select * from actual)
union all
(select * from actual except all select * from expected)
