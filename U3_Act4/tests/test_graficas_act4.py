"""Pruebas automatizadas de Actividad 4: Series financieras y seguridad (G01-G09).

Cubre G01, G02, G03, G04, G06, G07, G08, G09, consistencia del dataset de 30 días,
exclusión de movimientos inactivos y validación de rangos de fechas.
"""
import os
import uuid
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

import jwt
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

os.environ.setdefault("JWT_SECRET", "secreto-solo-para-pruebas")

from app import models
from app.database import Base
from app.main import MATRIZ_PERMISOS, PERMISOS_INICIALES, ROLES_INICIALES, schema
from app.seguridad import ALGORITMO, SECRETO, crear_token
from preparar_actividad4 import poblar_control, poblar_demo

RANGO_CONTROL = {"fromDate": "2026-10-26", "toDate": "2026-10-30"}
RANGO_DEMO = {"fromDate": "2026-11-01", "toDate": "2026-11-30"}

Q_SERIE_CUENTA = """
query($accountId: ID!, $fromDate: Date!, $toDate: Date!) {
  accountFinancialSeries(accountId: $accountId, fromDate: $fromDate, toDate: $toDate) {
    accountId
    accountName
    currency
    fromDate
    toDate
    openingBalance
    closingBalance
    points {
      date
      totalIncome
      totalExpense
      net
      balance
    }
  }
}"""

Q_SERIE_EMPRESA = """
query($fromDate: Date!, $toDate: Date!) {
  companyFinancialSeries(fromDate: $fromDate, toDate: $toDate) {
    companyId
    currency
    fromDate
    toDate
    openingBalance
    closingBalance
    points {
      date
      totalIncome
      totalExpense
      net
      balance
    }
  }
}"""

Q_BALANCE_CUENTA = """
query($accountId: ID!, $fromDate: Date!, $toDate: Date!) {
  accountBalance(accountId: $accountId, fromDate: $fromDate, toDate: $toDate) {
    accountId
    openingBalance
    totalIncome
    totalExpense
    profit
    closingBalance
    isInRed
  }
}"""

Q_BALANCE_GENERAL = """
query($fromDate: Date!, $toDate: Date!) {
  generalBalance(fromDate: $fromDate, toDate: $toDate) {
    companyId
    currency
    openingBalance
    totalIncome
    totalExpense
    profit
    closingBalance
    isInRed
    accountsInRed
    accounts {
      accountId
      accountName
      openingBalance
      totalIncome
      totalExpense
      profit
      closingBalance
      isInRed
    }
  }
}"""

M_CREAR_TX = """
mutation($input: CreateTransactionInput!) {
  createTransaction(input: $input) {
    id
    amount
  }
}"""

M_DESACTIVAR_CTA = "mutation($id: ID!) { deactivateAccount(id: $id) { id isActive } }"


class _Request:
    def __init__(self, token=None, header=None):
        if header is not None:
            self.headers = {"Authorization": header}
        elif token is not None:
            self.headers = {"Authorization": f"Bearer {token}"}
        else:
            self.headers = {}


def _gql(db, query, variables=None, token=None, header=None):
    if variables and "idempotencyKey" not in variables.get("input", {"idempotencyKey": 1}):
        variables = {
            **variables,
            "input": {**variables["input"], "idempotencyKey": uuid.uuid4().hex},
        }
    ctx = {"db": db, "request": _Request(token=token, header=header)}
    return schema.execute_sync(query, variable_values=variables, context_value=ctx)


def _ok(db, query, variables=None, token=None):
    r = _gql(db, query, variables, token=token)
    assert r.errors is None, r.errors
    return r.data


def _token_de(db, email: str) -> str:
    user = db.query(models.User).filter_by(email=email).one()
    cu = db.query(models.CompanyUser).filter_by(user_id=user.id, is_active=True).one()
    return crear_token(cu.id, cu.company_id)


