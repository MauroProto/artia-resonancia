# Orquestar la validación y la publicación con Airflow

En la primera versión, un proceso leía la cola de PostgreSQL y validaba el ZIP. Al incorporar Colab aparecen dos momentos que conviene mostrar en la demo. El estudio puede estar validado mientras el equipo ejecuta el modelo, y el informe puede llegar mientras Airflow está detenido.

Adaptamos el DAG de Germán para que Airflow coordine esas dos etapas locales. Cada 30 segundos busca hasta 16 estudios en cola y hasta 16 informes recibidos. Crea una tarea por UUID e intento. Un estudio que espera a Colab deja libre al procesador. En la interfaz se pueden ver por separado las validaciones y las publicaciones. [DAG de origen](https://github.com/Gerx07/mia203-rsna-pipeline/blob/1710993496375a52e31231f30c4d0b704a9ad0b2/dags/rsna_pipeline.py).

PostgreSQL conserva el trabajo pendiente. El importador comprueba UUID, huella del ZIP, modelo y puntajes, y guarda el informe completo en una transacción. Airflow confirma su publicación y el evento en otra. Un reenvío idéntico conserva el primer informe. Un informe distinto para el mismo estudio se rechaza. Si se corta una tarea, Airflow permite un reintento automático. Si el archivo del estudio falla, Artia conserva la causa y permite abrir otro intento después de corregirla.

El modo básico sigue resolviendo la validación con menos recursos. Para la demo con Airflow elegimos el ejecutor local, un volumen para su configuración y una base de metadatos propia. Esto agrega un planificador y tiempo de espera entre ciclos. La preparación y la inferencia se ejecutan en la sesión de Colab del equipo. El operador transfiere el ZIP y devuelve el JSON. [Decisión sobre Colab](004-inferencia-en-colab.md).
