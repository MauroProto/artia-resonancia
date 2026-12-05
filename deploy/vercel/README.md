# Artia Resonancia en Vercel

La demostración ejecuta Train004 con los mismos pesos, preparación y etiquetas que la estación local. Ambas versiones comparten la interfaz, que parte del trabajo de Germán. Vercel Container Runtime ejecuta el modelo cuando llega un ZIP. [Demo desplegada](https://artia-resonancia.vercel.app) · [Interfaz de origen](https://github.com/MauroProto/artia-resonancia/pull/14) · [Container Runtime](https://vercel.com/docs/functions/runtimes/container).

## Probar la demostración

Elegí **Probar estudio real**, descargá su ZIP para cargarlo vos o seleccioná los DICOM públicos o anonimizados de tu estudio. El navegador reúne los DICOM en un ZIP para la carga, con un límite de 24,5 MB comprimidos. Después de validar las imágenes y correr Train004, podés consultar el historial y descargar los 12 puntajes en JSON y CSV. Un nuevo envío del mismo ZIP conserva el UUID dentro de la sesión. El historial se recupera en el mismo navegador. La API distingue las sesiones por una cookie firmada. Si usás `curl`, guardá la cookie con `-c` y volvé a enviarla con `-b`.

El visualizador usa 50 cortes axiales de una rodilla de la colección Soft-tissue-Sarcoma. Se seleccionaron dos series y se empaquetaron sin modificar los píxeles. [Vallières, Freeman, Skamene y El Naqa, TCIA, 2015](https://doi.org/10.7937/K9/TCIA.2015.7GO2GSKS) · [Licencia CC BY 3.0](https://creativecommons.org/licenses/by/3.0/).

## Volver a desplegar

El proyecto de Vercel se llama `artia-resonancia`. El contenedor recibe `PORT=8000`, `ARTIA_SESSION_SECRET` y el `BLOB_READ_WRITE_TOKEN` del almacenamiento privado conectado. Este almacén contiene el modelo en `train004/best.pt` y los informes por sesión. Para conservar el historial, usá el mismo secreto de sesión al volver a publicar. El proyecto de Vercel recibe los archivos generados en una carpeta nueva.

```sh
python3 deploy/vercel/preparar.py /ruta/estudio.zip .runtime/paquete-vercel
vercel link --cwd .runtime/paquete-vercel --project artia-resonancia --scope mprotocassina15-gmailcoms-projects
vercel deploy --prod --cwd .runtime/paquete-vercel --scope mprotocassina15-gmailcoms-projects
```

El perfil de Vercel guarda el estado y los informes en Blob privado. Los archivos de una carga en partes se eliminan al finalizar. Los archivos de un intento fallido quedan disponibles al reintentar. La estación local del TP usa PostgreSQL y Docker Compose. Su recorrido de corrección sigue en la guía de la raíz del proyecto. [Corrección local](../../docs/demo.md) · [Almacenamiento privado](https://vercel.com/docs/vercel-blob/private-storage).