@pytest.fixture()
def db():
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    sesion = sessionmaker(bind=engine, autoflush=False)()

    permisos = {}
    for code, name, desc in PERMISOS_INICIALES:
        p = models.Permission(code=code, name=name, description=desc, is_active=True)
        sesion.add(p)
        permisos[code] = p
    roles = {}
    for code, name, desc in ROLES_INICIALES:
        r = models.Role(code=code, name=name, description=desc, is_active=True)
        sesion.add(r)
        roles[code] = r
    sesion.flush()

    for rcode, pcodes in MATRIZ_PERMISOS.items():
        for pcode in pcodes:
            sesion.add(
                models.RolePermission(
                    role_id=roles[rcode].id,
                    permission_id=permisos[pcode].id,
                    is_active=True,
                )
            )
    sesion.commit()
    sesion.roles = roles
    sesion.permisos = permisos
    yield sesion
    sesion.close()


@pytest.fixture()
def entorno_act4(db):
    emp_ctrl, ctas_ctrl, conc_ctrl = poblar_control(db, db.roles)
    emp_demo, ctas_demo, conc_demo, stats_demo = poblar_demo(db, db.roles)

    # Empresa ajena para pruebas de aislamiento (G09)
    emp_ajena = models.Company(name="Empresa Secreta Ajena", is_active=True)
    usr_ajeno = models.User(
        name="Admin Ajeno", email="ajeno@test.com", hashed_password="x", is_active=True
    )
    db.add_all([emp_ajena, usr_ajeno])
    db.flush()
    cu_ajeno = models.CompanyUser(
        company_id=emp_ajena.id, user_id=usr_ajeno.id, is_admin=True, is_active=True
    )
    db.add(cu_ajeno)
    db.flush()
    db.add(
        models.CompanyUserRole(
            company_user_id=cu_ajeno.id, role_id=db.roles["ADMINISTRADOR"].id, is_active=True
        )
    )
    cta_secreta = models.Account(
        company_id=emp_ajena.id,
        name="Cuenta Boveda Secreta",
        account_type=models.AccountTypeEnum.DEBIT,
        is_active=True,
    )
    conc_ajeno = models.Concept(
        company_id=emp_ajena.id,
        name="Ingreso Secreto",
        concept_type=models.ConceptTypeEnum.INCOME,
        is_active=True,
    )
    db.add_all([cta_secreta, conc_ajeno])
    db.flush()
    db.add(
        models.Transaction(
            account_id=cta_secreta.id,
            concept_id=conc_ajeno.id,
            transaction_type=models.TransactionTypeEnum.INCOME,
            amount=Decimal("88888.00"),
            transaction_date=datetime(2026, 10, 27, 12, 0, 0),
            captured_by=usr_ajeno.id,
            is_active=True,
        )
    )
    db.commit()

    return {
        "db": db,
        "ctrl": {
            "emp": emp_ctrl,
            "cuentas": ctas_ctrl,
            "conceptos": conc_ctrl,
            "admin_token": _token_de(db, "control.act4@example.com"),
            "consulta_token": _token_de(db, "consulta.act4@example.com"),
        },
        "demo": {
            "emp": emp_demo,
            "cuentas": ctas_demo,
            "conceptos": conc_demo,
            "stats": stats_demo,
            "admin_token": _token_de(db, "demo.act4@example.com"),
            "consulta_token": _token_de(db, "consulta.demo4@example.com"),
        },
        "ajena": {
            "emp": emp_ajena,
            "cuenta": cta_secreta,
            "token": crear_token(cu_ajeno.id, emp_ajena.id),
        },
    }


