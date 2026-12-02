with publicaciones as (
    select study_id, max(event_at) as publicado_en
    from {{ source('operacion', 'study_events') }}
    where stage = 'completed'
    group by study_id
)
select
    s.id as estudio_id,
    (s.created_at at time zone 'UTC')::date as dia_utc,
    s.stage as estado,
    s.raw_bytes as bytes_zip,
    r.model_name as modelo,
    r.prepare_ms as preparacion_ms,
    r.inference_ms as inferencia_ms,
    extract(epoch from p.publicado_en - s.created_at)::double precision as segundos_hasta_publicacion
from {{ source('operacion', 'studies') }} as s
left join publicaciones as p on p.study_id = s.id
left join {{ source('operacion', 'reports') }} as r on r.study_id = s.id and s.stage = 'completed'
