select estudio_id, hallazgo
from {{ ref('fact_puntajes') }}
where puntaje < 0 or puntaje > 1
