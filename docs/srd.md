# Diseño técnico de Artia Resonancia

Artia recibe un estudio retrospectivo de rodilla y conserva el archivo que dio origen a cada resultado. El objetivo del producto es recuperar un informe de 12 puntajes por identificador. Este diseño adapta el sistema de Germán a los criterios de aceptación de Artia. [Diseño de origen](https://github.com/Gerx07/mia203-rsna-pipeline/blob/1710993496375a52e31231f30c4d0b704a9ad0b2/docs/srd.md) · [PR del producto y su hoja de ruta](https://github.com/MauroProto/artia-resonancia/pull/4).

## Recorrido de una carga

```mermaid
flowchart LR
    C[Cliente] -->|ZIP por HTTP| A[API FastAPI]
    A -->|Guarda el original| B[Volumen bronze]
    A -->|Registra la recepción| P[(PostgreSQL)]
    P -->|Estudio en cola| W[Procesador DICOM]
    B -->|Lectura del ZIP| W
    W -->|Calidad y evento del intento| P
    P -->|Estado e historial| A
```

La recepción está en la [base inicial](https://github.com/MauroProto/artia-resonancia/commit/ef2ad875e3318c042c4dfc16cf8e3dd633bf7074). El tramo del procesador se incorpora con las [PRs de validación](https://github.com/MauroProto/artia-resonancia/pull/2) y [registro del resultado](https://github.com/MauroProto/artia-resonancia/pull/7). El cliente puede cerrar la conexión después de recibir su identificador. La base conserva la tarea hasta que un procesador confirma el resultado.

## Datos y contratos

FastAPI expone el contrato HTTP en OpenAPI. El procesador usa pydicom para leer los encabezados en un proceso separado de la API. PostgreSQL permite asegurar la unicidad y confirmar los cambios de estado junto con su historial. Compose reúne esos componentes para repetir la instalación en otra computadora.

| Operación | Comportamiento observable |
| --- | --- |
| `POST /api/studies` | Recibe hasta 800 MiB. Devuelve `202` y una dirección de consulta. Un reenvío de los mismos bytes devuelve `200` con el mismo UUID. |
| `GET /api/studies/{id}` | Devuelve la huella SHA-256, el tamaño y los eventos ordenados por intento. Una validación aceptada agrega el conteo de cortes, las series y los planos. Un rechazo indica su causa. |
| `POST /api/studies/{id}/retry` | Una falla técnica admite un nuevo intento con `202`. Las demás etapas responden `409`. |
| `GET /api/metrics/daily?day=2026-11-27` | Agrupa los estudios recibidos ese día UTC por su estado actual. Un ZIP reenviado cuenta una vez. [PR de actividad diaria](https://github.com/MauroProto/artia-resonancia/pull/5). |

El archivo queda en `bronze/<uuid>.zip`. La tabla `app.studies` tiene una fila por archivo y un índice único por huella. La clave foránea de `app.study_events` lo vincula con sus eventos. La combinación de UUID, intento y etapa es única. El resultado de calidad y su evento se confirman en una transacción. Un respaldo que permita reprocesar el estudio necesita tanto PostgreSQL como el volumen de archivos.

## Cómo comprobarlo

- **Idempotencia.** Enviar dos veces el mismo ZIP y comparar el UUID y el evento inicial. El [empaquetador](https://github.com/MauroProto/artia-resonancia/pull/1) permite reconstruir los mismos bytes a partir de los mismos cortes.
- **Calidad y recuperación.** Un estudio válido termina en `validated`. Si los cortes mezclan dos estudios, queda en `rejected`. Cuando falta el archivo de origen, queda en `failed`. Recuperar ese ZIP y reintentar conserva también el intento anterior.
- **Entrega.** GitHub Actions prueba la API con PostgreSQL y luego levanta el paquete en un entorno limpio. El paquete, su commit y su suma quedan asociados a la ejecución. [PR de entrega local](https://github.com/MauroProto/artia-resonancia/pull/6).

## Alcance de la prueba del modelo

La prueba de preparación y de la red se ejecutó en Colab con una muestra pública de rodilla de TCIA. La inicialización de prueba comprobó las 12 salidas de la red. Para producir los puntajes entrenados falta ejecutar Train004 con los pesos verificados, vincular su resultado con el UUID y habilitar los informes JSON y CSV. La medición de tiempo hasta el informe queda para ese recorrido completo. [Verificación del modelo](https://github.com/MauroProto/artia-resonancia/pull/3) · [Fuente de la muestra de prueba](https://www.cancerimagingarchive.net/collection/soft-tissue-sarcoma/).

El despliegue de la demo escucha en la interfaz local. El volumen y la API están pensados para una computadora del equipo. Un servicio para varios usuarios necesitaría autenticación, permisos por estudio y una política de retención.
