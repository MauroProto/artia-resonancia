# Diseño técnico de Artia Resonancia

Artia recibe un estudio retrospectivo de rodilla y conserva el archivo que dio origen a cada resultado. El objetivo del producto es recuperar un informe de 12 puntajes por identificador. Este diseño adapta el sistema de Germán a los criterios de aceptación de Artia. [Diseño de origen](https://github.com/Gerx07/mia203-rsna-pipeline/blob/1710993496375a52e31231f30c4d0b704a9ad0b2/docs/srd.md) · [PR del producto y su hoja de ruta](https://github.com/MauroProto/artia-resonancia/pull/4).

## Patrón de arquitectura

Artia está organizada como **servicios con una cola de trabajo en PostgreSQL**. Cada etapa tiene un proceso propio y se coordina con las demás a través del estado del estudio y de sus eventos: la API recibe, el procesador o Airflow valida, el operador importa el informe desde Colab y la publicación lo hace visible. Cada servicio se puede reiniciar por separado sin que se pierda el trabajo pendiente, porque la base conserva el estado.

| Alternativa | Ventaja | Por qué no la elegimos |
| --- | --- | --- |
| Monolito por capas, con la validación dentro del pedido HTTP | Un solo proceso y un despliegue simple | La carga respondería recién después de leer cientos de cortes, y un reinicio perdería las tareas en curso. [ADR 002](adr/002-validacion.md). |
| Orientada a eventos con un broker (RabbitMQ o Kafka) | Desacopla productores y consumidores y escala con muchos mensajes | Suma un componente más que operar. Para el volumen de la demo, la tabla de estudios con `FOR UPDATE SKIP LOCKED` cumple la función de cola y además guarda el historial. |
| Microservicios, cada uno con su base | Despliegue y escala independientes por dominio | Para tres integrantes y un solo flujo, el costo de coordinar contratos y consistencia entre bases es mayor que el beneficio. |

El trade-off principal es que PostgreSQL concentra el estado y la coordinación. Eso simplifica la consistencia, porque el estado y su evento se confirman en una misma transacción. A cambio, la base es un punto único de falla y el primer componente a revisar si el sistema crece.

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

## Cuellos de botella y cómo escalaría

El diseño apunta a la escala de la demo: pocos estudios por día y una sola computadora. No implementamos la escala, pero identificamos dónde se rompería primero y qué cambiaríamos.

| Cuello de botella | Por qué limita | Cómo lo escalaríamos |
| --- | --- | --- |
| Inferencia manual en Colab | Cada estudio requiere que una persona lleve el ZIP y traiga el JSON. Es el paso más lento y el que más afecta la meta de 90 segundos del PRD. | Un servicio trabajador con GPU que tome los estudios `validated` con `SKIP LOCKED` e importe el informe. Varias réplicas pueden trabajar sobre la misma cola. |
| Transacción abierta durante la validación | El procesador mantiene la fila bloqueada mientras lee el ZIP. Con ZIP grandes o muchos procesadores, crecen las conexiones ocupadas. [ADR 002](adr/002-validacion.md). | Reservar el estudio con un estado intermedio y un vencimiento, y validar fuera de la transacción. Si el proceso se cae, otro retoma el estudio cuando vence la reserva. |
| Volumen local compartido | La API y el procesador tienen que estar en la misma máquina para leer `bronze/`. | Almacenamiento de objetos (S3 o MinIO) con la misma clave `bronze/<uuid>.zip`. La API y los trabajadores podrían ejecutarse en máquinas distintas. |
| Recepción de archivos grandes | Cada carga de hasta 800 MiB pasa por la API, que la escribe en disco mientras calcula el SHA-256. Una sola instancia limita las cargas simultáneas. | Varias réplicas de la API detrás de un balanceador, o cargas directas al almacenamiento de objetos con URL firmadas. |
| Ciclo de Airflow | El DAG revisa la cola cada 30 segundos y toma hasta 16 estudios por ciclo. Agrega latencia y fija un techo de procesamiento. | Bajar el intervalo, usar sensores que reaccionen a eventos o pasar a un ejecutor distribuido (Celery o Kubernetes). |
| Una sola instancia de PostgreSQL | Concentra el estado, la cola y la publicación. El volumen de filas es bajo (una por estudio, un evento por etapa y 12 puntajes), pero la base es un punto único de falla. | Réplicas de lectura para las consultas, respaldos con recuperación a un punto en el tiempo, y un almacén analítico separado si las consultas pesadas afectaran la operación. |

## Gobernanza y calidad de los datos

**Origen y licencias.** Los estudios provienen de la competencia RSNA en Kaggle y de una muestra pública de TCIA. Cada integrante accede con su propia cuenta y acepta las condiciones de uso. El repositorio no contiene imágenes ni pesos: `.gitignore` excluye `*.dcm`, `*.zip` y `*.pt`.

**Datos personales.** Los encabezados DICOM pueden incluir datos del paciente. Los conjuntos que usamos ya están desidentificados, pero Artia no vuelve a anonimizar: `bronze/` guarda el ZIP tal como llega. Para no propagar esos datos, la API y la base exponen sólo el UUID de Artia, las huellas, los conteos de cortes y series, los planos y los puntajes. Ningún encabezado sale del procesador. Con datos de un hospital haría falta desidentificar al recibir el estudio y cumplir la Ley 25.326 de protección de datos personales, que incluye el acceso, la rectificación y la supresión.

**Capas.** El ZIP original y su fila en `app.studies` forman la capa bronze. El resultado de la validación (`quality` y los eventos) cumple el rol de silver. Los informes publicados (`app.reports` y `app.predictions`) son la capa gold que consume el usuario. Las ventanas de imagen se generan en Colab y no se guardan en Artia.

**Linaje.** Cada informe registra el SHA-256 del ZIP, el de la preparación y el del checkpoint. Con esas huellas se puede rastrear un puntaje hasta el archivo y el modelo que lo produjeron. `app.study_events` conserva cada intento con su etapa y su fecha.

| Dimensión de calidad | Control en Artia |
| --- | --- |
| Unicidad | Índice único por SHA-256. Un reenvío devuelve el mismo UUID y no duplica la recepción. |
| Validez | El procesador rechaza un ZIP que mezcla estudios, cortes duplicados, geometrías incompatibles o DICOM ilegibles, y registra un código de error. |
| Completitud | La importación exige los 12 hallazgos del catálogo `app.findings`, con puntajes finitos entre 0 y 1. |
| Consistencia | El ensayo compara los puntajes del JSON y del CSV del mismo estudio. |
| Oportunidad | La actividad diaria muestra cuántos estudios siguen pendientes y en qué estado está cada uno. |

**Responsables y retención.** En la demo el equipo cumple los roles de responsable de los datos y de quien los administra. En producción, el responsable sería el servicio de diagnóstico por imágenes de la institución, que aprueba los accesos y el plazo de conservación. No hay una política de retención implementada. Suprimir un estudio exigiría borrar `bronze/<uuid>.zip`, sus filas en la base y sus copias en los respaldos, y conservar una evidencia mínima de la supresión.

## Cómo comprobarlo

- **Idempotencia.** Enviar dos veces el mismo ZIP y comparar el UUID y el evento inicial. El [empaquetador](https://github.com/MauroProto/artia-resonancia/pull/1) permite reconstruir los mismos bytes a partir de los mismos cortes.
- **Calidad y recuperación.** Un estudio válido termina en `validated`. Si los cortes mezclan dos estudios, queda en `rejected`. Cuando falta el archivo de origen, queda en `failed`. Recuperar ese ZIP y reintentar conserva también el intento anterior.
- **Entrega.** GitHub Actions prueba la API con PostgreSQL y luego levanta el paquete en un entorno limpio. El paquete, su commit y su suma quedan asociados a la ejecución. [PR de entrega local](https://github.com/MauroProto/artia-resonancia/pull/6).

## Alcance de la prueba del modelo

La muestra axial pública de TCIA tiene 50 cortes en dos series. Sobre el mismo ZIP, la [preparación de Artia](https://github.com/MauroProto/artia-resonancia/pull/9) produjo los mismos cuatro arreglos que el lector de Germán, incluidos los píxeles y las seis ventanas válidas. Una prueba anterior en Colab produjo 12 salidas con pesos de prueba. [Fuente de la muestra](https://www.cancerimagingarchive.net/collection/soft-tissue-sarcoma/).

El [cuaderno de Train004](https://github.com/MauroProto/artia-resonancia/pull/10) genera el JSON que el operador importa al servicio. En pruebas aisladas se verificaron la persistencia, el reenvío simultáneo y la igualdad de los dos formatos con valores sintéticos. El ensayo local con el checkpoint entrenado verificó los 12 puntajes contra la referencia para el mismo ZIP. [Medición y procedimiento](../README.md#reproducción-en-una-estación-de-corrección). El [ensayo de la demo](https://github.com/MauroProto/artia-resonancia/pull/12) incluye el envío, la transferencia a Colab y la descarga de ambos informes.

El despliegue de la demo escucha en la interfaz local. El volumen y la API están pensados para una computadora del equipo. Un servicio para varios usuarios necesitaría autenticación, permisos por estudio y una política de retención.
