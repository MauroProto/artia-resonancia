# Artia Resonancia

Trabajo integrador de Ingeniería de Software y de Datos (MIA203), Universidad de San Andrés. Somos Mauro, Germán y Gonzalo. [Diseño técnico de Artia](docs/srd.md).

Artia se propone recibir una resonancia de rodilla y devolver 12 puntajes que un profesional pueda contrastar con su lectura de un estudio retrospectivo. Empezamos por la recepción del archivo, a partir del [proyecto de Germán](https://github.com/Gerx07/mia203-rsna-pipeline/tree/1710993496375a52e31231f30c4d0b704a9ad0b2). El [ensayo de la presentación](docs/demo.md) recorre la carga, la validación y el informe.

El equipo propone estos [requisitos y pasos para llegar a la demo](docs/prd.md).

## Partes simuladas o simplificadas

Artia es una demo académica. Estas partes funcionan de forma reducida respecto de un sistema en producción. La tabla indica qué haría falta para completarlas. Las causas y los límites de escala están en el [diseño técnico](docs/srd.md#cuellos-de-botella-y-cómo-escalaría).

| Parte | Cómo funciona en la demo | Qué haría falta en producción |
| --- | --- | --- |
| Inferencia | Un integrante lleva el ZIP y el UUID a Colab, ejecuta Train004 y vuelve a importar el JSON. Compose no ejecuta el modelo. [ADR 004](docs/adr/004-inferencia-en-colab.md). | Un trabajador con GPU que tome los estudios `validated` de la cola y publique el informe sin pasos manuales. |
| Datos de las pruebas | Las pruebas de integración generan resonancias DICOM sintéticas (`tests/conftest.py`). La publicación y la exportación se prueban con puntajes sintéticos. | Un conjunto de estudios autorizados y desidentificados para pruebas de regresión del modelo. |
| Datos reales | Los estudios RSNA y el checkpoint no están en el repositorio. Cada integrante los obtiene con su propia autorización. La preparación se comparó con una muestra axial pública de TCIA. | Un acuerdo de uso de datos con la institución y un repositorio de imágenes con acceso controlado. |
| Acceso | No hay autenticación ni permisos por estudio. La API escucha sólo en `127.0.0.1`. | Usuarios, roles y permisos por estudio, además de un registro de auditoría de las consultas. |
| Almacenamiento | El ZIP queda en un volumen local de Docker que comparten la API y el procesador. No hay respaldos automáticos. | Almacenamiento de objetos con versiones y respaldos de PostgreSQL y de los archivos. |
| Retención y borrado | No hay una política implementada. Los estudios quedan guardados hasta que se borran los volúmenes. | Un plazo de retención y un procedimiento de supresión que abarque la base, los archivos y los respaldos. |
| Despliegue | No hay un servidor permanente. GitHub Actions levanta el paquete en un entorno efímero y lo descarta. [ADR 003](docs/adr/003-entrega-local.md). | Un entorno de staging y otro de producción, con despliegue desde la rama principal. |
| Evaluación clínica | El sistema reproduce los puntajes del modelo, pero no mide su precisión diagnóstica. | Una validación clínica con un conjunto independiente y la revisión de profesionales. |

## Levantar la base local

Necesitás Docker con Compose y Python 3. Desde la raíz del repositorio, levantá la API, PostgreSQL y el procesador con estos comandos.

```sh
python3 scripts/configure.py
docker compose up -d --build --wait
curl -fsS http://127.0.0.1:8086/api/health
```

La respuesta esperada es `{"status":"ready"}`. El primer comando genera las claves de PostgreSQL en `.env` y conserva las existentes en los siguientes arranques. La API escucha en el puerto local 8086. [Abrir Artia](http://127.0.0.1:8086/) · [API interactiva](http://127.0.0.1:8086/docs).

### Usar Airflow con Colab

Para la demo con orquestación, ejecutá estos comandos desde el proyecto en la misma terminal. Compose usa Airflow como procesador local.

```sh
python3 scripts/configure.py --airflow
export COMPOSE_FILE=compose.yaml:compose.airflow.yaml
export COMPOSE_ENV_FILES=.env,.env.airflow
docker compose up -d --build --wait
```

Abrí el DAG `rsna_study` con el usuario `operador`. Para consultar la clave generada en tu terminal, usá `docker compose exec procesador cat /opt/airflow/simple_auth_manager_passwords.json.generated`. [Abrir Airflow](http://127.0.0.1:8087).

1. Cargá el ZIP por la API. Airflow valida cada UUID y registra el resultado en Artia.
2. Cuando el estudio esté en `validated`, llevá el ZIP y el UUID al cuaderno de Colab. El cuaderno prepara las ventanas y ejecuta Train004.
3. Descargá el JSON de Colab y ejecutá `docker compose exec -T api python -m rsna_service.importar_informe < informe.json`. Airflow publica los 12 puntajes en el siguiente ciclo disponible. Cuando el estado sea `completed`, podés descargar JSON y CSV.

Para detener la demo y conservar los datos, ejecutá `docker compose stop` en esa terminal. [Decisión sobre Airflow](docs/adr/005-orquestacion-con-airflow.md).

### Levantar una versión probada

En la ejecución de GitHub Actions descargá el artefacto `artia-local-…` y descomprimí el ZIP. Desde esa carpeta verificá la suma y extraé el paquete.

```sh
shasum -a 256 -c SHA256SUMS
tar -xzf artia-local.tar.gz
cd artia
python3 scripts/configure.py
docker compose up -d --build --wait
```

El archivo `COMMIT` identifica la versión. Cada PR genera un paquete de prueba y cada integración en `main` genera uno de la rama principal. [Decisión sobre la entrega local](docs/adr/003-entrega-local.md).

Los artefactos de Actions vencen a los siete días. Para conservar una versión, por ejemplo la de la entrega, etiquetá su commit de `main` y subí la etiqueta. El flujo `release.yml` comprueba que el commit esté en `main`, arma el mismo paquete y lo publica en **Releases** junto con `COMMIT` y `SHA256SUMS`. Para levantarlo se usan los mismos pasos de arriba.

```sh
git tag -a v1.0.0 -m "Entrega final del TP" <commit-de-main>
git push origin v1.0.0
```

## Probar una carga

Si tenés un estudio RSNA local, podés armar el ZIP desde su carpeta. El catálogo es opcional. Cuando lo incluís, el ZIP conserva las series de ese estudio en el orden del catálogo. Con los mismos cortes, catálogo y versión del compresor se obtiene el mismo ZIP aunque cambien las fechas de los archivos.

```sh
python3 scripts/package_study.py /ruta/train_series/UID .runtime/estudio.zip --catalog /ruta/train_series.csv
```

Desde la web podés arrastrar el ZIP, copiar el UUID, ver la calidad y seguir los eventos. Cuando se publique el informe, la misma pantalla muestra los 12 puntajes y las descargas en CSV y JSON. [Sobre el servicio](http://127.0.0.1:8086/servicio.html).

En la API interactiva, abrí `POST /api/studies`, elegí **Try it out**, seleccioná un ZIP y ejecutá la carga. Si preferís la terminal, reemplazá la ruta del ejemplo por la de tu archivo.

```sh
curl -i -H 'Content-Type: application/zip' \
  --data-binary '@/ruta/al/estudio.zip' http://127.0.0.1:8086/api/studies
```

1. La primera respuesta trae `202`, un identificador y la dirección de consulta en la cabecera `Location`.
2. Consultá esa dirección con `GET /api/studies/{id}`. El historial empieza en `queued`. El procesador comprueba el SHA-256 y los encabezados DICOM. Deja el estudio en `validated` con el resumen de calidad, en `rejected` con el motivo de rechazo o en `failed` si hubo una falla técnica. Después de corregir esa falla, `POST /api/studies/{id}/retry` abre un nuevo intento. [Decisión sobre la cola y los reintentos](docs/adr/002-validacion.md).
3. Volvé a enviar exactamente el mismo archivo. La API responde `200` con el mismo identificador y `duplicate: true`. La comparación usa los bytes del ZIP. Si volvés a comprimir el estudio, la huella puede cambiar.

La base acepta hasta 800 MiB por carga y comprueba el formato del contenedor ZIP. Para probar la recepción alcanza con un ZIP de prueba.

### Validar los cortes de una carga

Reemplazá `UUID` por el identificador que devolvió la API. La herramienta lee el ZIP del volumen y devuelve cuántos cortes y series contiene, sus planos y el origen de los metadatos. Para un ZIP mezclado de dos estudios devuelve el código `multiple_studies`.

```sh
docker compose run --rm --build validar /state/bronze/UUID.zip
```

El comando lee el ZIP desde un volumen de sólo lectura, imprime el resultado y descarta los archivos temporales que usó para revisar los encabezados.

## Preparar las ventanas de imagen

Desde el repositorio y con Python 3.11, el mismo comando prepara un estudio en la Mac o en Colab. La salida requiere una carpeta nueva.

```sh
python -m pip install -r requirements/preparacion.txt
python -m rsna_service.preparar estudio.zip .runtime/preparado
```

`ventanas.npz` guarda 30 ventanas de tres cortes de 224 × 224. La máscara indica qué ventanas tienen imágenes de una misma serie. En una muestra sólo axial se usan seis. `preparacion.json` registra las huellas del ZIP y de las ventanas. La geometría de 44 cortes y el orden de los planos corresponden al [lector usado por Germán](https://github.com/Gerx07/mia203-rsna-pipeline/blob/1710993496375a52e31231f30c4d0b704a9ad0b2/rsna_service/rsna_core/geometry.py), adaptado del [corpus Knee RAPTOR](https://www.kaggle.com/datasets/dreaddevelopment/knee-raptor-corpus).

## Ejecutar el modelo en Colab

Desde un checkout de esta rama podés crear el paquete de Colab con Git. Sólo incluye el código y las dependencias fijadas en el commit.

```sh
mkdir -p .runtime
git archive --prefix=artia/ -o .runtime/artia-local.tar.gz HEAD -- \
  'rsna_service/*.py' rsna_service/model_manifest.json notebooks/Train004_en_Colab.ipynb \
  requirements/colab.txt requirements/preparacion.txt requirements/dicom.txt
```

Abrí el [cuaderno de Train004](notebooks/Train004_en_Colab.ipynb) en un entorno alojado en Google Colab. Usá el paquete de esta versión, el ZIP autorizado que cargaste en Artia, su UUID y el `best.pt` de Germán. El cuaderno comprueba el modelo antes de instalar dependencias y descarga `informe.json` cuando termina. La ejecución usa la GPU asignada por Colab si está disponible.


El cuaderno reconoce `estudio-demo.zip` o `estudio.zip` y el checkpoint de Drive o `best.pt`. Si hay varios archivos o usás otro nombre, indicá sus rutas en la primera celda. Para repetir el caso de referencia, pegá el valor de `raw_sha256` del JSON de referencia en `sha256_esperado`. Se verifica el ZIP antes de instalar las dependencias y de ejecutar el modelo.

El informe identifica el estudio, los pesos y la preparación. Contiene un puntaje finito entre 0 y 1 por cada uno de los 12 hallazgos. La arquitectura y las etiquetas provienen de la [implementación de Germán](https://github.com/Gerx07/mia203-rsna-pipeline/tree/1710993496375a52e31231f30c4d0b704a9ad0b2/rsna_service). Para demostrar resultados entrenados hace falta una corrida con ese checkpoint.

### Reproducción en una estación de corrección

La ejecución habitual del equipo es en Colab. Una estación Linux de corrección que tenga autorización sobre los datos y el checkpoint también puede ejecutar el mismo programa completamente en local. Con Python 3.11 y la base del proyecto levantada, usá la versión CPU del entorno de Germán y reemplazá `UUID` por el de la carga.

```sh
python3.11 -m venv .runtime/modelo
.runtime/modelo/bin/python -m pip install torch==2.9.1 torchvision==0.24.1 --index-url https://download.pytorch.org/whl/cpu
.runtime/modelo/bin/python -m pip install -r requirements/colab.txt
.runtime/modelo/bin/python -m rsna_service.inferir_colab estudio.zip best.pt UUID .runtime/informe.json
docker compose exec -T api python -m rsna_service.importar_informe < .runtime/informe.json
```

El arranque normal de Compose deja la inferencia a cargo del operador. La aceptación de este recorrido con los pesos exactos sigue pendiente. [Versiones de PyTorch para CPU](https://pytorch.org/get-started/previous-versions/).

## Recuperar el informe en la Mac

Desde el directorio del proyecto, importá el archivo que descargaste de tu sesión de Colab. El estudio tiene que estar validado. Después reemplazá `UUID` por su identificador.

```sh
docker compose exec -T api python -m rsna_service.importar_informe < informe.json
curl -fS -o puntajes.json http://127.0.0.1:8086/api/studies/UUID/report.json
curl -fS -o puntajes.csv http://127.0.0.1:8086/api/studies/UUID/report.csv
```

El JSON incluye las huellas y la versión del modelo. El CSV contiene una fila con los 12 puntajes. Una consulta antes de la publicación devuelve `409`. Repetir la importación conserva el primer informe y su evento. Las pruebas de integración usan valores sintéticos en una base aislada. [Decisión sobre la inferencia en Colab](docs/adr/004-inferencia-en-colab.md).

## Qué se guarda

PostgreSQL guarda una fila por ZIP en `app.studies` y los eventos de cada intento en `app.study_events`. El archivo original queda en el volumen local `artifacts`, bajo `bronze/<id>.zip`. Al arrancar, el servicio `migrar` aplica las migraciones de calidad e informes una vez por base y conserva las cargas anteriores. [Decisión sobre el almacenamiento](docs/adr/001-almacenamiento.md).

Para detener el servicio y conservar los datos, usá `docker compose stop`. Para volver a levantarlo, usá `docker compose up -d --wait`.

## Identificar los pesos de Train004

Germán registró el tamaño y la huella del modelo en el [manifiesto](rsna_service/model_manifest.json). Si tenés una copia autorizada de `best.pt`, podés comprobarla con Python 3.11 o superior. El comando sólo lee los bytes. Cuando coinciden, imprime el nombre del experimento y el SHA-256.

```sh
python3 -m rsna_service.verificar_modelo /ruta/best.pt
```

## Recrear el estudio de referencia

El informe de referencia de Train004 corresponde a `estudio-demo.zip`, con 144 cortes DICOM de 5 series. Cada integrante debe obtener los datos con su propia cuenta y las autorizaciones de la competencia y de RSNA. El repositorio contiene la receta de reconstrucción y sus huellas. [Reglas de Kaggle](https://www.kaggle.com/competitions/rsna-knee-abnormality-detection/rules) · [Acuerdo de RSNA MIRA](https://www.rsna.org/mira-license).

Con `train_series.csv` y la carpeta del estudio obtenidos de la competencia, ejecutá desde la raíz del repo:

```sh
python3.11 -m scripts.recrear_estudio_demo localizar /ruta/rsna/train_series.csv
python3.11 -m scripts.recrear_estudio_demo reconstruir /ruta/rsna .runtime/estudio-demo.zip
```

El primer comando devuelve la ruta relativa del estudio dentro de la competencia, bajo `train_series/`. El segundo usa esa carpeta y el catálogo, verifica la cantidad de cortes y series y sólo guarda el ZIP si coincide con el SHA-256 original. En un Notebook privado de Kaggle con acceso autorizado, podés agregar la competencia como **Input** y usar la raíz montada. Así la reconstrucción lee sólo el catálogo y el estudio de referencia. [Cómo agregar datos en Kaggle](https://www.kaggle.com/docs/notebooks#Adding-Data-Sources).

La reconstrucción se verificó con Python 3.11 y zlib 1.2.13. La huella esperada es `d6a7cb369887913924e2158df431f5ae12e9d87e66d2812e96d6fba81a7d756d`. Con el ZIP verificado, las personas con permiso para usar esos insumos en Colab pueden seguir el [recorrido con el cuaderno de Train004](#ejecutar-el-modelo-en-colab). El UUID se toma de la carga en la instancia propia de Artia. Para comparar contra el informe de referencia se usan las huellas del ZIP y del checkpoint.

## Correr las pruebas

Las pruebas envían ZIP generados y resonancias sintéticas para comprobar la recepción, la validación y los rechazos por HTTP. Usan su propia base y sus propios volúmenes en el puerto 8088. Con Python 3.11 y Docker Compose, ejecutá estos comandos desde el repositorio.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements/dev.txt
python3 scripts/configure.py
RSNA_PORT=8088 docker compose -p artia-pruebas up -d --build --wait
.venv/bin/python -m pytest -q
RSNA_PORT=8088 docker compose -p artia-pruebas down
```

GitHub Actions también prueba las cargas simultáneas y verifica que se conserve el historial al recrear los contenedores.

## Consultar la actividad diaria

En `GET /api/metrics/daily?day=2026-11-27` podés consultar cuántos estudios se recibieron ese día UTC, cuántos bytes ocupan y en qué estado están al consultar. Si omitís la fecha, usa el día actual en UTC. Cada ZIP se cuenta una vez, aunque se haya enviado varias veces. El conteo sale de `app.studies`. Los eventos de una misma carga sirven para reconstruir su historial.

```sh
curl -fsS "http://127.0.0.1:8086/api/metrics/daily?day=2026-11-27"
```

### Analítica y calidad de datos con dbt

Desde la misma configuración de Compose, ejecutá el servicio de analítica. Para la demo, la contraseña se genera en la terminal y queda en el entorno de esa sesión.

```sh
ARTIA_DBT_PASSWORD="$(python3 -c 'import secrets; print(secrets.token_hex(24))')"
export ARTIA_DBT_PASSWORD
docker compose -f compose.yaml -f compose.analitica.yaml run --rm analitica
docker compose exec -T db psql -U postgres -d rsna \
  -c 'SELECT * FROM mart.actividad_diaria ORDER BY dia_utc DESC'
```

Con Airflow, incluí también `-f compose.airflow.yaml` después de `-f compose.yaml` y usá los archivos de entorno de ese modo. dbt crea cuatro vistas con estudios, hallazgos, puntajes publicados y actividad UTC. Sus pruebas verifican que cada estudio publicado tenga exactamente los 12 hallazgos, puntajes válidos y un evento de publicación. [Decisión sobre la capa analítica](docs/adr/006-analitica-con-dbt.md).
