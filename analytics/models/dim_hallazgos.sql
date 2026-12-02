select code as hallazgo, sort_order as orden
from {{ source('operacion', 'findings') }}
