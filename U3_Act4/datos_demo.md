# Datos de Demostración y Control — Actividad 4 (Visualización Financiera)

Este documento describe los conjuntos de datos reproducibles generados por `preparar_actividad4.py` (semilla fija `random.seed(42)`) para validar y visualizar el módulo de **Gráficas** en `dashboard.html`.

## Comandos de carga

Ejecutar desde la carpeta `U3_Act4/`:

```powershell
..\U3_Act3\venv\Scripts\python.exe preparar_actividad4.py
```

El script es idempotente y re-ejecutable: limpia y recrea exclusivamente las empresas `Empresa Control Act4` y `Empresa Demo Visualizacion` sin alterar roles, permisos ni otras empresas existentes.

---

## 1. Empresa Control Act4 (Dataset de Verificación Exacta)

- **Empresa:** `Empresa Control Act4`
- **Período de control:** `2026-10-26` al `2026-10-30` (5 días)
- **Moneda:** `MXN`
- **Credenciales:**
  - Administrador (`ADMINISTRADOR`): `control.act4@example.com` / `Admin123!`
  - Solo lectura (`CONSULTA`): `consulta.act4@example.com` / `Consulta123!`

### Cuentas y Conceptos
- **Cuentas (3):** `Banco` (`DEBIT`), `Caja` (`CASH`), `Ahorro` (`SAVINGS`)
- **Conceptos (2):** `Ingreso operativo` (`INCOME`), `Egreso operativo` (`EXPENSE`), vinculados a las 3 cuentas en `account_concepts`.

### Movimientos cargados (6 activos)
- `Banco`: 25 oct Ingreso `1000.00` (apertura) | 26 oct Ingreso `3000.00` | 27 oct Egreso `1200.00` | 28 oct Egreso `1000.00`
- `Caja`: 26 oct Ingreso `500.00` | 29 oct Egreso `700.00`
- `Ahorro`: sin movimientos

### Resultados esperados (`2026-10-26` al `2026-10-30`)

| Cuenta | Saldo inicial | Ingresos | Egresos | Profit / Neto | Saldo final | En rojo |
|---|---:|---:|---:|---:|---:|:---:|
| Banco | 1,000.00 | 3,000.00 | 2,200.00 | 800.00 | 1,800.00 | No |
| Caja | 0.00 | 500.00 | 700.00 | -200.00 | -200.00 | **Sí** |
| Ahorro | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | No |
| **GLOBAL EMPRESA** | **1,000.00** | **3,500.00** | **2,900.00** | **600.00** | **1,600.00** | **No** |

- **Cuenta en rojo:** `Caja` (`-200.00 MXN`), `accountsInRed = 1`, `isInRed = false`.

---

## 2. Empresa Demo Visualizacion (Dataset Realista de 30 días)

- **Empresa:** `Empresa Demo Visualizacion`
- **Período principal:** `2026-11-01` al `2026-11-30` (30 días consecutivos)
- **Moneda:** `MXN`
- **Credenciales:**
  - Administrador (`ADMINISTRADOR`): `demo.act4@example.com` / `Admin123!`
  - Solo lectura (`CONSULTA`): `consulta.demo4@example.com` / `Consulta123!`

### Cuentas (4 activas)
1. `Banco Principal` (`DEBIT`, BBVA)
2. `Caja Chica` (`CASH`)
3. `Fondo Ahorro` (`SAVINGS`, Banorte) — sin movimientos del 10 al 20 de noviembre (11 días consecutivos sin actividad)
4. `Tarjeta Corporativa` (`CREDIT`, Santander) — **cuenta que cierra en rojo**

### Conceptos (6 distintos vinculados en `account_concepts`)
- **Ingresos (`INCOME`):** `Ventas mostrador`, `Cobro de facturas`, `Rendimientos bancarios`
- **Egresos (`EXPENSE`):** `Pago a proveedores`, `Nómina y honorarios`, `Gastos operativos`

### Conteos de movimientos
- **Movimientos anteriores al período (25–30 oct 2026):** `6` activos (componen el `openingBalance` de `20,600.00 MXN`).
- **Movimientos activos dentro del período (1–30 nov 2026):** `64` movimientos distribuidos en `25` días distintos.
- **Días sin movimientos en el período:** `5` días (`2026-11-03`, `2026-11-09`, `2026-11-15`, `2026-11-21`, `2026-11-27`).
- **Días con ingresos y egresos simultáneos:** `14` días.
- **Movimientos inactivos (`is_active = False`) excluidos del cálculo:** `3` registros (`+50,000.00` en Banco Principal el 10 nov, `-25,000.00` en Caja Chica el 15 nov y `+30,000.00` en Tarjeta Corporativa el 20 nov).

### Tabla de resultados esperados (`2026-11-01` al `2026-11-30`)

| Cuenta | Saldo inicial | Ingresos | Egresos | Profit / Neto | Saldo final | En rojo |
|---|---:|---:|---:|---:|---:|:---:|
| Banco Principal | 10,000.00 | 37,405.00 | 19,779.75 | 17,625.25 | 27,625.25 | No |
| Caja Chica | 3,200.00 | 15,218.00 | 4,490.80 | 10,727.20 | 13,927.20 | No |
| Fondo Ahorro | 8,000.00 | 7,786.00 | 900.00 | 6,886.00 | 14,886.00 | No |
| Tarjeta Corporativa | -600.00 | 3,572.00 | 11,134.25 | -7,562.25 | -8,162.25 | **Sí** |
| **GLOBAL EMPRESA** | **20,600.00** | **63,981.00** | **36,304.80** | **27,676.20** | **48,276.20** | **No** |

- **Cuenta en rojo:** `Tarjeta Corporativa` (`-8,162.25 MXN`), `accountsInRed = 1`, `isInRed = false`.
- **Hitos diarios de la serie global:**
  - Mayor ingreso diario: `2026-11-29` (`5,561.50 MXN` ingreso, `774.40 MXN` egreso, saldo acumulado `48,769.20 MXN`).
  - Mayor egreso diario: `2026-11-30` (`3,015.00 MXN` ingreso, `3,508.00 MXN` egreso, saldo acumulado de cierre `48,276.20 MXN`).
  - Mínimo saldo acumulado en el período: `2026-11-04` (`22,138.10 MXN`).
  - Pico máximo de saldo en `Banco Principal`: `2026-11-29` (`30,012.50 MXN`), cerrando el `2026-11-30` en `27,625.25 MXN`.
