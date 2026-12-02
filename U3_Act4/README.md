# Dashboard Financiero y Visualización Gráfica (Unidad 3 — Actividad 4 / #15)

Sistema financiero multiempresa con control de acceso basado en roles (RBAC), cálculo monetario exacto con `Decimal` y visualización interactiva de series diarias mediante **Chart.js**.

- **Backend:** FastAPI + Strawberry GraphQL + SQLAlchemy (`U3_Act4/`)
- **Base de datos:** SQLite (`U3_Act4/sistema.db`)
- **Frontend:** `dashboard.html` (en la raíz del repositorio, consume `http://127.0.0.1:8000/graphql` y Chart.js por CDN)

**Integrantes:**
- Albertos Sosa Danna Pamela
- Cetzal Cetzal Astrit Airan
- Díaz Anduze Giovana Ruby
- Semino Alemán Venus Getsemani

---

## Puertos y rutas

| Componente | Ubicación / Dirección |
|---|---|
| Backend GraphQL | `http://127.0.0.1:8000/graphql` (carpeta `U3_Act4/`) |
| Dashboard web | `http://127.0.0.1:5500/dashboard.html` (Live Server desde la raíz) |
| Reporte imprimible | `U3_Act4/reporte_actividad_15_equipo.html` |

---

## Cómo ponerlo a funcionar (desde `U3_Act4/`)

> **Importante:** Todos los comandos del backend se ejecutan dentro de `U3_Act4/` usando el entorno virtual `..\U3_Act3\venv\Scripts\python.exe`.

### 1. Cargar los datos reproducibles de Actividad 4

```powershell
cd U3_Act4
..\U3_Act3\venv\Scripts\python.exe preparar_actividad4.py
```

Este script (semilla `random.seed(42)`) es re-ejecutable: limpia y recrea únicamente `Empresa Control Act4` y `Empresa Demo Visualizacion` sin dañar roles ni permisos, e imprime las tablas exactas de totales.

### 2. Levantar el servidor backend

```powershell
cd U3_Act4
..\U3_Act3\venv\Scripts\python.exe -m uvicorn app.main:app --reload
```

Verifica que aparezca `Uvicorn running on http://127.0.0.1:8000`.

### 3. Abrir el dashboard en el navegador

1. Abre `dashboard.html` (en la raíz del repositorio) con **Live Server** (`http://127.0.0.1:5500/dashboard.html`).
2. Inicia sesión con cualquiera de los usuarios generados:

| Empresa | Rol | Correo | Contraseña | Período recomendado |
|---|---|---|---|---|
| `Empresa Control Act4` | `ADMINISTRADOR` | `control.act4@example.com` | `Admin123!` | `2026-10-26` al `2026-10-30` |
| `Empresa Control Act4` | `CONSULTA` | `consulta.act4@example.com` | `Consulta123!` | `2026-10-26` al `2026-10-30` |
| `Empresa Demo Visualizacion` | `ADMINISTRADOR` | `demo.act4@example.com` | `Admin123!` | `2026-11-01` al `2026-11-30` |
| `Empresa Demo Visualizacion` | `CONSULTA` | `consulta.demo4@example.com` | `Consulta123!` | `2026-11-01` al `2026-11-30` |

3. En el menú lateral bajo **Financiero**, entra a **Gráficas** y utiliza los accesos rápidos **Control: 26-30 oct** o **Demo: 1-30 nov**, además de las sub-pestañas **Por cuenta** y **Empresa**.

### 4. Ejecutar las pruebas automatizadas

```powershell
cd U3_Act4
..\U3_Act3\venv\Scripts\python.exe -m pytest tests/test_graficas_act4.py -v
```

Para correr el resto de las pruebas de integración (sin pruebas que dependen de `TestClient` en entornos restringidos):

```powershell
..\U3_Act3\venv\Scripts\python.exe -m pytest -v
```

---

## Totales de referencia esperados

- **Empresa Control Act4 (`2026-10-26` al `2026-10-30`):** Inicial `1,000.00`, Ingresos `3,500.00`, Egresos `2,900.00`, Profit `600.00`, Final `1,600.00 MXN` (`Caja` en rojo con `-200.00 MXN`).
- **Empresa Demo Visualizacion (`2026-11-01` al `2026-11-30`):** Inicial `20,600.00`, Ingresos `63,981.00`, Egresos `36,304.80`, Profit `27,676.20`, Final `48,276.20 MXN` (`Tarjeta Corporativa` en rojo con `-8,162.25 MXN`).

Consulta [datos_demo.md](datos_demo.md) y [evidencias.md](evidencias.md) para el detalle completo.
