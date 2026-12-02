"""Prepara datos reproducibles para Actividad 4 (Unidad III - Actividad #15).

Uso (desde U3_Act4/):
    ..\\U3_Act3\\venv\\Scripts\\python.exe preparar_actividad4.py

Es re-ejecutable (semilla fija random.seed(42)): limpia y recrea SOLO sus
dos empresas ('Empresa Control Act4' y 'Empresa Demo Visualizacion') sin
modificar roles, permisos ni otras empresas existentes.
"""
from datetime import date, datetime, timedelta
from decimal import Decimal
import random

import bcrypt
from dotenv import load_dotenv

load_dotenv()

from app.balances import calcular_balance_general
from app.database import Base, SessionLocal, engine
from app.main import seed_role_permissions, seed_roles_y_permisos
import app.models as models
from app.moneda import CERO, moneda

EMPRESA_CONTROL = "Empresa Control Act4"
EMPRESA_DEMO = "Empresa Demo Visualizacion"

PASS_ADMIN = "Admin123!"
PASS_CONSULTA = "Consulta123!"

USUARIOS_CONTROL = {
    "admin": ("Admin Control Act4", "control.act4@example.com", PASS_ADMIN, True, "ADMINISTRADOR"),
    "consulta": ("Consulta Control Act4", "consulta.act4@example.com", PASS_CONSULTA, False, "CONSULTA"),
}
USUARIOS_DEMO = {
    "admin": ("Admin Demo Act4", "demo.act4@example.com", PASS_ADMIN, True, "ADMINISTRADOR"),
    "consulta": ("Consulta Demo Act4", "consulta.demo4@example.com", PASS_CONSULTA, False, "CONSULTA"),
}

# Datos exactos de control (octubre 2026, período 2026-10-26..2026-10-30)
CONTROL_MOVIMIENTOS = [
    ("Banco", "INCOME", "1000.00", 25, "Saldo inicial anterior al periodo"),
    ("Banco", "INCOME", "3000.00", 26, "Cobro de servicios"),
    ("Banco", "EXPENSE", "1200.00", 27, "Pago de renta"),
    ("Banco", "EXPENSE", "1000.00", 28, "Compra de materiales"),
    ("Caja", "INCOME", "500.00", 26, "Venta de contado"),
    ("Caja", "EXPENSE", "700.00", 29, "Pago de insumos"),
]


