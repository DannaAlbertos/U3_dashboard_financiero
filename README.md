# Dashboard Financiero y Visualización Gráfica (Unidad 3 — Actividad 4 / #15)

Sistema financiero multiempresa con control de acceso basado en roles (RBAC), precisión monetaria con `Decimal` y visualización gráfica diaria con **Chart.js**.

- **Backend activo (Actividad 4):** FastAPI + Strawberry GraphQL + SQLAlchemy (carpeta `U3_Act4/`)
- **Base de datos:** SQLite (`U3_Act4/sistema.db`)
- **Dashboard:** `dashboard.html` en la raíz del repositorio (`http://127.0.0.1:8000/graphql`)

**Integrantes:**
- Albertos Sosa Danna Pamela
- Cetzal Cetzal Astrit Airan
- Díaz Anduze Giovana Ruby
- Semino Alemán Venus Getsemani

## Puertos

| Qué | Dirección |
|---|---|
| Backend | `http://127.0.0.1:8000` (GraphQL en `/graphql`) |
| Dashboard | `http://127.0.0.1:5500/dashboard.html` |

## Cómo ponerlo a funcionar (Actividad 4)

> **Importante:** ejecuta los comandos del backend dentro de `U3_Act4/` usando `..\U3_Act3\venv\Scripts\python.exe`.

### Paso 1. Cargar los datos de prueba reproducibles

```powershell
cd U3_Act4
..\U3_Act3\venv\Scripts\python.exe preparar_actividad4.py
```

### Paso 2. Encender el backend

```powershell
cd U3_Act4
..\U3_Act3\venv\Scripts\python.exe -m uvicorn app.main:app --reload
```

### Paso 3. Abrir el dashboard

1. Abre `dashboard.html` en VS Code con **Open with Live Server**.
2. Inicia sesión con cualquiera de estos usuarios:

| Empresa | Rol | Correo | Contraseña |
|---|---|---|---|
| `Empresa Control Act4` | `ADMINISTRADOR` | `control.act4@example.com` | `Admin123!` |
| `Empresa Control Act4` | `CONSULTA` | `consulta.act4@example.com` | `Consulta123!` |
| `Empresa Demo Visualizacion` | `ADMINISTRADOR` | `demo.act4@example.com` | `Admin123!` |
| `Empresa Demo Visualizacion` | `CONSULTA` | `consulta.demo4@example.com` | `Consulta123!` |

3. En el menú lateral bajo **Financiero**, haz clic en **Gráficas** y prueba los accesos rápidos (`Control: 26-30 oct` y `Demo: 1-30 nov`) y las pestañas **Por cuenta** y **Empresa**.

### Paso 4. Ejecutar pruebas automatizadas

```powershell
cd U3_Act4
..\U3_Act3\venv\Scripts\python.exe -m pytest tests/test_graficas_act4.py -v
```

## Totales esperados

- **Empresa Control Act4 (`2026-10-26` al `2026-10-30`):** Inicial `1,000.00`, Ingresos `3,500.00`, Egresos `2,900.00`, Profit `600.00`, Final `1,600.00 MXN` (`Caja` en rojo con `-200.00 MXN`).
- **Empresa Demo Visualizacion (`2026-11-01` al `2026-11-30`):** Inicial `20,600.00`, Ingresos `63,981.00`, Egresos `36,304.80`, Profit `27,676.20`, Final `48,276.20 MXN` (`Tarjeta Corporativa` en rojo con `-8,162.25 MXN`).

Consulta `U3_Act4/datos_demo.md`, `U3_Act4/evidencias.md` y `U3_Act4/reporte_actividad_15_equipo.html`.