def test_g01_banco_26_30_oct_cierra_en_1800(entorno_act4):
    db = entorno_act4["db"]
    ctrl = entorno_act4["ctrl"]
    banco_id = str(ctrl["cuentas"]["Banco"].id)

    s = _ok(
        db,
        Q_SERIE_CUENTA,
        {"accountId": banco_id, **RANGO_CONTROL},
        token=ctrl["admin_token"],
    )["accountFinancialSeries"]
    bal = _ok(
        db,
        Q_BALANCE_CUENTA,
        {"accountId": banco_id, **RANGO_CONTROL},
        token=ctrl["admin_token"],
    )["accountBalance"]

    assert s["accountName"] == "Banco"
    assert s["currency"] == "MXN"
    assert (s["fromDate"], s["toDate"]) == ("2026-10-26", "2026-10-30")
    assert s["openingBalance"] == "1000.00"
    assert s["closingBalance"] == "1800.00"
    assert s["closingBalance"] == bal["closingBalance"]

    esperado = [
        ("2026-10-26", "3000.00", "0.00", "3000.00", "4000.00"),
        ("2026-10-27", "0.00", "1200.00", "-1200.00", "2800.00"),
        ("2026-10-28", "0.00", "1000.00", "-1000.00", "1800.00"),
        ("2026-10-29", "0.00", "0.00", "0.00", "1800.00"),
        ("2026-10-30", "0.00", "0.00", "0.00", "1800.00"),
    ]
    actual = [
        (p["date"], p["totalIncome"], p["totalExpense"], p["net"], p["balance"])
        for p in s["points"]
    ]
    assert actual == esperado


def test_g02_caja_26_30_oct_cierra_en_menos_200(entorno_act4):
    db = entorno_act4["db"]
    ctrl = entorno_act4["ctrl"]
    caja_id = str(ctrl["cuentas"]["Caja"].id)

    s = _ok(
        db,
        Q_SERIE_CUENTA,
        {"accountId": caja_id, **RANGO_CONTROL},
        token=ctrl["admin_token"],
    )["accountFinancialSeries"]
    bal = _ok(
        db,
        Q_BALANCE_CUENTA,
        {"accountId": caja_id, **RANGO_CONTROL},
        token=ctrl["admin_token"],
    )["accountBalance"]

    assert s["openingBalance"] == "0.00"
    assert s["closingBalance"] == "-200.00"
    assert s["closingBalance"] == bal["closingBalance"]
    assert bal["isInRed"] is True

    esperado = [
        ("2026-10-26", "500.00", "0.00", "500.00", "500.00"),
        ("2026-10-27", "0.00", "0.00", "0.00", "500.00"),
        ("2026-10-28", "0.00", "0.00", "0.00", "500.00"),
        ("2026-10-29", "0.00", "700.00", "-700.00", "-200.00"),
        ("2026-10-30", "0.00", "0.00", "0.00", "-200.00"),
    ]
    actual = [
        (p["date"], p["totalIncome"], p["totalExpense"], p["net"], p["balance"])
        for p in s["points"]
    ]
    assert actual == esperado


def test_g03_ahorro_sin_movimientos_cinco_puntos_en_cero(entorno_act4):
    db = entorno_act4["db"]
    ctrl = entorno_act4["ctrl"]
    ahorro_id = str(ctrl["cuentas"]["Ahorro"].id)

    s = _ok(
        db,
        Q_SERIE_CUENTA,
        {"accountId": ahorro_id, **RANGO_CONTROL},
        token=ctrl["admin_token"],
    )["accountFinancialSeries"]

    assert s["openingBalance"] == "0.00"
    assert s["closingBalance"] == "0.00"
    assert len(s["points"]) == 5
    for idx, p in enumerate(s["points"]):
        assert p["date"] == f"2026-10-{26 + idx}"
        assert (p["totalIncome"], p["totalExpense"], p["net"], p["balance"]) == (
            "0.00",
            "0.00",
            "0.00",
            "0.00",
        )


def test_g04_global_control_punto_a_punto_y_cierra_en_1600(entorno_act4):
    db = entorno_act4["db"]
    ctrl = entorno_act4["ctrl"]

    s = _ok(db, Q_SERIE_EMPRESA, RANGO_CONTROL, token=ctrl["admin_token"])[
        "companyFinancialSeries"
    ]
    g = _ok(db, Q_BALANCE_GENERAL, RANGO_CONTROL, token=ctrl["admin_token"])[
        "generalBalance"
    ]

    assert s["companyId"] == str(ctrl["emp"].id)
    assert s["currency"] == "MXN"
    assert s["openingBalance"] == "1000.00" == g["openingBalance"]
    assert s["closingBalance"] == "1600.00" == g["closingBalance"]

    esperado = [
        ("2026-10-26", "3500.00", "0.00", "3500.00", "4500.00"),
        ("2026-10-27", "0.00", "1200.00", "-1200.00", "3300.00"),
        ("2026-10-28", "0.00", "1000.00", "-1000.00", "2300.00"),
        ("2026-10-29", "0.00", "700.00", "-700.00", "1600.00"),
        ("2026-10-30", "0.00", "0.00", "0.00", "1600.00"),
    ]
    actual = [
        (p["date"], p["totalIncome"], p["totalExpense"], p["net"], p["balance"])
        for p in s["points"]
    ]
    assert actual == esperado


