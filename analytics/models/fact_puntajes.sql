select p.study_id as estudio_id, p.finding_code as hallazgo, p.score as puntaje
from {{ source('operacion', 'predictions') }} as p
join {{ source('operacion', 'studies') }} as s on p.study_id = s.id
where s.stage = 'completed'
