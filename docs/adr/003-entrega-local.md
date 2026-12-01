# Desplegar el paquete que pasó las pruebas

La demo tiene que arrancar en las computadoras del equipo y de quien la evalúe. Germán distribuyó imágenes Linux amd64 con su suma SHA-256. Con imágenes ya construidas, el arranque es más rápido. En una Mac con otro procesador, esa entrega necesita emulación o imágenes para ambas arquitecturas.

Para Artia empaquetamos el código del commit probado junto con Compose, sus dependencias y las instrucciones. Docker construye en la arquitectura del equipo. El primer arranque requiere conexión para descargar imágenes y dependencias. La huella identifica el paquete de fuentes. La imagen resultante también depende de las imágenes base disponibles al construir.

En cada PR, GitHub Actions ejecuta las pruebas de integración. Si pasan, otro entorno extrae el paquete y levanta la aplicación desde ese directorio. Comprueba la salud de la API y la recepción de un ZIP antes de guardar el artefacto en el repositorio privado durante siete días. El flujo se vuelve a ejecutar al integrar un cambio en `main`. El archivo `COMMIT` identifica la revisión probada, que en una PR corresponde a la combinación de sus cambios con la rama de destino.

Un servidor permanente permitiría abrir la demo por Internet y requeriría gestionar acceso y almacenamiento fuera de la computadora. El despliegue efímero nos alcanza para probar la instalación local en cada cambio.
