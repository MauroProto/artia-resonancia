# ADR 004 · Ejecutar Train004 en Colab y recuperar el informe

El equipo dispone de cómputo en Colab. El servicio de recepción y consulta tiene que funcionar en la computadora donde se corrige el TP.

| Alternativa | Ventaja | Costo para Artia |
| --- | --- | --- |
| Modelo dentro del procesador local | Automatiza todo con Compose | Instala PyTorch y ejecuta la red en la computadora del equipo. |
| Servicio remoto permanente | La API podría iniciar cada cálculo | Requiere credenciales, alojamiento y un servicio disponible aun fuera de la demo. |
| Sesión de Colab e importación del resultado | Usa el cómputo disponible y mantiene la consulta local después de cerrar Colab | Un integrante debe llevar el ZIP a Colab y traer el JSON. |

Para la demo elegimos la tercera opción. El cuaderno recibe el mismo ZIP y su UUID, verifica el checkpoint y genera 12 valores. El operador de la estación importa el archivo desde la terminal. El importador compara el UUID y la huella del ZIP con la carga validada, exige el modelo registrado y conserva el primer resultado. PostgreSQL confirma los puntajes, el informe y el evento de finalización juntos.

Las huellas permiten comparar archivos. El origen del informe depende de que el operador lo obtenga de su sesión autorizada. Una integración multiusuario necesitaría autenticar al productor y controlar el acceso a los estudios. Para medir el objetivo de tiempo del PRD hay que incluir la transferencia a Colab y el regreso del informe.
