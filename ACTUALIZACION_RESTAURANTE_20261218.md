> **Nota V2:** los detalles de sopas y bebidas de este documento fueron actualizados. Consulta primero ACTUALIZACION_RESTAURANTE_V2_SOPAS_BEBIDAS.md para instalar y usar los nuevos flujos.

# Actualización de operación del restaurante — 18/12/2026

Se conserva el proyecto original: FastAPI, PostgreSQL, Alembic, plantillas y estilos existentes. Los cambios de presentación se limitan a los controles y la agrupación de comandas que exige el nuevo flujo.

## Instalación segura (sobre una copia de la instalación)

1. Detener el servidor y realizar un respaldo de la base PostgreSQL y del código que se utiliza actualmente.
2. Extraer este ZIP en una carpeta nueva. Mantener la configuración local original `backend/.env` y el entorno virtual / dependencias que utiliza la instalación. No se incluye una nueva contraseña ni se modifica la base remota.
3. Desde la carpeta del proyecto, activar el entorno virtual. En PowerShell:
   ```powershell
   cd backend
   python -m alembic current
   python -m alembic upgrade head
   python -m alembic current
   cd ..
   python run.py
   ```
   La revisión esperada es `20261218_restaurant_flow`. No usar `stamp` para omitir una migración: este cambio añade columnas necesarias. Si la instalación tiene migraciones distintas o un error, detenerse y revisar antes de usar datos de producción.
4. Iniciar sesión con los usuarios habituales de administración, mesero, cocina y Caja; recargar las páginas con Ctrl+F5. Validar en una mesa de prueba antes de atender clientes.

## Administrador: menú diario, picadas y adicionales

En **Platos → Editar**, abre un plato existente (o crea otro). En **Opciones del plato / menú del día** puedes crear, actualizar o eliminar grupos. Cada grupo admite elección obligatoria u opcional, única o múltiple. Una opción por línea; el símbolo `|` permite definir un recargo entero en pesos colombianos por unidad del plato.

Ejemplo para un almuerzo corriente (son ejemplos, no precios ni platos impuestos al negocio):

- Activa «Entregar sopa antes del plato fuerte».
- Grupo Sopa, elección obligatoria, única: escribe las sopas ofrecidas hoy.
- Grupo Principio, obligatorio, único: escribe Lentejas, Frijoles, Pasta (cada uno en una línea).
- Grupo Fuerte, obligatorio, único: Pollo, Res, Cerdo.
- Grupo Adicionales, opcional, múltiple: Arroz | 2000 y Carne adicional | 5000.

Para la picada, crea un grupo «Tipo de carne» y otro «Extras», con opciones como Carne doble | 5000. El precio base se conserva; el servidor valida las selecciones y suma los recargos. Al cambiar las opciones para el día siguiente, los pedidos ya enviados conservan el precio e indicaciones anteriores.

La migración crea la categoría **Adicionales** si no existía. Para vender una porción sola, crear un plato como «Porción de arroz» o «Porción de carne» en esa categoría, seleccionar su estación, precio y tiempo de preparación, y agregarlo al menú activo con el módulo Menús existente. No se han inventado platos ni precios reales.

## Mesero

- En platos configurados aparece «Personalizar +». Seleccionar los grupos, revisar el precio y añadir. Las variantes distintas quedan como líneas diferentes; + y − de cada línea conservan su misma configuración.
- Una categoría llamada Bebidas (incluidas variantes como Bebidas frías, Gaseosas, Jugos, Refrescos, Cervezas o Agua) se atiende directamente por el mesero. En la comanda activa aparecerá «Bebida preparada», y luego «Entregar». No se genera una fila para la pantalla de cocina. En una mesa de pago anticipado primero autoriza Caja.
- Para corriente: la cocina marca «Sopa lista», el mesero recibe el estado «Entregar sopa». El fuerte puede prepararse en paralelo, pero no puede marcarse entregado al cliente hasta entregar la sopa.
- Se mantiene una sola cuenta/comanda contable por sesión de mesa. Cada pulsación de Enviar pedido tiene un identificador de envío propio para cocina.

