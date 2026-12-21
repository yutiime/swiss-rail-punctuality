{{ config(post_hook="COPY " ~ this ~ " TO 'az://results/punctuality.csv' (HEADER)" if target.name == 'azure' else []) }}
with arrivals as (
    select
        service_date,
        date_diff('second', scheduled_arrival, actual_arrival) as delay_seconds
    from {{ ref('stg_arrivals') }}
    where upper(product) = 'ZUG'
      and arrival_status = 'REAL'
      and scheduled_arrival is not null
      and not is_cancelled
)

select
    service_date,
    count(*) as total,
    count(*) filter (where delay_seconds <= {{ var('threshold_seconds', 180) }}) as on_time,
    on_time * 100.0 / total as percentage
from arrivals
group by service_date
order by service_date 