def _hash(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def _todos_correos() -> list[str]:
    return [u[1] for u in (*USUARIOS_CONTROL.values(), *USUARIOS_DEMO.values())]


def limpiar(db) -> None:
    """Elimina únicamente las dos empresas de Actividad 4 y sus usuarios."""
    empresas = (
        db.query(models.Company)
        .filter(models.Company.name.in_([EMPRESA_CONTROL, EMPRESA_DEMO]))
        .all()
    )
    for emp in empresas:
        account_ids = [a.id for a in db.query(models.Account).filter_by(company_id=emp.id)]
        concept_ids = [c.id for c in db.query(models.Concept).filter_by(company_id=emp.id)]
        db.query(models.IdempotencyKey).filter_by(company_id=emp.id).delete(synchronize_session=False)
        if account_ids:
            db.query(models.Transaction).filter(
                models.Transaction.account_id.in_(account_ids)
            ).delete(synchronize_session=False)
            db.query(models.AccountConcept).filter(
                models.AccountConcept.account_id.in_(account_ids)
            ).delete(synchronize_session=False)
            db.query(models.Account).filter(
                models.Account.id.in_(account_ids)
            ).delete(synchronize_session=False)
        if concept_ids:
            db.query(models.Concept).filter(
                models.Concept.id.in_(concept_ids)
            ).delete(synchronize_session=False)
        for cu in db.query(models.CompanyUser).filter_by(company_id=emp.id).all():
            db.query(models.CompanyUserRole).filter_by(company_user_id=cu.id).delete(
                synchronize_session=False
            )
            db.delete(cu)
        db.flush()
        db.delete(emp)

    db.query(models.User).filter(models.User.email.in_(_todos_correos())).delete(
        synchronize_session=False
    )
    db.commit()


def _crear_empresa_y_usuarios(db, nombre_empresa: str, usuarios_cfg: dict, roles: dict):
    emp = models.Company(name=nombre_empresa, is_active=True)
    db.add(emp)
    db.flush()

    creados = {}
    for clave, (nombre, email, password, es_admin, rol_code) in usuarios_cfg.items():
        user = models.User(
            name=nombre,
            email=email,
            hashed_password=_hash(password),
            is_active=True,
        )
        db.add(user)
        db.flush()
        cu = models.CompanyUser(
            company_id=emp.id,
            user_id=user.id,
            is_admin=es_admin,
            is_active=True,
        )
        db.add(cu)
        db.flush()
        db.add(
            models.CompanyUserRole(
                company_user_id=cu.id,
                role_id=roles[rol_code].id,
                is_active=True,
            )
        )
        creados[clave] = user
    return emp, creados


def _crear_conceptos_y_vincular(db, emp_id: int, especificaciones: list[tuple[str, str]], cuentas: dict):
    conceptos_por_tipo = {"INCOME": [], "EXPENSE": []}
    for nombre, tipo in especificaciones:
        c = models.Concept(
            company_id=emp_id,
            name=nombre,
            concept_type=models.ConceptTypeEnum[tipo],
            short_description=f"Concepto de {tipo.lower()}: {nombre}",
            is_active=True,
        )
        db.add(c)
        db.flush()
        conceptos_por_tipo[tipo].append(c)
        for acc in cuentas.values():
            db.add(models.AccountConcept(account_id=acc.id, concept_id=c.id, is_active=True))
    db.flush()
    return conceptos_por_tipo


def poblar_control(db, roles: dict):
    emp, users = _crear_empresa_y_usuarios(db, EMPRESA_CONTROL, USUARIOS_CONTROL, roles)
    cuentas = {}
    for nombre, tipo in (
        ("Banco", models.AccountTypeEnum.DEBIT),
        ("Caja", models.AccountTypeEnum.CASH),
        ("Ahorro", models.AccountTypeEnum.SAVINGS),
    ):
        acc = models.Account(
            company_id=emp.id,
            name=nombre,
            account_type=tipo,
            short_description=f"Cuenta {nombre} de control",
            is_active=True,
        )
        db.add(acc)
        db.flush()
        cuentas[nombre] = acc

    conceptos = _crear_conceptos_y_vincular(
        db,
        emp.id,
        [("Ingreso operativo", "INCOME"), ("Egreso operativo", "EXPENSE")],
        cuentas,
    )

    admin_id = users["admin"].id
    for cta_nombre, tipo, monto, dia, desc in CONTROL_MOVIMIENTOS:
        db.add(
            models.Transaction(
                account_id=cuentas[cta_nombre].id,
                concept_id=conceptos[tipo][0].id,
                transaction_type=models.TransactionTypeEnum[tipo],
                amount=Decimal(monto),
                transaction_date=datetime(2026, 10, dia, 12, 0, 0),
                captured_at=datetime(2026, 10, dia, 12, 5, 0),
                captured_by=admin_id,
                short_description=desc,
                is_active=True,
            )
        )
    db.flush()
    return emp, cuentas, conceptos


def poblar_demo(db, roles: dict):
    rng = random.Random(42)
    emp, users = _crear_empresa_y_usuarios(db, EMPRESA_DEMO, USUARIOS_DEMO, roles)

    specs_cuentas = [
        ("Banco Principal", models.AccountTypeEnum.DEBIT, "BBVA"),
        ("Caja Chica", models.AccountTypeEnum.CASH, None),
        ("Fondo Ahorro", models.AccountTypeEnum.SAVINGS, "Banorte"),
        ("Tarjeta Corporativa", models.AccountTypeEnum.CREDIT, "Santander"),
    ]
    cuentas = {}
    for nombre, tipo, banco in specs_cuentas:
        acc = models.Account(
            company_id=emp.id,
            name=nombre,
            account_type=tipo,
            bank_name=banco,
            short_description=f"Cuenta demo {nombre}",
            is_active=True,
        )
        db.add(acc)
        db.flush()
        cuentas[nombre] = acc

    specs_conceptos = [
        ("Ventas mostrador", "INCOME"),
        ("Cobro de facturas", "INCOME"),
        ("Rendimientos bancarios", "INCOME"),
        ("Pago a proveedores", "EXPENSE"),
        ("Nómina y honorarios", "EXPENSE"),
        ("Gastos operativos", "EXPENSE"),
    ]
    conceptos = _crear_conceptos_y_vincular(db, emp.id, specs_conceptos, cuentas)
    admin_id = users["admin"].id

    def agregar_mov(cta_nombre, tipo, monto_str, dt, desc, activo=True):
        concepto = rng.choice(conceptos[tipo])
        db.add(
            models.Transaction(
                account_id=cuentas[cta_nombre].id,
                concept_id=concepto.id,
                transaction_type=models.TransactionTypeEnum[tipo],
                amount=moneda(monto_str),
                transaction_date=dt,
                captured_at=dt + timedelta(minutes=5),
                captured_by=admin_id,
                short_description=desc,
                is_active=activo,
            )
        )

    # 1) 6 movimientos anteriores al período (última semana de octubre 2026)
    previos = [
        ("Banco Principal", "INCOME", "12500.00", datetime(2026, 10, 25, 10, 0, 0), "Saldo inicial Banco"),
        ("Banco Principal", "EXPENSE", "2500.00", datetime(2026, 10, 28, 16, 0, 0), "Pago renta octubre"),
        ("Caja Chica", "INCOME", "3200.00", datetime(2026, 10, 26, 11, 30, 0), "Fondo inicial Caja"),
        ("Fondo Ahorro", "INCOME", "8000.00", datetime(2026, 10, 27, 9, 15, 0), "Reserva inicial"),
        ("Tarjeta Corporativa", "INCOME", "1500.00", datetime(2026, 10, 29, 14, 0, 0), "Abono previo tarjeta"),
        ("Tarjeta Corporativa", "EXPENSE", "2100.00", datetime(2026, 10, 30, 18, 0, 0), "Consumo previo tarjeta"),
    ]
    for cta, tipo, monto, dt, desc in previos:
        agregar_mov(cta, tipo, monto, dt, desc, activo=True)

    # 2) Movimientos del período 2026-11-01 al 2026-11-30
    # Reservamos 5 días sin movimientos activos: 3, 9, 15, 21, 27
    dias_sin_mov = {3, 9, 15, 21, 27}
    dias_activos = [d for d in range(1, 31) if d not in dias_sin_mov]  # 25 días distintos

    movimientos_nov = []

    # Garantizamos días con ingreso y egreso, y respetamos que Fondo Ahorro
    # no tenga movimientos entre el 10 y el 20 de noviembre (11 días seguidos).
    for dia in dias_activos:
        # Banco Principal: operación regular (ingresos y egresos) -> cierra positivo
        if dia % 2 == 1:
            monto_ing = Decimal(rng.randint(2400, 5200)) + Decimal("0.50")
            movimientos_nov.append(("Banco Principal", "INCOME", str(monto_ing), dia, 10, f"Cobro día {dia}"))
        if dia % 3 == 0 or dia in (1, 4, 10, 16, 22, 28):
            monto_egr = Decimal(rng.randint(1100, 2800)) + Decimal("0.25")
            movimientos_nov.append(("Banco Principal", "EXPENSE", str(monto_egr), dia, 15, f"Pago proveedor día {dia}"))

        # Caja Chica: ventas en efectivo y gastos menores -> cierra positivo
        if dia in (1, 2, 5, 7, 10, 12, 14, 17, 19, 22, 24, 26, 29, 30):
            monto_caja_i = Decimal(rng.randint(600, 1450)) + Decimal("0.00")
            movimientos_nov.append(("Caja Chica", "INCOME", str(monto_caja_i), dia, 11, f"Venta mostrador día {dia}"))
        if dia in (2, 6, 11, 16, 20, 25, 29):
            monto_caja_e = Decimal(rng.randint(350, 820)) + Decimal("0.40")
            movimientos_nov.append(("Caja Chica", "EXPENSE", str(monto_caja_e), dia, 17, f"Gasto menor día {dia}"))

        # Fondo Ahorro: SIN movimientos del 10 al 20 de nov (11 días consecutivos) -> cierra positivo
        if dia <= 8 or dia >= 22:
            if dia in (2, 6, 8, 22, 26, 30):
                monto_ah = Decimal(rng.randint(900, 1800)) + Decimal("0.00")
                movimientos_nov.append(("Fondo Ahorro", "INCOME", str(monto_ah), dia, 9, f"Aporte ahorro día {dia}"))
            if dia in (4, 24):
                movimientos_nov.append(("Fondo Ahorro", "EXPENSE", "450.00", dia, 14, f"Retiro programado día {dia}"))

        # Tarjeta Corporativa: egresos frecuentes, algunos abonos, termina EN ROJO
        if dia in (1, 4, 7, 11, 13, 18, 20, 23, 25, 28, 30):
            monto_tc_e = Decimal(rng.randint(750, 1350)) + Decimal("0.75")
            movimientos_nov.append(("Tarjeta Corporativa", "EXPENSE", str(monto_tc_e), dia, 16, f"Cargo corporativo día {dia}"))
        if dia in (5, 14, 24):
            monto_tc_i = Decimal(rng.randint(900, 1400)) + Decimal("0.00")
            movimientos_nov.append(("Tarjeta Corporativa", "INCOME", str(monto_tc_i), dia, 13, f"Abono tarjeta día {dia}"))

    for cta, tipo, monto, dia, hora, desc in movimientos_nov:
        agregar_mov(cta, tipo, monto, datetime(2026, 11, dia, hora, 0, 0), desc, activo=True)

    # 3) 3 movimientos inactivos (is_active = False) para comprobar exclusión
    inactivos = [
        ("Banco Principal", "INCOME", "50000.00", datetime(2026, 11, 10, 12, 0, 0), "Movimiento anulado ingreso"),
        ("Caja Chica", "EXPENSE", "25000.00", datetime(2026, 11, 15, 12, 0, 0), "Movimiento anulado en día vacío"),
        ("Tarjeta Corporativa", "INCOME", "30000.00", datetime(2026, 11, 20, 12, 0, 0), "Abono anulado"),
    ]
    for cta, tipo, monto, dt, desc in inactivos:
        agregar_mov(cta, tipo, monto, dt, desc, activo=False)

    db.flush()
    return emp, cuentas, conceptos, {
        "previos": len(previos),
        "activos_periodo": len(movimientos_nov),
        "inactivos": len(inactivos),
        "dias_con_mov": len(dias_activos),
        "dias_sin_mov": sorted(dias_sin_mov),
    }


def _imprimir_tabla(titulo: str, balance: dict, extra: dict | None = None) -> None:
    print(f"\n{'=' * 78}")
    print(f" {titulo}")
    print(f"{'=' * 78}")
    print(
        f"{'Cuenta':<22} {'Inicial':>11} {'Ingresos':>11} {'Egresos':>11} "
        f"{'Neto/Profit':>12} {'Final':>11} {'Rojo':>5}"
    )
    print("-" * 78)
    for c in balance["accounts"]:
        print(
            f"{c['accountName']:<22} {c['openingBalance']:>11} {c['income']:>11} "
            f"{c['expense']:>11} {c['profit']:>12} {c['closingBalance']:>11} "
            f"{'SI' if c['isInRed'] else 'NO':>5}"
        )
    print("-" * 78)
    print(
        f"{'GLOBAL EMPRESA':<22} {balance['openingBalance']:>11} {balance['income']:>11} "
        f"{balance['expense']:>11} {balance['profit']:>12} {balance['closingBalance']:>11} "
        f"{'SI' if balance['isInRed'] else 'NO':>5}"
    )
    print(f"Cuentas en rojo: {balance['accountsInRed']}")
    if extra:
        print(
            f"Conteos: previos={extra['previos']}, activos_periodo={extra['activos_periodo']}, "
            f"inactivos={extra['inactivos']}, dias_con_mov={extra['dias_con_mov']}, "
            f"dias_sin_mov={extra['dias_sin_mov']}"
        )


def main() -> None:
    Base.metadata.create_all(bind=engine)
    seed_roles_y_permisos()
    seed_role_permissions()

    db = SessionLocal()
    try:
        roles = {r.code: r for r in db.query(models.Role).all()}
        if "ADMINISTRADOR" not in roles or "CONSULTA" not in roles:
            raise SystemExit("Faltan roles base ADMINISTRADOR o CONSULTA en la base de datos.")

        limpiar(db)
        emp_ctrl, ctas_ctrl, conc_ctrl = poblar_control(db, roles)
        emp_demo, ctas_demo, conc_demo, stats_demo = poblar_demo(db, roles)
        db.commit()

        bal_ctrl = calcular_balance_general(db, emp_ctrl.id, date(2026, 10, 26), date(2026, 10, 30))
        bal_demo = calcular_balance_general(db, emp_demo.id, date(2026, 11, 1), date(2026, 11, 30))

        # Validaciones estrictas de las reglas de negocio del dataset
        assert bal_ctrl["openingBalance"] == Decimal("1000.00")
        assert bal_ctrl["closingBalance"] == Decimal("1600.00")
        assert bal_ctrl["accountsInRed"] == 1
        assert stats_demo["activos_periodo"] >= 42
        assert stats_demo["dias_con_mov"] >= 22
        assert stats_demo["previos"] >= 5
        assert stats_demo["inactivos"] >= 2
        assert len(stats_demo["dias_sin_mov"]) >= 4
        assert bal_demo["accountsInRed"] == 1
        assert bal_demo["closingBalance"] > CERO

        _imprimir_tabla(
            f"{EMPRESA_CONTROL} (id={emp_ctrl.id}) | 2026-10-26 a 2026-10-30",
            bal_ctrl,
        )
        print(
            f"Login Admin: {USUARIOS_CONTROL['admin'][1]} / {PASS_ADMIN} | "
            f"Consulta: {USUARIOS_CONTROL['consulta'][1]} / {PASS_CONSULTA}"
        )
        print("IDs cuentas control:", {k: v.id for k, v in ctas_ctrl.items()})

        _imprimir_tabla(
            f"{EMPRESA_DEMO} (id={emp_demo.id}) | 2026-11-01 a 2026-11-30",
            bal_demo,
            extra=stats_demo,
        )
        print(
            f"Login Admin: {USUARIOS_DEMO['admin'][1]} / {PASS_ADMIN} | "
            f"Consulta: {USUARIOS_DEMO['consulta'][1]} / {PASS_CONSULTA}"
        )
        print("IDs cuentas demo:", {k: v.id for k, v in ctas_demo.items()})
    finally:
        db.close()


if __name__ == "__main__":
    main()
