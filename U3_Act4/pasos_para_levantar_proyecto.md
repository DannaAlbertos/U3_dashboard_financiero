Hola equipo, ya dejé todo el código, pruebas, datos y plantilla del reporte de la Actividad 4 listos en el repo (carpeta U3_Act4/ y dashboard.html en la raíz). Solo falta que tomen las capturas, exporten el PDF y suban la entrega antes de las 11:55 p. m.

PASOS PARA LEVANTAR EL PROYECTO:
1. Hagan git pull.
2. En U3_Act4/ creen un archivo `.env` con:
   JWT_SECRET=clave_secreta_u3_act4_2026
3. Activen su venv (o creen uno en U3_Act4 con `python -m venv venv` y `pip install -r requirements.txt`).
4. Desde U3_Act4/, ejecuten para poblar la BD:
   python -c "import app.main"
   python preparar_actividad4.py
5. Corran las pruebas para la primera captura:
   python -m pytest tests/test_graficas_act4.py -v
   (Deben pasar 13/13)
6. Levanten el backend:
   uvicorn app.main:app --reload
7. Abran `dashboard.html` (en la raíz) con Live Server (puerto 5500, NO con doble clic).

USUARIOS DE PRUEBA YA CREADOS:
- Empresa Control (26-30 oct 2026):
  Admin: control.act4@example.com / Admin123!
  Consulta: consulta.act4@example.com / Consulta123!
- Empresa Demo 30 días (1-30 nov 2026):
  Admin: demo.act4@example.com / Admin123!
  Consulta: consulta.demo4@example.com / Consulta123!

CAPTURAS QUE DEBEN GUARDAR EN `U3_Act4/evidencias/` (CON ESTOS NOMBRES EXACTOS):
1. g00_pytest_passed.png -> Terminal con `13 passed` de test_graficas_act4.py
2. g01_banco_control.png -> Control Act4, Gráficas > Por cuenta > Banco (26-30 oct, cierre 1,800.00 MXN)
3. g02_caja_en_rojo.png -> Control Act4, Por cuenta > Caja (cierre -200.00 MXN en rojo)
4. g03_ahorro_sin_movimientos.png -> Control Act4, Por cuenta > Ahorro (5 días en 0.00 MXN)
5. g04_empresa_control.png -> Control Act4, pestaña Empresa (26-30 oct, KPIs + gráfica global cerrando en 1,600.00 MXN)
6. g05_cambio_periodo_noviembre.png -> Demo Visualizacion, Por cuenta > Banco Principal (1-30 nov, cierre 27,625.25 MXN)
7. g06_comparacion_cuentas_vs_general.png -> Demo Visualizacion, Gráfica 2 de comparación de cuentas (Tarjeta Corporativa en rojo -8,162.25 y cierre general 48,276.20 MXN)
8. g07_rol_consulta_graficas.png -> Sesión con consulta.demo4@example.com viendo Gráficas en solo lectura
9. g08_sin_token_rechazado.png -> GraphiQL (http://127.0.0.1:8000/graphql) ejecutando accountFinancialSeries o companyFinancialSeries SIN token
10. g09_aislamiento_otra_empresa.png -> GraphiQL con token de Control Act4 pidiendo un accountId de Demo Visualizacion (debe decir "Cuenta no disponible")
11. g10_nuevo_movimiento_actualiza_grafica.png -> En GraphiQL con token de control.act4@example.com, ejecuten la mutación `G10NuevoMovimiento` (está en U3_Act4/operaciones.graphql y sus variables en U3_Act4/variables/g10_nuevo_movimiento.json). Luego en el dashboard pulsen Actualizar en Banco (26-30 oct) y capturen cómo el 30 oct sube a 200.00 y el cierre sube a 2,000.00 MXN. (Al terminar pueden volver a correr `python preparar_actividad4.py` para dejar la BD limpia).

PARA GENERAR EL REPORTE PDF:
1. Abran `U3_Act4/reporte_actividad_15_equipo.html` en VS Code y rellenen lo que está entre corchetes `[...]` (nombres del equipo, grupo, enlace al repo y aportaciones).
2. Abran ese HTML en el navegador (las 3 gráficas del reporte cargarán solas si respetaron los nombres `g04`, `g05` y `g06` en `U3_Act4/evidencias/`).
3. Presionen Ctrl + P -> Guardar como PDF -> nómbralo `reporte_actividad_15_equipo.pdf` (debe quedar de 4 a 6 páginas).

PARA ENTREGAR EN TEAMS (antes de las 11:55 p. m.):
1. Hagan git push con las capturas y el reporte final.
2. Armen `unidad3_actividad4_equipo.zip` con `U3_Act4/`, `dashboard.html`, `reporte_actividad_15_equipo.pdf` y `README.md`. MUY IMPORTANTE: borren o excluyan `venv/`, `__pycache__/`, `.pytest_cache/` y `.env` del ZIP.
3. Suban a Teams: enlace al repo + `unidad3_actividad4_equipo.zip` + `reporte_actividad_15_equipo.pdf`.