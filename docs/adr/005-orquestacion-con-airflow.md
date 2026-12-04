# Orquestar la validación y la publicación con Airflow

En la primera versión, un proceso leía la cola de PostgreSQL y validaba el ZIP. Al incorporar Colab aparecen dos momentos que conviene mostrar en la demo. El estudio puede estar validado mientras el equipo ejecuta el modelo, y el informe puede llegar mientras Airflow está detenido.

## Alternativas

| Alternativa | Ventaja | Costo para Artia |
| --- | --- | --- |
| Procesador propio con la cola de PostgreSQL (modo básico) | Un solo proceso liviano. Ya funciona con `FOR UPDATE SKIP LOCKED` y no agrega servicios. | Las etapas no se ven por separado. Los reintentos y el seguimiento de cada tarea habría que programarlos a mano. |
| Tarea periódica con cron que ejecuta scripts | Muy simple de configurar | No guarda el estado de cada ejecución ni reintenta. Si una corrida falla, nadie se entera. |
| Prefect o Dagster | Orquestadores modernos, con una API en Python y una interfaz propia | El pipeline de Germán ya tenía un DAG de Airflow para adaptar, y Airflow es la herramienta que trabajamos en la práctica de orquestación de la materia. Cambiar implicaba reescribir el DAG. |
| Airflow con ejecutor local | Interfaz para ver cada validación y cada publicación, reintentos automáticos por tarea y un DAG previo para reutilizar | Agrega un planificador, una base de metadatos propia y hasta 30 segundos de espera entre ciclos. |

Elegimos Airflow para la demo con orquestación y conservamos el modo básico como opción liviana. El modo básico sigue siendo el arranque por defecto de Compose.

## Decisión

Adaptamos el DAG de Germán para que Airflow coordine esas dos etapas locales. Cada 30 segundos busca hasta 16 estudios en cola y hasta 16 informes recibidos. Crea una tarea por UUID e intento. Un estudio que espera a Colab deja libre al procesador. En la interfaz se pueden ver por separado las validaciones y las publicaciones. [DAG de origen](https://github.com/Gerx07/mia203-rsna-pipeline/blob/1710993496375a52e31231f30c4d0b704a9ad0b2/dags/rsna_pipeline.py).

PostgreSQL conserva el trabajo pendiente. El importador comprueba UUID, huella del ZIP, modelo y puntajes, y guarda el informe completo en una transacción. Airflow confirma su publicación y el evento en otra. Un reenvío idéntico conserva el primer informe. Un informe distinto para el mismo estudio se rechaza. Si se corta una tarea, Airflow permite un reintento automático. Si el archivo del estudio falla, Artia conserva la causa y permite abrir otro intento después de corregirla.

El modo básico sigue resolviendo la validación con menos recursos. Para la demo con Airflow elegimos el ejecutor local, un volumen para su configuración y una base de metadatos propia. Esto agrega un planificador y tiempo de espera entre ciclos. La preparación y la inferencia se ejecutan en la sesión de Colab del equipo. El operador transfiere el ZIP y devuelve el JSON. [Decisión sobre Colab](004-inferencia-en-colab.md).
