# Dónde guardar cada estudio recibido

Un usuario puede volver a enviar un ZIP si perdió la respuesta de la primera carga. Necesitamos que recupere el mismo identificador y que quede una sola recepción en el historial. También necesitamos conservar el archivo tal como llegó para que más adelante se pueda repetir el procesamiento.

## Alternativas

Guardar el ZIP como un campo binario en PostgreSQL permitiría confirmar archivo y registro en una transacción. También haría pasar por la base archivos de hasta 800 MiB cada vez que el procesador necesite leerlos. Guardar todo en carpetas facilitaría la lectura de imágenes, pero dos cargas simultáneas tendrían que coordinarse para asignar un solo identificador y registrar un solo evento.

## Decisión

Conservamos el diseño de Germán. El ZIP va a un volumen local y PostgreSQL guarda el identificador, la huella SHA-256, el tamaño y el estado. Una restricción de unicidad sobre la huella resuelve los reenvíos simultáneos. El alta y su primer evento comparten una transacción. La API termina de escribir el archivo antes de confirmar la fila.

Esta decisión permite que el futuro procesador abra el ZIP directamente. A cambio, un respaldo necesita ambos volúmenes. Si el proceso se interrumpe entre el renombrado del archivo y la confirmación de la transacción, puede quedar un ZIP sin fila. El identificador en el nombre permite cotejar los archivos con la tabla.
