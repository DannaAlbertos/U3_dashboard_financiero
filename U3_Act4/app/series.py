"""Cálculo de series temporales financieras diarias (Unidad III - Actividad 4).

Responsabilidad única: construir series diarias de ingresos, egresos, neto
y saldo acumulado por cuenta o consolidadas por empresa, manteniendo consistencia
estricta con las reglas de fechas UTC y precisión Decimal de balances.py.
"""
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

from graphql import GraphQLError
from sqlalchemy import select
from sqlalchemy.orm import Session

from . import models
from .fechas import limites_periodo_utc
from .moneda import CERO, moneda

INCOME = models.TransactionTypeEnum.INCOME
EXPENSE = models.TransactionTypeEnum.EXPENSE


def _normalizar_naive_utc(valor: datetime) -> datetime:
    if valor.tzinfo is None or valor.utcoffset() is None:
        return valor
    return valor.astimezone(timezone.utc).replace(tzinfo=None)


def _validar_periodo(from_date: date, to_date: date) -> tuple[datetime, datetime]:
    try:
        return limites_periodo_utc(from_date, to_date)
    except ValueError as exc:
        if from_date > to_date:
            raise GraphQLError(
                "El período es inválido: la fecha inicial (fromDate) no puede ser posterior a la fecha final (toDate)."
            ) from exc
        raise GraphQLError(str(exc)) from exc


def _construir_serie_diaria(
    filas: list[tuple[datetime, models.TransactionTypeEnum, Decimal]],
    from_date: date,
    to_date: date,
    inicio: datetime,
) -> tuple[Decimal, Decimal, list[dict]]:
    """Agrupa movimientos por día UTC y calcula el saldo acumulado diario."""
    opening = CERO
    ingresos_por_dia: dict[date, Decimal] = defaultdict(lambda: CERO)
    egresos_por_dia: dict[date, Decimal] = defaultdict(lambda: CERO)

    for tx_date, tx_type, amount in filas:
        dt = _normalizar_naive_utc(tx_date)
        monto = moneda(amount)
        if dt < inicio:
            if tx_type == INCOME:
                opening += monto
            elif tx_type == EXPENSE:
                opening -= monto
        else:
            dia = dt.date()
            if tx_type == INCOME:
                ingresos_por_dia[dia] += monto
            elif tx_type == EXPENSE:
                egresos_por_dia[dia] += monto

    opening_balance = moneda(opening)
    running_balance = opening_balance
    total_dias = (to_date - from_date).days
    puntos: list[dict] = []

    for offset in range(total_dias + 1):
        dia = from_date + timedelta(days=offset)
        total_income = moneda(ingresos_por_dia.get(dia, CERO))
        total_expense = moneda(egresos_por_dia.get(dia, CERO))
        net = moneda(total_income - total_expense)
        running_balance = moneda(running_balance + net)
        puntos.append(
            {
                "date": dia,
                "totalIncome": total_income,
                "totalExpense": total_expense,
                "net": net,
                "balance": running_balance,
            }
        )

    return opening_balance, running_balance, puntos


def calcular_serie_cuenta(
    db: Session,
    company_id: int,
    account_id: int | str,
    from_date: date,
    to_date: date,
) -> dict:
    """Construye la serie diaria de una cuenta perteneciente a la empresa."""
    inicio, fin = _validar_periodo(from_date, to_date)

    try:
        id_cuenta = int(account_id)
    except (TypeError, ValueError) as exc:
        raise GraphQLError("Cuenta no disponible") from exc

    cuenta = (
        db.query(models.Account)
        .filter(
            models.Account.id == id_cuenta,
            models.Account.company_id == int(company_id),
        )
        .first()
    )
    if cuenta is None:
        raise GraphQLError("Cuenta no disponible")

    T = models.Transaction
    stmt = (
        select(T.transaction_date, T.transaction_type, T.amount)
        .where(
            T.account_id == id_cuenta,
            T.is_active.is_(True),
            T.transaction_date < fin,
        )
        .order_by(T.transaction_date.asc(), T.id.asc())
    )
    filas = db.execute(stmt).all()
    opening_balance, closing_balance, points = _construir_serie_diaria(
        filas, from_date, to_date, inicio
    )

    return {
        "accountId": str(cuenta.id),
        "accountName": cuenta.name,
        "currency": "MXN",
        "fromDate": from_date,
        "toDate": to_date,
        "openingBalance": opening_balance,
        "closingBalance": closing_balance,
        "points": points,
    }


def calcular_serie_empresa(
    db: Session,
    company_id: int,
    from_date: date,
    to_date: date,
) -> dict:
    """Construye la serie diaria consolidada de las cuentas activas de la empresa."""
    inicio, fin = _validar_periodo(from_date, to_date)

    T, A = models.Transaction, models.Account
    stmt = (
        select(T.transaction_date, T.transaction_type, T.amount)
        .join(A, T.account_id == A.id)
        .where(
            A.company_id == int(company_id),
            A.is_active.is_(True),
            T.is_active.is_(True),
            T.transaction_date < fin,
        )
        .order_by(T.transaction_date.asc(), T.id.asc())
    )
    filas = db.execute(stmt).all()
    opening_balance, closing_balance, points = _construir_serie_diaria(
        filas, from_date, to_date, inicio
    )

    return {
        "companyId": str(company_id),
        "currency": "MXN",
        "fromDate": from_date,
        "toDate": to_date,
        "openingBalance": opening_balance,
        "closingBalance": closing_balance,
        "points": points,
    }