## Cocina

- La pantalla agrupa los artículos de cada envío con mesa, comanda e identificador de envío. Muestra las selecciones / indicaciones debajo del nombre del plato.
- El tiempo comienza con la llegada del plato a cocina, sin tener que pulsar iniciar. Al alcanzar el tiempo configurado (10 min = 600 segundos), pasa a rojo y muestra el exceso de tiempo; recargar la página no reinicia el cronómetro.
- Un tiempo configurado en 0 indica sin límite. El objetivo se guarda para pedidos del mesero nuevos; para registros antiguos se utiliza el tiempo del plato.
- «Listo para el mesero» o «Plato fuerte listo» se conserva como confirmación manual de preparación real. No se declara comida lista automáticamente al vencer el objetivo.
- La sopa se confirma con un botón separado en la estación asignada al plato. Después puede marcarse el fuerte listo. Se mantiene historial de preparaciones resueltas.
- Los pedidos online conservan su flujo de confirmación de Caja y envío a estación. Para el mesero, el pago anticipado libera la comanda después del cobro.

## Caja

Abrir una cuenta de mesa. «Para llevar + $1.000» registra exactamente un cargo por cuenta y se refleja en su saldo, resumen y cobro. El botón cambia a «Quitar icopor», y puede revertirse antes de registrar ningún pago. No se aplica automáticamente a domicilios ni pedidos online; sus cargos siguen su flujo previo.

## Productos

Se corrigieron los UUID de los botones y se agregaron las rutas de lectura individual, actualización y eliminación con permisos de administrador. Se conserva stock en edición y configuración de receta. «Eliminar» archiva el producto, lo retira del catálogo y conserva los registros históricos en lugar de borrar una referencia usada en ventas. Los códigos históricos se conservan.

## Verificación antes de producción

1. Desde Administración: editar un producto, cambiar precio y stock, guardar, volver a abrirlo y comprobar. Eliminar un producto de prueba y verificar que ya no aparece en catálogo.
2. Crear/configurar un corriente de prueba con grupo obligatorio y recargo opcional. En Mesero, enviar dos variantes del mismo plato. Verificar cantidades, selecciones, subtotales y que Caja muestra el recargo correcto.
3. Enviar una bebida y un plato a la misma mesa. La bebida no debe aparecer en la TV, el plato sí. Marcar y entregar la bebida desde Mesero.
4. Configurar un plato de prueba a 1 minuto. Enviar, comprobar tiempo en verde/no atrasado hasta 59 s y rojo desde 60 s. Refrescar y verificar el tiempo. Marcarlo listo; comprobar aviso y entrega.
5. Enviar un corriente de prueba. Marcar sopa lista, comprobar que Mesero puede entregarla y no puede entregar el fuerte antes de la sopa. Marcar fuerte listo y entregarlo.
6. Enviar dos veces a una misma mesa y también a otra mesa. Se espera agrupación por envío, no cuentas duplicadas.
7. En Caja, seleccionar para llevar, revisar que añade $1.000 una vez, quitarlo, activarlo, cobrar y verificar que el importe no cambia tras pagar.
8. Repetir con una mesa de pago anticipado y un pedido online; verificar que sus flujos se conservan.
9. Confirmar que el menú público y el historial muestran correctamente los platos existentes.

## Pruebas técnicas

En `backend`:
```powershell
python -m unittest discover -s tests -v
node tests/test_kitchen_timer.cjs
python -m compileall -q app alembic/versions
```

En el entorno de edición se aprobaron las 7 pruebas unitarias de reglas, la prueba del cronómetro con 599/600/615 segundos y objetivo sin límite, la compilación sintáctica Python y la comprobación sintáctica de archivos JS. No se ejecutó un servidor FastAPI conectado a PostgreSQL: el entorno de edición no tenía SQLAlchemy/PostgreSQL y no permitió descargar las dependencias. La migración y los flujos de integración requieren la comprobación anterior en una base de pruebas de la instalación.