@pytest.mark.parametrize("entorno_key,rango", [("ctrl", RANGO_CONTROL), ("demo", RANGO_DEMO)])
def test_g06_suma_cierres_por_cuenta_igual_closing_general(entorno_act4, entorno_key, rango):
    db = entorno_act4["db"]
    grupo = entorno_act4[entorno_key]
    token = grupo["admin_token"]

    g_serie = _ok(db, Q_SERIE_EMPRESA, rango, token=token)["companyFinancialSeries"]
    g_bal = _ok(db, Q_BALANCE_GENERAL, rango, token=token)["generalBalance"]

    suma_cierres = Decimal("0.00")
    for cta in grupo["cuentas"].values():
        s_cta = _ok(
            db, Q_SERIE_CUENTA, {"accountId": str(cta.id), **rango}, token=token
        )["accountFinancialSeries"]
        suma_cierres += Decimal(s_cta["closingBalance"])
        assert s_cta["closingBalance"] == s_cta["points"][-1]["balance"]

    assert suma_cierres == Decimal(g_serie["closingBalance"])
    assert g_serie["closingBalance"] == g_bal["closingBalance"]
    assert g_serie["openingBalance"] == g_bal["openingBalance"]


def test_g07_consulta_lee_graficas_pero_no_crea_movimientos_y_respeta_permisos(entorno_act4):
    db = entorno_act4["db"]
    ctrl = entorno_act4["ctrl"]
    banco = ctrl["cuentas"]["Banco"]
    token_consulta = ctrl["consulta_token"]

    s_cta = _ok(
        db,
        Q_SERIE_CUENTA,
        {"accountId": str(banco.id), **RANGO_CONTROL},
        token=token_consulta,
    )["accountFinancialSeries"]
    s_emp = _ok(db, Q_SERIE_EMPRESA, RANGO_CONTROL, token=token_consulta)[
        "companyFinancialSeries"
    ]
    assert s_cta["closingBalance"] == "1800.00"
    assert s_emp["closingBalance"] == "1600.00"

    antes = db.query(models.Transaction).count()
    r_mut = _gql(
        db,
        M_CREAR_TX,
        {
            "input": {
                "accountId": str(banco.id),
                "conceptId": str(ctrl["conceptos"]["INCOME"][0].id),
                "transactionType": "INCOME",
                "amount": "50.00",
            }
        },
        token=token_consulta,
    )
    assert r_mut.errors and "transactions.write" in r_mut.errors[0].message
    assert db.query(models.Transaction).count() == antes

    # Retirar accounts.read o transactions.read bloquea las series inmediatamente
    for perm_code in ("accounts.read", "transactions.read"):
        rp = (
            db.query(models.RolePermission)
            .filter_by(
                role_id=db.roles["CONSULTA"].id,
                permission_id=db.permisos[perm_code].id,
            )
            .one()
        )
        rp.is_active = False
        db.commit()
        try:
            r1 = _gql(
                db,
                Q_SERIE_CUENTA,
                {"accountId": str(banco.id), **RANGO_CONTROL},
                token=token_consulta,
            )
            r2 = _gql(db, Q_SERIE_EMPRESA, RANGO_CONTROL, token=token_consulta)
            assert r1.errors and perm_code in r1.errors[0].message
            assert r2.errors and perm_code in r2.errors[0].message
        finally:
            rp.is_active = True
            db.commit()


