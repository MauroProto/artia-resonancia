# Diseño técnico de Artia Resonancia

Artia recibe un estudio retrospectivo de rodilla y conserva el archivo que dio origen a cada resultado. El objetivo del producto es recuperar un informe de 12 puntajes por identificador. Este diseño adapta el sistema de Germán a los criterios de aceptación de Artia. [Diseño de origen](https://github.com/Gerx07/mia203-rsna-pipeline/blob/1710993496375a52e31231f30c4d0b704a9ad0b2/docs/srd.md) · [PR del producto y su hoja de ruta](https://github.com/MauroProto/artia-resonancia/pull/4).

## Recorrido de una carga

```mermaid
flowchart LR
    C[Cliente] -->|ZIP por HTTP| A[API FastAPI]
    A -->|Guarda el original| B[Volumen bronze]
    A -->|Registra la recepción| P[(PostgreSQL)]
    P -->|Estudio en cola| W[Validación DICOM]
    B -->|Lectura del ZIP| W
    W -->|Calidad y evento del intento| P
    P -->|Estado e historial| A
    C -->|Mismo ZIP y UUID| G[Sesión en Colab]
    G -->|JSON descargado| I[Importación local]
    I -->|Guarda informe y puntajes| P
    P -->|Informe recibido| D[Publicación con Airflow]
    D -->|Marca completed y registra el evento| P
```

La recepción está en la [base inicial](https://github.com/MauroProto/artia-resonancia/commit/ef2ad875e3318c042c4dfc16cf8e3dd633bf7074). El tramo del procesador se incorpora con las [PRs de validación](https://github.com/MauroProto/artia-resonancia/pull/2) y [registro del resultado](https://github.com/MauroProto/artia-resonancia/pull/7). El cliente puede cerrar la conexión después de recibir su identificador. La base conserva la tarea hasta que un procesador confirma el resultado.

## Datos y contratos

FastAPI expone el contrato HTTP en OpenAPI. El procesador usa pydicom para leer los encabezados en un proceso separado de la API. PostgreSQL permite asegurar la unicidad y confirmar los cambios de estado junto con su historial. Compose reúne esos componentes para repetir la instalación en otra computadora.

| Operación | Comportamiento observable |
| --- | --- |
| `POST /api/studies` | Recibe hasta 800 MiB. Devuelve `202` y una dirección de consulta. Un reenvío de los mismos bytes devuelve `200` con el mismo UUID. |
| `GET /api/studies/{id}` | Devuelve la huella SHA-256, el tamaño y los eventos ordenados por intento. Una validación aceptada agrega el conteo de cortes, las series y los planos. Un rechazo indica su causa. |
| `POST /api/studies/{id}/retry` | Una falla técnica admite un nuevo intento con `202`. Las demás etapas responden `409`. |
| `python -m rsna_service.importar_informe` | El operador importa el JSON por la entrada estándar desde su estación. La publicación exige una carga validada y el mismo UUID y SHA-256. |
| `GET /api/studies/{id}/report.json` y `report.csv` | Devuelven los puntajes en el orden del modelo, `409` si todavía no están publicados o `404` si el estudio no existe. |
| `GET /api/metrics/daily?day=2026-11-27` | Agrupa los estudios recibidos ese día UTC por su estado actual. Un ZIP reenviado cuenta una vez. [PR de actividad diaria](https://github.com/MauroProto/artia-resonancia/pull/5). |

El archivo queda en `bronze/<uuid>.zip`. La tabla `app.studies` tiene una fila por archivo y un índice único por huella. La clave foránea de `app.study_events` lo vincula con sus eventos. La combinación de UUID, intento y etapa es única. El resultado de calidad y su evento se confirman en una transacción. Un respaldo que permita reprocesar el estudio necesita tanto PostgreSQL como el volumen de archivos.

La [PR de informes](https://github.com/MauroProto/artia-resonancia/pull/11) agrega una cabecera por UUID en `app.reports` y una fila por par estudio-hallazgo en `app.predictions`. El catálogo `app.findings` fija el orden de las columnas. En el modo básico la importación publica el informe en la misma transacción. Con Airflow, el importador guarda los 12 puntajes juntos. Una tarea del DAG los hace visibles al confirmar el estado `completed` y su evento. [Decisión sobre la orquestación](adr/005-orquestacion-con-airflow.md).

## Cómo comprobarlo

- **Idempotencia.** Enviar dos veces el mismo ZIP y comparar el UUID y el evento inicial. El [empaquetador](https://github.com/MauroProto/artia-resonancia/pull/1) permite reconstruir los mismos bytes a partir de los mismos cortes.
- **Calidad y recuperación.** Un estudio válido termina en `validated`. Si los cortes mezclan dos estudios, queda en `rejected`. Cuando falta el archivo de origen, queda en `failed`. Recuperar ese ZIP y reintentar conserva también el intento anterior.
- **Entrega.** GitHub Actions prueba la API con PostgreSQL y luego levanta el paquete en un entorno limpio. El paquete, su commit y su suma quedan asociados a la ejecución. [PR de entrega local](https://github.com/MauroProto/artia-resonancia/pull/6).

## Alcance de la prueba del modelo

La muestra axial pública de TCIA tiene 50 cortes en dos series. Sobre el mismo ZIP, la [preparación de Artia](https://github.com/MauroProto/artia-resonancia/pull/9) produjo los mismos cuatro arreglos que el lector de Germán, incluidos los píxeles y las seis ventanas válidas. Una prueba anterior en Colab produjo 12 salidas con pesos de prueba. [Fuente de la muestra](https://www.cancerimagingarchive.net/collection/soft-tissue-sarcoma/).

El [cuaderno de Train004](https://github.com/MauroProto/artia-resonancia/pull/10) genera el JSON que el operador importa al servicio. En pruebas aisladas se verificaron la persistencia, el reenvío simultáneo y la igualdad de los dos formatos con valores sintéticos. Falta ejecutar el checkpoint entrenado y medir el tiempo de punta a punta con datos reales. El [ensayo de la demo](https://github.com/MauroProto/artia-resonancia/pull/12) incluye el envío, la transferencia a Colab y la descarga de ambos informes.

El despliegue de la demo escucha en la interfaz local. El volumen y la API están pensados para una computadora del equipo. Un servicio para varios usuarios necesitaría autenticación, permisos por estudio y una política de retención.
