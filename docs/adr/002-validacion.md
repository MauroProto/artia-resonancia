# Validar después de recibir el estudio

El cliente necesita un identificador apenas se guarda el ZIP. Abrir cientos de cortes dentro del pedido HTTP demoraría esa respuesta. Una tarea en memoria perdería la lista de pendientes al reiniciar la API. El pipeline de Germán ya usa PostgreSQL para coordinar estudios. Conservamos esa cola y el historial por intento.

Compose levanta un proceso que toma la carga pendiente más antigua. Usa `FOR UPDATE SKIP LOCKED` para que dos procesos puedan trabajar en estudios distintos. Mientras valida, el estudio sigue visible como `queued`. La transacción registra el resultado y su evento juntos. Si el proceso se corta antes de confirmar, PostgreSQL libera la fila y otro proceso puede tomarla.

El costo es mantener una transacción abierta mientras se lee un ZIP. Es una decisión para la escala de la demo. Airflow, como en el proyecto de Germán, permitiría seguir y reintentar por separado la preparación, la inferencia y la publicación. Para esta única etapa agregaría un planificador y otra base de metadatos.

Un ZIP con cortes de dos estudios queda rechazado. Un archivo que falta en el volumen queda fallido y admite un nuevo intento después de recuperarlo. El resumen que entrega la API contiene cantidades, planos y origen del catálogo. Las imágenes se leen desde el volumen local.

Al incorporar la publicación de resultados de Colab agregamos un modo de ejecución con Airflow. [Decisión posterior](005-orquestacion-con-airflow.md).
