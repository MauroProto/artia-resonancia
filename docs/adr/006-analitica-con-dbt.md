# Modelar la operación y verificar sus datos con dbt

El equipo de la demo necesita saber cuánto tarda la publicación, cuántos estudios quedan pendientes y si los informes publicados están completos. Los datos para responder ya existen en PostgreSQL.

| Alternativa | Ventaja | Costo |
| --- | --- | --- |
| Consultas directas en la API | Respuesta simple para la aplicación | Las pruebas de calidad y los modelos analíticos quedan dispersos |
| Vistas SQL gestionadas con dbt | Dependencias explícitas, pruebas ejecutables y despliegue local | Agrega un contenedor y una preparación de permisos |
| Almacén analítico separado | Aísla cargas grandes de la base transaccional | Requiere copias, sincronización y otra base para la demo |

Elegimos dbt sobre PostgreSQL. El rol analítico puede leer sólo las columnas necesarias de la operación y escribir en `mart`. Las vistas contienen UUID de Artia, estados, métricas y puntajes. El resumen diario agrega por fecha de recepción UTC, igual que la métrica de la API.

Los puntajes de un informe pendiente de publicación se incorporan a la vista cuando el estudio llega a `completed`. Esto mantiene la misma semántica en el modo básico y con Airflow. El tiempo hasta la publicación se mide desde la recepción hasta el evento `completed`. dbt comprueba las relaciones, el rango de los puntajes y los 12 hallazgos de cada estudio publicado.
