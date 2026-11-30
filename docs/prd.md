# Artia Resonancia · producto y hoja de ruta

Propuesta para revisión de Mauro, Germán y Gonzalo. Adaptamos el [PRD de Germán](https://github.com/Gerx07/mia203-rsna-pipeline/blob/1710993496375a52e31231f30c4d0b704a9ad0b2/docs/prd.md) al repositorio de Artia.

## Usuario y alcance

Una persona que investiga resonancias de rodilla necesita cargar un estudio retrospectivo y recuperar los 12 puntajes junto con la versión del modelo. Quien opera la demo necesita saber en qué etapa está cada estudio y por qué se rechazó una carga. El alcance es académico. La integración hospitalaria y la evaluación de precisión clínica quedan para otro proyecto.

## Qué tiene que poder demostrar el equipo

| Prioridad | Necesidad | Cómo la comprobamos |
| --- | --- | --- |
| Imprescindible | Identificar una carga y evitar duplicados | Dos envíos del mismo ZIP devuelven el mismo identificador y un solo evento de recepción. |
| Imprescindible | Comprobar que los cortes pertenecen a una sola RM | Un ZIP real aprobado para la demo informa sus cortes y series. Un archivo que mezcla dos estudios devuelve un motivo de rechazo. |
| Imprescindible | Obtener un informe reproducible | Train004 devuelve 12 puntajes finitos entre 0 y 1. El informe identifica el ZIP y los pesos por SHA-256. |
| Imprescindible | Consultar y exportar el resultado | El equipo recupera el mismo informe por su identificador después de recrear los contenedores y compara los puntajes de JSON y CSV. |
| Deseable | Entender la operación | Una consulta por día permite contar estudios recibidos, completados y rechazados. |

La meta inicial de tiempo es 90 segundos desde la carga hasta el informe para un estudio de referencia. Registraremos el tamaño, la máquina, los hilos y el tiempo de cada etapa. Los reportes sólo expondrán identificadores de Artia y datos agregados del procesamiento. Los estudios y los pesos se obtendrán por los canales autorizados.

## Orden de trabajo

1. Partimos de la recepción y el historial que ya pasaron las [pruebas de la base inicial](https://github.com/MauroProto/artia-resonancia/commit/ef2ad875e3318c042c4dfc16cf8e3dd633bf7074). Repetir la carga después de un reinicio comprueba la persistencia.
2. Empaquetar un estudio y validar sus encabezados. Guardar el resultado de calidad, los motivos de rechazo y los cambios de estado en PostgreSQL.
3. Preparar las ventanas de imagen y ejecutar en Colab una prueba con el checkpoint exacto. Comparar los 12 puntajes contra una referencia del mismo estudio y dejar asentada la tolerancia.
4. Conectar la inferencia con la cola y la consulta de informes. Comparar un proceso trabajador simple con Airflow según los reintentos, la trazabilidad y el costo de operarlos. Registrar la decisión en un ADR.
5. Ensayar desde una copia limpia el arranque local, los requisitos de tiempo y el recorrido completo con datos reales. Completar el diseño técnico, el video y el commit de entrega.

## Próxima revisión del equipo

| Trabajo en revisión | Evidencia | Qué falta para cerrarlo |
| --- | --- | --- |
| Recepción, calidad y preparación | Mismo UUID al reenviar un ZIP. Conteos DICOM y ventanas comparados con el lector de Germán. | Revisar las PRs y repetir el ensayo desde el commit que se integrará a `main`. |
| Inferencia e informes | Cuaderno con el checkpoint fijado. Publicación y exportación probadas con un vector sintético. | Recibir los pesos, ejecutar un caso autorizado en Colab y comparar sus 12 resultados con la referencia del mismo estudio. |
| Presentación | Guion y comando para medir desde la carga hasta ambas descargas. | Verificar el objetivo de 90 segundos, grabar el video de 5 a 10 minutos y acordar el commit de entrega. |

Cada cambio tiene una PR y una prueba que otro integrante puede repetir. En la revisión anotamos los aportes y las decisiones que efectivamente tomó el equipo. [Diseño del sistema](https://github.com/MauroProto/artia-resonancia/pull/8) · [Ensayo de presentación](https://github.com/MauroProto/artia-resonancia/pull/12).
