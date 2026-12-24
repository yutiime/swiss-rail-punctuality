select
    stop_id,
    stop_name,
    cast(stop_lat as double precision) as stop_lat,
    cast(stop_lon as double precision) as stop_lon, 
    nullif(location_type, '') as location_type,
    nullif(parent_station, '') as parent_station,
    nullif(platform_code, '') as platform_code
from {{ source('raw', 'stops') }}
