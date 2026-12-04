select
    dia_utc,
    count(*) as recibidos,
    sum(bytes_zip) as bytes_recibidos,
    count(*) filter (where estado = 'completed') as publicados,
    count(*) filter (where estado = 'rejected') as rechazados,
    count(*) filter (where estado = 'failed') as fallidos,
    count(*) filter (where estado in ('queued', 'validated')) as pendientes,
    avg(inferencia_ms) as inferencia_media_ms,
    percentile_cont(0.95) within group (order by segundos_hasta_publicacion) as p95_publicacion_s
from {{ ref('fact_estudios') }}
group by dia_utc
