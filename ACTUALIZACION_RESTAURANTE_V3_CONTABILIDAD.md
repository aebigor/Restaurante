# Restaurante — V3: módulo de contabilidad (18/12/2026)
Esta versión incorpora el perfil Contador, el reporte semanal, el detalle de los cierres y la exportación a Excel. Incluye las actualizaciones anteriores de cocina, mesero, bebidas, productos, menú y Caja.

## Instalación incremental
1. Detener el servidor y respaldar la carpeta actual y la base PostgreSQL. Extraer este ZIP en una carpeta aparte.
2. Conservar el archivo `backend/.env` y el entorno Python de la instalación anterior. No sustituir credenciales ni volver a ejecutar los scripts seed en producción.
3. Activar el entorno virtual existente y, desde la nueva raíz:
   ```powershell
   cd backend
   python -m alembic current
   python -m alembic upgrade head
   python -m alembic current
   cd ..
   python run.py
   ```
   La nueva revisión esperada es `20261218_accounting_role`. Si ya se instaló V2, la migración únicamente agrega el rol Contador, sin modificar cobros o cierres existentes. No ejecutar `alembic stamp`. No se necesitan nuevas librerías para exportar: se utiliza openpyxl, que ya usa Inventario.
4. Recargar las páginas con Ctrl+F5.

## Crear acceso
- Iniciar sesión como Administrador, abrir **Usuarios** y crear una cuenta con rol **Contador**, correo propio y contraseña segura (no se crea una cuenta ni contraseña automáticamente). Si no requiere control de asistencia, desmarcar esa opción.
- El contador inicia sesión desde `/admin/login` y es dirigido a `/contador`. También puede utilizar el acceso directo a esa pantalla una vez autenticado.
- Administración tiene acceso desde **Contabilidad** en el menú lateral.
- Los tres endpoints del módulo requieren sesión activa de Administrador o Contador. El módulo no tiene operaciones de escritura. El token de Contador está restringido por la dependencia de autenticación a estas consultas y a `/auth/me`. No se realizó una auditoría integral de seguridad de las rutas preexistentes: verificar sus permisos antes de exponer el sistema en producción.

## Consultar y exportar
- La semana se calcula de lunes a domingo en hora de Bogotá. Se pueden elegir semanas anteriores o posteriores mediante fecha o flechas y volver a la actual.
- La fuente de verdad es `cash_payments`: los pagos registrados en Caja, tanto de mesas como online/domicilios. Se incluye el importe cobrado, no los pedidos pendientes. Los totales de ingresos no incluyen base de caja ni retiros y no son beneficios netos.
- Las ventas se desglosan por día y por método; Nequi, Bancolombia y Llaves están incluidos en transferencias, conservando su detalle individual.
- Se listan los cierres cuya fecha de cierre pertenece a la semana. Cada cierre muestra el turno completo, la venta perteneciente a la semana, base, retiros, efectivo registrado esperado, contado, diferencia y correcciones administrativas si existen. El detalle incluye cobros y retiros del turno.
- Un turno que abre el domingo y cierra el lunes puede contener pagos de dos semanas. No sumar los cierres al total semanal: las ventas se cuentan una vez conforme a la fecha de pago, independientemente de que la caja esté todavía abierta.
- El archivo XLSX tiene seis hojas: Resumen (incluye totales diarios y medios), Ventas semana, Cierres, Retiros semana, Cobros de cierres y Retiros de cierres. Los importes son valores numéricos en COP; fechas y horas son de Bogotá. Las dos últimas hojas son detalle del turno completo e indican si cada registro pertenece a la semana.
- Es un reporte operativo para facilitar contabilidad, conciliación y archivo. No genera facturas fiscales, declaraciones tributarias ni estados contables ni calcula utilidad.

## Pruebas de aceptación (en copia de la base)
1. Ejecutar migración, iniciar servicio y entrar como Administrador. Confirmar que Contabilidad aparezca y que el rol se pueda seleccionar en Usuarios.
2. Crear un Contador de prueba. Confirmar acceso directo al módulo al entrar; abrir el reporte de esta semana y de una anterior.
3. Confirmar que Mesero, Caja y Cocina no pueden recibir datos desde `/api/accounting/weekly`, `/api/accounting/weekly/excel` y `/api/accounting/closures/{id}` (HTTP 403); sin sesión no hay datos.
4. Confirmar un cobro en efectivo, uno en tarjeta y uno en Nequi. Crear un retiro y cerrar el turno. Verificar los valores contra los registros del panel de Caja. Verificar el detalle de un cierre, incluso si su apertura es anterior al inicio de semana.
5. Descargar el XLSX, abrir en Excel, validar filtros, fechas, totales, referencias y las seis hojas. Comprobar semana sin cobros y caja abierta con cobros.
6. Comprobar que los perfiles de Mesero, Cocina, Caja, Administrador y Cliente mantienen su flujo.

## Validación realizada
- 5 pruebas unitarias de contabilidad: límites de semana, cálculo Decimal, diferencias en turnos, exportación XLSX con fechas/números y referencias literales, y semana vacía.
- Prueba de JavaScript con datos simulados: encabezado de autorización, semana anterior, tabla/paginación, búsqueda y detalle; no se probó visualmente en navegador ni con un servidor real.
- 12 pruebas anteriores del flujo del restaurante y 2 pruebas Node de sopa/bebidas.
- Compilación de Python, sintaxis de JS y grafo Alembic con un único head.
- No se pudo levantar PostgreSQL ni ejecutar una integración real del ERP en este entorno; validar sobre la copia de la base antes de reemplazar producción.