def test_g08_sin_token_o_token_invalido_rechazado(entorno_act4):
    db = entorno_act4["db"]
    ctrl = entorno_act4["ctrl"]
    banco_id = str(ctrl["cuentas"]["Banco"].id)
    var_cta = {"accountId": banco_id, **RANGO_CONTROL}

    for q, v in ((Q_SERIE_CUENTA, var_cta), (Q_SERIE_EMPRESA, RANGO_CONTROL)):
        assert _gql(db, q, v, token=None).errors
        assert _gql(db, q, v, header=f"Token {ctrl['admin_token']}").errors
        assert _gql(db, q, v, token=ctrl["admin_token"][:-4] + "XXXX").errors

        vencido = jwt.encode(
            {
                "companyUserId": 1,
                "companyId": ctrl["emp"].id,
                "exp": datetime.now(timezone.utc) - timedelta(minutes=2),
            },
            SECRETO,
            algorithm=ALGORITMO,
        )
        r_exp = _gql(db, q, v, token=vencido)
        assert r_exp.errors and "expirado" in r_exp.errors[0].message


def test_g09_cuenta_ajena_o_inexistente_rechazada_sin_filtrar_datos(entorno_act4):
    db = entorno_act4["db"]
    ctrl = entorno_act4["ctrl"]
    ajena_id = str(entorno_act4["ajena"]["cuenta"].id)

    r_ajena = _gql(
        db,
        Q_SERIE_CUENTA,
        {"accountId": ajena_id, **RANGO_CONTROL},
        token=ctrl["admin_token"],
    )
    r_inexistente = _gql(
        db,
        Q_SERIE_CUENTA,
        {"accountId": "999999", **RANGO_CONTROL},
        token=ctrl["admin_token"],
    )

    assert r_ajena.errors and r_ajena.data is None
    assert r_inexistente.errors and r_inexistente.data is None
    msg = r_ajena.errors[0].message
    assert msg == "Cuenta no disponible"
    assert msg == r_inexistente.errors[0].message
    for fuga in ("Boveda", "Secreta", "88888", "Ajena"):
        assert fuga not in msg


def test_demo_30_dias_consistencia_e_inactivos_excluidos(entorno_act4):
    db = entorno_act4["db"]
    demo = entorno_act4["demo"]
    token = demo["admin_token"]

    s_emp = _ok(db, Q_SERIE_EMPRESA, RANGO_DEMO, token=token)["companyFinancialSeries"]
    g_bal = _ok(db, Q_BALANCE_GENERAL, RANGO_DEMO, token=token)["generalBalance"]

    assert len(s_emp["points"]) == 30
    fechas = [p["date"] for p in s_emp["points"]]
    assert fechas == [f"2026-11-{d:02d}" for d in range(1, 31)]
    assert s_emp["openingBalance"] == g_bal["openingBalance"] == "20600.00"
    assert s_emp["closingBalance"] == g_bal["closingBalance"] == "48276.20"
    assert g_bal["accountsInRed"] == 1
    assert g_bal["isInRed"] is False

    # Verificar continuidad diaria del saldo y días sin movimientos (3, 9, 15, 21, 27)
    saldo_corrido = Decimal(s_emp["openingBalance"])
    for p in s_emp["points"]:
        ing = Decimal(p["totalIncome"])
        egr = Decimal(p["totalExpense"])
        net = Decimal(p["net"])
        bal = Decimal(p["balance"])
        assert net == ing - egr
        saldo_corrido += net
        assert bal == saldo_corrido

    dias_cero = {p["date"] for p in s_emp["points"] if p["totalIncome"] == "0.00" and p["totalExpense"] == "0.00"}
    assert dias_cero == {"2026-11-03", "2026-11-09", "2026-11-15", "2026-11-21", "2026-11-27"}

    # Los movimientos inactivos (50000, 25000, 30000) NO deben alterar el 10, 15 ni 20 de nov
    punto_15 = next(p for p in s_emp["points"] if p["date"] == "2026-11-15")
    assert punto_15["totalIncome"] == "0.00" and punto_15["totalExpense"] == "0.00"

    # Consistencia cuenta por cuenta contra accountBalance
    for nombre, cta in demo["cuentas"].items():
        s_cta = _ok(
            db, Q_SERIE_CUENTA, {"accountId": str(cta.id), **RANGO_DEMO}, token=token
        )["accountFinancialSeries"]
        b_cta = _ok(
            db, Q_BALANCE_CUENTA, {"accountId": str(cta.id), **RANGO_DEMO}, token=token
        )["accountBalance"]
        assert len(s_cta["points"]) == 30
        assert s_cta["openingBalance"] == b_cta["openingBalance"]
        assert s_cta["closingBalance"] == b_cta["closingBalance"]
        if nombre == "Fondo Ahorro":
            tramo_inactivo = [
                p for p in s_cta["points"] if "2026-11-10" <= p["date"] <= "2026-11-20"
            ]
            assert len(tramo_inactivo) == 11
            assert all(p["totalIncome"] == "0.00" and p["totalExpense"] == "0.00" for p in tramo_inactivo)
        if nombre == "Tarjeta Corporativa":
            assert Decimal(s_cta["closingBalance"]) < Decimal("0.00")
            assert b_cta["isInRed"] is True


