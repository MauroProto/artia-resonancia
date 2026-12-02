select s.estudio_id
from {{ ref('fact_estudios') }} as s
left join {{ ref('fact_puntajes') }} as p using (estudio_id)
where s.estado = 'completed'
group by s.estudio_id, s.modelo, s.segundos_hasta_publicacion
having
    s.modelo is null
    or s.segundos_hasta_publicacion is null
    or s.segundos_hasta_publicacion < 0
    or count(distinct p.hallazgo) <> 12
    or count(p.hallazgo) <> 12
