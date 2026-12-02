# Ensayo de la presentación de Artia

Reservá unos seis minutos para mostrar una carga, seguir su historial y explicar dos decisiones. Antes de grabar, probá desde una copia limpia el commit que el equipo piensa integrar. Los cambios que todavía están en revisión se pueden ensayar juntos en una copia local.

| Minuto | Qué mostrar | Pregunta para defender |
| --- | --- | --- |
| 0–1 | El problema del usuario, el ZIP autorizado y la diferencia entre un estudio, una serie y un corte. | ¿Qué identifica Artia cuando recibe dos veces el mismo archivo? |
| 1–2 | Subir el ZIP y abrir el UUID. Comparar el reenvío con la primera carga. | ¿Por qué PostgreSQL guarda el historial y el volumen guarda los archivos? |
| 2–3 | Abrir los eventos y el resumen de calidad. La muestra axial de TCIA tiene 50 cortes en dos series. Un ZIP sintético que mezcla estudios permite mostrar el rechazo. | ¿Por qué la carga HTTP puede terminar antes que la validación? |
| 3–4 | Mostrar cómo el lector ordena los cortes y enmascara los planos ausentes. En la muestra axial hay seis ventanas válidas de 30. | ¿Qué cambiaría si ordenáramos por nombre de archivo? |
| 4–5 | Con el checkpoint verificado, mostrar su corrida en Colab, importar el JSON y comparar ambas exportaciones. Si los pesos siguen pendientes, mostrar la validación real y distinguir la prueba de exportación con datos sintéticos. | ¿Qué verifican las huellas del ZIP y del modelo? |
| 5–6 | Mostrar el ensayo cronometrado, una PR revisada y la ejecución de Actions que levantó el paquete. | ¿Qué incluye el tiempo del usuario que no aparece en el tiempo de inferencia? |

## Medir el recorrido

Usá el mismo ZIP que llevarás a Colab. La terminal imprime el UUID al recibirlo y espera mientras se importa el informe en otra terminal. Para ensayar sólo la recepción y la calidad, agregá `--hasta validacion`. La preparación, el cuaderno y la importación se incorporan en las PRs [#9](https://github.com/MauroProto/artia-resonancia/pull/9), [#10](https://github.com/MauroProto/artia-resonancia/pull/10) y [#11](https://github.com/MauroProto/artia-resonancia/pull/11).

```sh
mkdir -p .runtime
python3 scripts/ensayar_recorrido.py /ruta/estudio.zip --espera 900 > .runtime/ensayo.json
```

Para repetir la aceptación en una estación local con los pesos originales, usá `--checkpoint-local /ruta/best.pt --referencia /ruta/referencia-estudio-demo.json`. Esa opción ejecuta el módulo de Colab con CPU, importa el informe en el contenedor `api` y comprueba los 12 puntajes contra la referencia. Usá una carga nueva para medir la inferencia de esa corrida. [Entorno de corrección](../README.md#reproducción-en-una-estación-de-corrección).

El cronómetro empieza antes del envío y termina después de descargar y comparar JSON y CSV. La meta del PRD es 90 segundos para una carga nueva con informe completo. El comprobante deja esa meta sin evaluar en un reenvío o en un ensayo que termina en la validación. Para repetir la medición inicial se puede usar un proyecto de Compose de prueba con volúmenes propios.

## Revisión del equipo

Para cada cambio, vinculamos la necesidad del PRD con una prueba que otra persona pueda repetir. En la revisión se puede discutir una alternativa concreta y responder en la PR con el resultado del ensayo. Al cerrar la entrega, registren el commit integrado en `main`, la fuente de los datos, qué aportó realmente cada integrante y qué quedó pendiente. El video final y la entrega en el campus quedan a cargo del equipo.

El recorrido adapta el [guion de Germán](https://github.com/Gerx07/mia203-rsna-pipeline/blob/1710993496375a52e31231f30c4d0b704a9ad0b2/docs/demo.md) y su prueba de aceptación al uso de Colab.