def test_rango_fechas_invertido_rechazado(entorno_act4):
    db = entorno_act4["db"]
    ctrl = entorno_act4["ctrl"]
    banco_id = str(ctrl["cuentas"]["Banco"].id)

    r1 = _gql(
        db,
        Q_SERIE_CUENTA,
        {"accountId": banco_id, "fromDate": "2026-10-30", "toDate": "2026-10-26"},
        token=ctrl["admin_token"],
    )
    r2 = _gql(
        db,
        Q_SERIE_EMPRESA,
        {"fromDate": "2026-10-30", "toDate": "2026-10-26"},
        token=ctrl["admin_token"],
    )
    assert r1.errors and "posterior" in r1.errors[0].message
    assert r2.errors and "posterior" in r2.errors[0].message


def test_cuenta_desactivada_excluida_de_serie_empresa(entorno_act4):
    db = entorno_act4["db"]
    ctrl = entorno_act4["ctrl"]
    caja_id = str(ctrl["cuentas"]["Caja"].id)

    _ok(db, M_DESACTIVAR_CTA, {"id": caja_id}, token=ctrl["admin_token"])
    s_emp = _ok(db, Q_SERIE_EMPRESA, RANGO_CONTROL, token=ctrl["admin_token"])[
        "companyFinancialSeries"
    ]
    g_bal = _ok(db, Q_BALANCE_GENERAL, RANGO_CONTROL, token=ctrl["admin_token"])[
        "generalBalance"
    ]
    assert s_emp["openingBalance"] == g_bal["openingBalance"] == "1000.00"
    assert s_emp["closingBalance"] == g_bal["closingBalance"] == "1800.00"


def test_g10_nuevo_movimiento_valido_actualiza_barra_y_saldo(entorno_act4):
    db = entorno_act4["db"]
    ctrl = entorno_act4["ctrl"]
    banco_id = str(ctrl["cuentas"]["Banco"].id)

    antes = _ok(
        db,
        Q_SERIE_CUENTA,
        {"accountId": banco_id, **RANGO_CONTROL},
        token=ctrl["admin_token"],
    )["accountFinancialSeries"]
    assert antes["closingBalance"] == "1800.00"
    assert antes["points"][-1]["totalIncome"] == "0.00"

    _ok(
        db,
        M_CREAR_TX,
        {
            "input": {
                "accountId": banco_id,
                "conceptId": str(ctrl["conceptos"]["INCOME"][0].id),
                "transactionType": "INCOME",
                "amount": "200.00",
                "transactionDate": "2026-10-30T12:00:00Z",
            }
        },
        token=ctrl["admin_token"],
    )

    despues = _ok(
        db,
        Q_SERIE_CUENTA,
        {"accountId": banco_id, **RANGO_CONTROL},
        token=ctrl["admin_token"],
    )["accountFinancialSeries"]
    assert despues["points"][-1]["date"] == "2026-10-30"
    assert despues["points"][-1]["totalIncome"] == "200.00"
    assert despues["points"][-1]["balance"] == "2000.00"
    assert despues["closingBalance"] == "2000.00"
