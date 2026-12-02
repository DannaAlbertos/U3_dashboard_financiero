# Evidencias — Actividad 4 : Visualización gráfica de información financiera

Carpeta de capturas: `U3_Act4/evidencias/`

## Tabla de casos de prueba y evidencias (G01 – G10)

| ID | Caso / Escenario | Resultado esperado | Archivo de evidencia | Tipo |
|---|---|---|---|---|
| **G01** | Serie diaria de cuenta `Banco` (`Empresa Control Act4`, `2026-10-26` a `2026-10-30`) | `openingBalance = 1000.00`, 5 puntos diarios ascendentes, `closingBalance = 1800.00` coincidente con `accountBalance` | `evidencias/g01_banco_control.png` | Pytest + Gráfica 1 |
| **G02** | Serie diaria de cuenta `Caja` en rojo (`Empresa Control Act4`, `2026-10-26` a `2026-10-30`) | `openingBalance = 0.00`, día 26 `+500.00`, día 29 `-700.00`, cierre `-200.00 MXN` resaltado en rojo | `evidencias/g02_caja_en_rojo.png` | Pytest + Gráfica 1 |
| **G03** | Cuenta sin movimientos `Ahorro` (`Empresa Control Act4`, `2026-10-26` a `2026-10-30`) | 5 puntos diarios consecutivos con `0.00` en ingresos, egresos, neto y saldo, más aviso informativo en UI | `evidencias/g03_ahorro_sin_movimientos.png` | Pytest + Gráfica 1 |
| **G04** | Serie global de `Empresa Control Act4` (`2026-10-26` a `2026-10-30`) | Coincide punto a punto (`4500.00`, `3300.00`, `2300.00`, `1600.00`, `1600.00`), 7 KPIs visibles y `closingBalance = 1600.00 MXN` | `evidencias/g04_empresa_control.png` | Pytest + Gráfica 3 |
| **G05** | Cambio de período (de `26-30 oct` a `1-30 nov` en `Empresa Demo Visualizacion`) | Al cambiar al período `Demo: 1-30 nov` y actualizar, se destruyen instancias previas sin encimar gráficas y se dibuja la serie de 30 días (`Banco Principal`: cierre `27,625.25 MXN`) | `evidencias/g05_cambio_periodo_noviembre.png` | Pytest + Gráfica 1 |
| **G06** | Comparación de cuentas en Gráfica 2 vs. cierre general (`Empresa Demo Visualizacion`, `1-30 nov`) | Barras agrupadas de saldo inicial vs. final con `Tarjeta Corporativa` en rojo (`-8,162.25 MXN`); la suma de cierres por cuenta (`27,625.25 + 13,927.20 + 14,886.00 - 8,162.25`) coincide con el cierre general (`48,276.20 MXN`) | `evidencias/g06_comparacion_cuentas_vs_general.png` | Pytest + Gráfica 2 |
| **G07** | Control de acceso RBAC con rol `CONSULTA` (`consulta.demo4@example.com`) | Lee las gráficas (`accounts.read` + `transactions.read`), pero no puede ejecutar `createTransaction`; retirar un permiso bloquea las series | `evidencias/g07_rol_consulta_graficas.png` | Pytest + UI |
| **G08** | Rechazo sin token JWT o con token inválido/expirado | `accountFinancialSeries` y `companyFinancialSeries` devuelven error de autenticación sin exponer datos | `evidencias/g08_sin_token_rechazado.png` | Pytest + GraphiQL |
| **G09** | Aislamiento entre empresas (cuenta ajena o inexistente) | Respuesta genérica `"Cuenta no disponible"` idéntica para cuenta ajena e inexistente, sin filtrar nombre ni importes | `evidencias/g09_aislamiento_otra_empresa.png` | Pytest + GraphiQL |
| **G10** | Nuevo movimiento válido: al actualizar, la barra y el saldo cambian | Se registra un `INCOME` de `200.00 MXN` en `Banco` el `2026-10-30` con `createTransaction`; al pulsar **Actualizar** en el dashboard, aparece la barra de `200.00 MXN` el día 30 y el saldo acumulado sube de `1,800.00` a `2,000.00 MXN` | `evidencias/g10_nuevo_movimiento_actualiza_grafica.png` | Pytest + GraphiQL + UI |

---

## Apartado adicional — Ejecución de pruebas automatizadas (`pytest`)

| ID | Descripción | Comando / Resultado | Archivo de evidencia |
|---|---|---|---|
| **G00** | Suite automatizada de Actividad 4 (`tests/test_graficas_act4.py`) | `..\U3_Act3\venv\Scripts\python.exe -m pytest tests/test_graficas_act4.py -v` → **13 passed (100%)** | `evidencias/g00_pytest_passed.png` |
