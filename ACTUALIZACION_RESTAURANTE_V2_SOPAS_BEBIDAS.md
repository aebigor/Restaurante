# Restaurante — actualización V2 (18/12/2026)
Esta revisión se aplica sobre el código de la entrega anterior, conservando las funciones de caja, productos, pedidos, menú configurable y adicionales. No requiere borrar ni reiniciar la base de datos. No modificar `backend/.env`.

## Instalación en la misma base de pruebas
1. Detener el servidor. Respaldar el proyecto y PostgreSQL.
2. Extraer la nueva carpeta del ZIP. Usar la configuración y entorno virtual existentes.
3. En la terminal, desde la raíz del proyecto, ejecutar:
   ```powershell
   cd backend
   python -m alembic current
   python -m alembic upgrade head
   python -m alembic current
   cd ..
   python run.py
   ```
   La nueva revisión esperada es `20261218_soup_timing`. Si ya se ejecutó la revisión `20261218_restaurant_flow`, solo se aplica la migración incremental. Las instalaciones anteriores ejecutan las dos migraciones pendientes en orden. No ejecutar `alembic stamp`.
4. Recargar con Ctrl+F5 administración, mesero y pantalla de cocina.

## 1. Administración: configurar corriente
- Ir a **Platos > Editar > Almuerzo corriente**.
- Activar «Entregar sopa antes del plato fuerte».
- Tiempo de preparación del plato: corresponde a la bandeja (por ejemplo 10 minutos).
- Tiempo de la sopa: campo nuevo, inicialmente 2 minutos, configurable.
- «Avisar automáticamente al mesero al terminar este tiempo» activado por defecto; desactivarlo permite dejar la sopa en rojo hasta que cocina confirme.
- Se añade un grupo de elección única y obligatoria «Sopa», inicialmente con **Sopa de verduras** y **Sopa de pasta**. Si ya existe un grupo llamado Sopa, Sopas o Tipo de sopa, se conservan sus opciones del día y se exige una sola elección. Actualizar sus opciones cuando cambie la disponibilidad.
- El resto de grupos (principio, fuerte, guarnición, adicionales) sigue funcionando y se mantiene separado. Las opciones y recargos se validan en el servidor.

## 2. Cocina y Mesero
Los dos relojes empiezan al momento de llegada a cocina, no uno después del otro. Por ejemplo, para una comanda enviada a las 12:00:
| Hora | Sopa (2 min) | Bandeja (10 min) |
|---|---|---|
| 12:00 | En preparación, 2 min restantes | En preparación, 10 min restantes |
| 12:01 | Cocina puede marcar SOPA LISTA antes de vencer | Continúa el cronómetro |
| 12:02 | Si no se marcó antes, se genera el aviso automático y desaparece su bloque de producción | Quedan 8 min |
| 12:10 | Ya avisada o entregada | Se marca rojo si aún no está lista |

El aviso automático se procesa en el servidor y queda persistido. No depende de que el televisor esté abierto. La pantalla se sincroniza cada pocos segundos, el mesero recibe un aviso y aparece «Entregar sopa» junto al tipo de sopa. Cuando el aviso proviene del reloj, el mesero verifica que la sopa esté disponible antes de entregarla. Es un aviso basado en el tiempo, no una lectura física de la cocina. Se conserva el botón manual para adelantarlo. La bandeja se confirma manualmente; el vencimiento solo indica retraso. La entrega de la bandeja sigue bloqueada hasta entregar la sopa.

En la cocina, cada envío conserva la mesa y su identificador. Se muestran el tipo de sopa mientras está pendiente y las indicaciones del fuerte, principio y adicionales con tipografía más grande. El bloque de sopa se retira una vez avisada al mesero. En pedidos anteriores que no registraron el tipo de sopa, no se inventa una opción. Los pedidos ya enviados mantienen sus selecciones; en los nuevos se guarda el tiempo, el tipo y el modo de aviso.

## 3. Bebidas sin estación
- Crear una categoría **Bebidas** (también se reconocen Bebidas frías, Gaseosas, Jugos, Cervezas, Refrescos, Agua).
- La estación de la categoría es opcional y se deshabilita para bebidas.
- Crear o editar un producto de esa categoría: la estación y preparación se deshabilitan; el servidor guarda la bebida sin estación y tiempo cero.
- Al ordenar, las bebidas aparecen de inmediato con el botón «Entregar bebida» en el panel de mesero: no hay que pulsar «Bebida preparada» ni enviar a cocina.
- En mesas de pago anticipado, primero autoriza Caja. Se conserva el control de stock y el registro del cobro. Las bebidas antiguas con estación asignada se atienden directamente igualmente; al editarlas se retira su asociación.
- Para productos que no pertenecen a una categoría de bebida, sigue siendo obligatorio asignar una estación activa. El flujo online ya existente no se cambia.

## 4. Prueba de aceptación en la instalación
1. Editar corriente, seleccionar sopa de 2 min, bandeja de 10 min. Enviar dos variantes (verduras/pasta) con distintos fuertes/adicionales. Confirmar legibilidad y que cocina muestra los dos objetivos.
2. Marcar una sopa lista antes del plazo. Confirmar botón de entrega del mesero y retirada de solo esa sopa. Esperar al plazo de la otra y confirmar aviso automático, sin tocar la TV.
3. Cerrar la pantalla de cocina después de enviar otro corriente y esperar 2 min: el mesero debe recibir el aviso aun con la TV cerrada. Reabrir cocina; solo debe aparecer la bandeja pendiente.
4. Dejar vencer los 10 min de bandeja: comprobar que se vuelve roja; confirmar bandeja lista manualmente, entregar al cliente después de la sopa.
5. Desactivar aviso automático del corriente de prueba y comprobar que al vencer el tiempo de sopa esta se pone roja sin liberarse.
6. Crear una categoría Bebidas sin estación, crear producto con stock y sin estación, enviarlo al mesero y comprobar entrega en un botón y ausencia en cocina. Verificar disminución del stock y cuenta en Caja. Repetir con pago anticipado.
7. Revisar que los flujos anteriores (cuenta de icopor, productos, adicionales, comandas, caja) conservan el comportamiento.

## Pruebas ejecutadas del código
- 12 pruebas Python aisladas: configuración y selección de sopa, plazos, transición automática/manual, bebidas, extras y otros comportamientos anteriores.
- Node: prueba de cronómetros separados, transición en 120/600 segundos con render del tipo de sopa y retirada del bloque al quedar listo.
- Node: prueba de campos de producto y categoría de bebida sin estación.
- Compilación sintáctica de Python y JS, verificación estática de la cadena Alembic (único head nuevo).
- No levantamos la aplicación completa con PostgreSQL en el entorno de edición, que carece de SQLAlchemy y de un servidor PostgreSQL accesible. Ejecutar las pruebas de aceptación en una copia de la base antes de utilizar cuentas reales.
