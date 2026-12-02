import os
import hashlib
import json
import jwt
import bcrypt
from datetime import datetime, date
from decimal import Decimal
from typing import Optional, List, Any

from fastapi import FastAPI, Depends, Request
from fastapi.middleware.cors import CORSMiddleware
import strawberry
from strawberry.fastapi import GraphQLRouter
from sqlalchemy import func
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError
from graphql import GraphQLError

from app.database import engine, Base, get_db, SessionLocal
import app.models as models
from app.seguridad import leer_actor, crear_token
from app.fechas import normalizar_datetime_utc, ahora_utc_naive, fecha_utc_para_respuesta
from app.balances import calcular_balances_por_cuenta, calcular_balance_general
from app.series import calcular_serie_cuenta, calcular_serie_empresa
from app.moneda import validar_monto, esta_en_rojo

app = FastAPI(
    title="Sistema General de Ingresos - API GraphQL",
    description="Backend para el Dashboard Financiero (Unidad III - Actividad 1)",
    version="3.1.0"
)

JWT_SECRET = os.getenv("JWT_SECRET", "propio_secreto")
JWT_ALGORITHM = "HS256"

# =====================================================================
# CORS
# =====================================================================
ALLOWED_ORIGINS = [
    "http://localhost:5173",
    "http://127.0.0.1:5173",
    "http://localhost:5500",
    "http://127.0.0.1:5500",
    "http://localhost:3000",
    "http://127.0.0.1:3000",
]
app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# =====================================================================
# SEGURIDAD Y CONTEXTO
# =====================================================================
async def get_context(request: Request, db: Session = Depends(get_db)) -> dict[str, Any]:
    auth_header = request.headers.get("Authorization", "")
    token = None
    if auth_header.startswith("Bearer "):
        token = auth_header.split(" ", 1)[1].strip()
    return {"request": request, "db": db, "token": token}

def verify_read_permission(info: strawberry.Info) -> dict:
    token = info.context.get("token")
    if not token:
        raise GraphQLError("No autenticado: Falta el token de autorización (Bearer token).")
    try:
        payload = jwt.decode(token, JWT_SECRET, algorithms=[JWT_ALGORITHM])
    except jwt.ExpiredSignatureError:
        raise GraphQLError("La sesión ha expirado. Por favor, inicia sesión nuevamente.")
    except jwt.InvalidTokenError:
        raise GraphQLError("Token inválido. Inicia sesión nuevamente.")

    permissions = payload.get("permissions", [])
    required_permissions = {"accounts:read", "movements:read", "balances:read", "READ"}

    has_permission = (
        payload.get("role") in ("ADMIN", "Admin", "READER", "Viewer", "ADMINISTRADOR", "CONSULTA", "CONTADOR")
        or any(perm in permissions for perm in required_permissions)
    )

    if not has_permission:
        raise GraphQLError("Acceso denegado: El usuario no cuenta con permisos de lectura para consultar balances.")
    return payload

def verify_password(plain_password: str, hashed_password: str) -> bool:
    return bcrypt.checkpw(plain_password.encode("utf-8"), hashed_password.encode("utf-8"))

def get_password_hash(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")

# =====================================================================
# DATOS INICIALES (Base de datos)
# =====================================================================
Base.metadata.create_all(bind=engine)

ROLES_INICIALES = [
    ("ADMINISTRADOR", "Administrador", "Administrador principal de la empresa"),
    ("CONTADOR", "Contador", "Arma cuentas y conceptos, también registra los movimientos"),
    ("CAPTURISTA", "Capturista", "Registra los movimientos"),
    ("CONSULTA", "Consulta", "Solo lee"),
]
PERMISOS_INICIALES = [
    ("company.users.read", "Ver usuarios", "Ver las membresías de la empresa"),
    ("company.users.write", "Administrar usuarios", "Crear usuarios y desactivar membresías"),
    ("accounts.read", "Consultar cuentas", "Consultar cuentas"),
    ("accounts.write", "Crear cuentas", "Crear cuentas"),
    ("concepts.read", "Consultar conceptos", "Consultar conceptos"),
    ("concepts.write", "Crear conceptos", "Crear conceptos y asignarlos a una cuenta"),
    ("transactions.read", "Consultar movimientos", "Consultar movimientos"),
    ("transactions.write", "Registrar movimientos", "Registrar un ingreso o un egreso"),
    ("roles.read", "Ver roles", "Ver roles y la matriz de permisos"),
    ("roles.write", "Administrar roles", "Asignar o quitar permisos de un rol y asignar un rol a una membresía"),
]

MATRIZ_PERMISOS = {
    "ADMINISTRADOR": [
        "company.users.read", "company.users.write",
        "accounts.read", "accounts.write",
        "concepts.read", "concepts.write",
        "transactions.read", "transactions.write",
        "roles.read", "roles.write",
    ],
    "CONTADOR": [
        "company.users.read",
        "accounts.read", "accounts.write",
        "concepts.read", "concepts.write",
        "transactions.read", "transactions.write",
        "roles.read",
    ],
    "CAPTURISTA": [
        "accounts.read", "concepts.read",
        "transactions.read", "transactions.write",
    ],
    "CONSULTA": [
        "company.users.read", "accounts.read",
        "concepts.read", "transactions.read",
    ],
}

def seed_roles_y_permisos():
    db = SessionLocal()
    try:
        if db.query(models.Role).count() == 0:
            for code, name, desc in ROLES_INICIALES:
                db.add(models.Role(code=code, name=name, description=desc))
        if db.query(models.Permission).count() == 0:
            for code, name, desc in PERMISOS_INICIALES:
                db.add(models.Permission(code=code, name=name, description=desc))
        db.commit()
    finally:
        db.close()

def seed_role_permissions():
    db = SessionLocal()
    try:
        for role_code, permission_codes in MATRIZ_PERMISOS.items():
            role = db.query(models.Role).filter(models.Role.code == role_code).first()
            if role is None:
                continue
            existing = db.query(models.RolePermission).filter(
                models.RolePermission.role_id == role.id
            ).first()
            if existing:
                continue
            for permission_code in permission_codes:
                permission = db.query(models.Permission).filter(
                    models.Permission.code == permission_code
                ).first()
                if permission is None:
                    raise ValueError(f"No existe el permiso: {permission_code}")
                db.add(models.RolePermission(
                    role_id=role.id, permission_id=permission.id, is_active=True
                ))
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()

seed_roles_y_permisos()
seed_role_permissions()

# =====================================================================
# ENUMS Y TIPOS
# =====================================================================
AccountType = strawberry.enum(models.AccountTypeEnum, name="AccountType")
ConceptType = strawberry.enum(models.ConceptTypeEnum, name="ConceptType")
TransactionType = strawberry.enum(models.TransactionTypeEnum, name="TransactionType")

@strawberry.type
class Company:
    id: strawberry.ID
    name: str
    isActive: bool

@strawberry.type
class User:
    id: strawberry.ID
    name: str
    email: str

@strawberry.type
class Role:
    id: strawberry.ID
    code: str
    name: str
    description: Optional[str]
    isActive: bool

@strawberry.type
class CompanyUserType:
    id: strawberry.ID
    companyId: strawberry.ID
    userId: strawberry.ID
    isAdmin: bool
    isActive: bool
    userName: Optional[str]
    userEmail: Optional[str]
    roleName: Optional[str]
    roleCode: Optional[str]
    user: Optional[User] = None
    role: Optional[Role] = None

@strawberry.type
class Account:
    id: strawberry.ID
    companyId: strawberry.ID
    accountType: AccountType
    name: str
    bankName: Optional[str]
    accountNumber: Optional[str]
    clabe: Optional[str]
    cardLastDigits: Optional[str]
    shortDescription: Optional[str]
    longDescription: Optional[str]
    isActive: bool
    createdAt: datetime
    updatedAt: datetime
    company: Company

@strawberry.type
class ConceptAccess:
    companyId: strawberry.ID
    canRead: bool
    canWrite: bool

@strawberry.type
class Concept:
    id: strawberry.ID
    companyId: strawberry.ID
    conceptType: ConceptType
    name: str
    shortDescription: Optional[str]
    longDescription: Optional[str]
    isActive: bool
    createdAt: datetime
    updatedAt: datetime

@strawberry.type
class AccountConcept:
    id: strawberry.ID
    accountId: strawberry.ID
    conceptId: strawberry.ID
    isActive: bool
    createdAt: datetime
    account: Account
    concept: Concept

@strawberry.type
class Transaction:
    id: strawberry.ID
    accountId: strawberry.ID
    conceptId: strawberry.ID
    transactionType: TransactionType
    amount: Decimal
    transactionDate: datetime
    capturedAt: datetime
    capturedBy: strawberry.ID
    shortDescription: Optional[str]
    longDescription: Optional[str]
    isActive: bool
    createdAt: datetime
    updatedAt: datetime
    account: Account
    concept: Concept
    capturedByUser: User

@strawberry.type
class AuthPayload:
    token: str
    tokenType: str
    user: Optional[User]

@strawberry.type
class Permission:
    id: strawberry.ID
    code: str
    name: str
    description: Optional[str]
    isActive: bool

@strawberry.type
class RolePermissionType:
    id: strawberry.ID
    roleId: strawberry.ID
    permissionId: strawberry.ID
    isActive: bool
    createdAt: datetime
    role: Role
    permission: Permission

@strawberry.type
class AccountBalance:
    accountId: strawberry.ID
    accountName: str
    isActive: bool
    openingBalance: Decimal
    totalIncome: Decimal
    totalExpense: Decimal
    profit: Decimal
    closingBalance: Decimal
    isInRed: bool

@strawberry.type
class GeneralBalance:
    companyId: strawberry.ID
    currency: str
    fromDate: date
    toDate: date
    openingBalance: Decimal
    totalIncome: Decimal
    totalExpense: Decimal
    profit: Decimal
    closingBalance: Decimal
    isInRed: bool
    accountsInRed: int
    accounts: List[AccountBalance]

@strawberry.type
class FinancialPoint:
    date: date
    totalIncome: Decimal
    totalExpense: Decimal
    net: Decimal
    balance: Decimal

@strawberry.type
class AccountFinancialSeries:
    accountId: strawberry.ID
    accountName: str
    currency: str
    fromDate: date
    toDate: date
    openingBalance: Decimal
    closingBalance: Decimal
    points: List[FinancialPoint]

@strawberry.type
class CompanyFinancialSeries:
    companyId: strawberry.ID
    currency: str
    fromDate: date
    toDate: date
    openingBalance: Decimal
    closingBalance: Decimal
    points: List[FinancialPoint]

@strawberry.type
class RolePermissionUpdate:
    role: Role
    activated: List[Permission]
    deactivated: List[Permission]
    unchanged: List[Permission]
    finalCount: int
    changed: bool

@strawberry.type
class AccountBalanceItemType:
    account_id: int = strawberry.field(name="accountId")
    account_name: str = strawberry.field(name="accountName")
    is_active: bool = strawberry.field(name="isActive")
    opening_balance: Decimal = strawberry.field(name="openingBalance")
    total_income: Decimal = strawberry.field(name="totalIncome")
    total_expense: Decimal = strawberry.field(name="totalExpense")
    profit: Decimal = strawberry.field(name="profit")
    closing_balance: Decimal = strawberry.field(name="closingBalance")
    is_in_red: bool = strawberry.field(name="isInRed")

@strawberry.type
class GeneralBalanceType:
    company_id: int = strawberry.field(name="companyId")
    currency: str
    from_date: date = strawberry.field(name="fromDate")
    to_date: date = strawberry.field(name="toDate")
    opening_balance: Decimal = strawberry.field(name="openingBalance")
    total_income: Decimal = strawberry.field(name="totalIncome")
    total_expense: Decimal = strawberry.field(name="totalExpense")
    profit: Decimal = strawberry.field(name="profit")
    closing_balance: Decimal = strawberry.field(name="closingBalance")
    is_in_red: bool = strawberry.field(name="isInRed")
    accounts_in_red: int = strawberry.field(name="accountsInRed")
    accounts: list[AccountBalanceItemType]

# =====================================================================
# INPUTS
# =====================================================================
@strawberry.input
class CreateAccountInput:
    companyId: strawberry.ID
    accountType: AccountType
    name: str
    bankName: Optional[str] = None
    accountNumber: Optional[str] = None
    clabe: Optional[str] = None
    cardLastDigits: Optional[str] = None
    shortDescription: Optional[str] = None
    longDescription: Optional[str] = None

@strawberry.input
class CreateConceptInput:
    conceptType: ConceptType
    name: str
    companyId: Optional[strawberry.ID] = None
    shortDescription: Optional[str] = None
    longDescription: Optional[str] = None

@strawberry.input
class AssignConceptToAccountInput:
    accountId: strawberry.ID
    conceptId: strawberry.ID

@strawberry.input
class CreateTransactionInput:
    accountId: strawberry.ID
    conceptId: strawberry.ID
    transactionType: TransactionType
    amount: Decimal
    idempotencyKey: str
    transactionDate: Optional[datetime] = None
    shortDescription: Optional[str] = None
    longDescription: Optional[str] = None

@strawberry.input
class LoginInput:
    email: str
    password: str

@strawberry.input
class CreateRoleInput:
    code: str
    name: str
    description: Optional[str]

@strawberry.input
class CreatePermissionInput:
    code: str
    name: str
    description: Optional[str]

@strawberry.input
class SetRolePermissionsInput:
    roleId: strawberry.ID
    permissionIds: List[strawberry.ID]

@strawberry.input
class CreateCompanyUserInput:
    name: str
    email: str
    password: str
    isAdmin: Optional[bool] = False
    roleCode: Optional[str] = None

# =====================================================================
# CONVERTIDORES
# =====================================================================
def role_to_gql(r: models.Role) -> Role:
    return Role(id=r.id, code=r.code, name=r.name, description=r.description, isActive=r.is_active)

def permission_to_gql(p: models.Permission) -> Permission:
    return Permission(id=p.id, code=p.code, name=p.name, description=p.description, isActive=p.is_active)

def account_to_gql(a: models.Account) -> Account:
    return Account(
        id=a.id, companyId=a.company_id,
        accountType=AccountType(a.account_type.value),
        name=a.name, bankName=a.bank_name, accountNumber=a.account_number,
        clabe=a.clabe, cardLastDigits=a.card_last_digits,
        shortDescription=a.short_description, longDescription=a.long_description,
        isActive=a.is_active, createdAt=a.created_at, updatedAt=a.updated_at,
        company=Company(id=a.company.id, name=a.company.name, isActive=a.company.is_active),
    )

def concept_to_gql(c: models.Concept) -> Concept:
    return Concept(
        id=c.id, companyId=c.company_id,
        conceptType=ConceptType(c.concept_type.value),
        name=c.name, shortDescription=c.short_description,
        longDescription=c.long_description, isActive=c.is_active,
        createdAt=c.created_at, updatedAt=c.updated_at,
    )

def account_concept_to_gql(ac: models.AccountConcept) -> AccountConcept:
    return AccountConcept(
        id=ac.id, accountId=ac.account_id, conceptId=ac.concept_id,
        isActive=ac.is_active, createdAt=ac.created_at,
        account=account_to_gql(ac.account), concept=concept_to_gql(ac.concept),
    )

def transaction_to_gql(t: models.Transaction) -> Transaction:
    u = t.captured_by_user
    return Transaction(
        id=t.id, accountId=t.account_id, conceptId=t.concept_id,
        transactionType=TransactionType(t.transaction_type.value),
        amount=t.amount,
        transactionDate=fecha_utc_para_respuesta(t.transaction_date),
        capturedAt=fecha_utc_para_respuesta(t.captured_at),
        capturedBy=t.captured_by,
        shortDescription=t.short_description, longDescription=t.long_description,
        isActive=t.is_active, createdAt=t.created_at, updatedAt=t.updated_at,
        account=account_to_gql(t.account), concept=concept_to_gql(t.concept),
        capturedByUser=User(id=u.id, name=u.name, email=u.email),
    )

def balance_to_gql(f: dict) -> AccountBalance:
    return AccountBalance(
        accountId=str(f["accountId"]),
        accountName=f["accountName"],
        isActive=f["isActive"],
        openingBalance=f["openingBalance"],
        totalIncome=f["income"],
        totalExpense=f["expense"],
        profit=f["profit"],
        closingBalance=f["closingBalance"],
        isInRed=esta_en_rojo(f["closingBalance"]),
    )

def points_to_gql(points: list[dict]) -> List[FinancialPoint]:
    return [
        FinancialPoint(
            date=p["date"],
            totalIncome=p["totalIncome"],
            totalExpense=p["totalExpense"],
            net=p["net"],
            balance=p["balance"],
        )
        for p in points
    ]

def resolver_balance_general(info, fromDate: date, toDate: date) -> GeneralBalance:
    db = info.context["db"]
    actor = leer_actor(db, info)
    exigir_permisos_balance(db, actor["company_user"].id)
    try:
        r = calcular_balance_general(db, int(actor["company_id"]), fromDate, toDate)
    except ValueError as e:
        raise Exception(str(e))
    return GeneralBalance(
        companyId=str(r["companyId"]),
        currency="MXN",
        fromDate=fromDate,
        toDate=toDate,
        openingBalance=r["openingBalance"],
        totalIncome=r["income"],
        totalExpense=r["expense"],
        profit=r["profit"],
        closingBalance=r["closingBalance"],
        isInRed=r["isInRed"],
        accountsInRed=r["accountsInRed"],
        accounts=[balance_to_gql(c) for c in r["accounts"]],
    )

# ---------- Idempotencia de createTransaction (U3 - Act 2, Parte 1) ----------
OPERACION_CREATE_TX = "createTransaction"
MAX_LLAVE_IDEMPOTENCIA = 100

def hash_cuerpo_movimiento(input: "CreateTransactionInput", monto: Decimal) -> str:
    """SHA-256 determinista del cuerpo del movimiento (JSON con llaves ordenadas)."""
    fecha = input.transactionDate.isoformat() if input.transactionDate else None
    cuerpo = {
        "accountId": str(input.accountId),
        "conceptId": str(input.conceptId),
        "transactionType": input.transactionType.value,
        "amount": str(monto),
        "transactionDate": fecha,
        "shortDescription": input.shortDescription,
        "longDescription": input.longDescription,
    }
    texto = json.dumps(cuerpo, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(texto.encode("utf-8")).hexdigest()

def buscar_llave(db: Session, company_id: int, llave: str):
    """Registro de la llave para esa empresa y operación, o None."""
    return db.query(models.IdempotencyKey).filter(
        models.IdempotencyKey.company_id == int(company_id),
        models.IdempotencyKey.operation == OPERACION_CREATE_TX,
        models.IdempotencyKey.idempotency_key == llave,
    ).first()

def movimiento_de_llave(db: Session, registro, hash_actual: str) -> Transaction:
    """Devuelve el movimiento original si el cuerpo coincide; si no, rechaza."""
    if registro.request_hash != hash_actual:
        raise Exception("La llave de idempotencia ya fue usada con datos distintos.")
    t = db.query(models.Transaction).filter(
        models.Transaction.id == registro.transaction_id
    ).first()
    return transaction_to_gql(t)

def exigir_permiso(db: Session, company_user_id: int, codigo: str) -> None:
    asignacion = (
        db.query(models.CompanyUserRole)
        .filter(
            models.CompanyUserRole.company_user_id == company_user_id,
            models.CompanyUserRole.is_active.is_(True),
        )
        .first()
    )
    if asignacion is None:
        raise Exception("La membresía no tiene un rol activo")
    permitido = (
        db.query(models.RolePermission)
        .join(models.Permission)
        .filter(
            models.RolePermission.role_id == asignacion.role_id,
            models.RolePermission.is_active.is_(True),
            models.Permission.code == codigo,
            models.Permission.is_active.is_(True),
        )
        .first()
    )
    if permitido is None:
        raise Exception(f"El rol no tiene el permiso {codigo}")

def exigir_permisos_balance(db: Session, company_user_id: int) -> None:
    exigir_permiso(db, company_user_id, "accounts.read")
    exigir_permiso(db, company_user_id, "transactions.read")

def aplicar_permisos_rol(db: Session, role_id, permission_ids, antes_commit=None,
                         solo_vista_previa=False):
    # solo_vista_previa=True calcula las diferencias sin escribir nada en la BD.
    try:
        ids = [int(value) for value in permission_ids]
        role_id = int(role_id)
        if role_id <= 0 or any(value <= 0 for value in ids):
            raise ValueError("Los IDs deben ser positivos")
        if len(ids) != len(set(ids)):
            raise ValueError("La lista de permisos contiene IDs duplicados")
        role = db.query(models.Role).filter(
            models.Role.id == role_id,
            models.Role.is_active.is_(True),
        ).first()
        if role is None:
            raise ValueError("El rol no existe o está inactivo")
        if role.code == "ADMINISTRADOR":
            raise ValueError("No se pueden modificar los permisos del rol ADMINISTRADOR")
        permisos = db.query(models.Permission).filter(
            models.Permission.id.in_(ids),
            models.Permission.is_active.is_(True),
        ).all() if ids else []
        if len(permisos) != len(ids):
            raise ValueError("Uno o más permisos no existen o están inactivos")
        relaciones = db.query(models.RolePermission).filter(
            models.RolePermission.role_id == role.id
        ).all()
        por_id = {r.permission_id: r for r in relaciones}
        deseados = set(ids)
        activated, deactivated, unchanged = [], [], []
        for permiso in permisos:
            relacion = por_id.get(permiso.id)
            if relacion is None:
                if not solo_vista_previa:
                    db.add(models.RolePermission(
                        role_id=role.id, permission_id=permiso.id, is_active=True
                    ))
                activated.append(permiso)
            elif not relacion.is_active:
                if not solo_vista_previa:
                    relacion.is_active = True
                activated.append(permiso)
            else:
                unchanged.append(permiso)
        for relacion in relaciones:
            if relacion.is_active and relacion.permission_id not in deseados:
                if not solo_vista_previa:
                    relacion.is_active = False
                deactivated.append(relacion.permission)
        activated.sort(key=lambda p: p.code)
        deactivated.sort(key=lambda p: p.code)
        unchanged.sort(key=lambda p: p.code)
        changed = bool(activated or deactivated)
        if solo_vista_previa:
            return {
                "role": role, "activated": activated,
                "deactivated": deactivated, "unchanged": unchanged,
                "final_count": len(ids), "changed": changed,
            }
        db.flush()
        if antes_commit is not None:
            antes_commit()
        db.commit()
        return {
            "role": role, "activated": activated,
            "deactivated": deactivated, "unchanged": unchanged,
            "final_count": len(ids), "changed": changed,
        }
    except Exception:
        db.rollback()
        raise

# =====================================================================
# QUERIES
# =====================================================================
@strawberry.type
class Query:
    @strawberry.field
    def accounts(self, info: strawberry.Info, companyId: strawberry.ID,
                 accountType: Optional[AccountType] = None,
                 activeOnly: Optional[bool] = None) -> List[Account]:
        db = info.context["db"]
        actor = leer_actor(db, info)
        exigir_permiso(db, actor["company_user"].id, "accounts.read")
        if int(companyId) != int(actor["company_id"]):
            raise Exception("No puedes acceder a otra empresa")
        q = db.query(models.Account).filter(models.Account.company_id == companyId)
        if accountType:
            q = q.filter(models.Account.account_type == accountType.value)
        if activeOnly:
            q = q.filter(models.Account.is_active == True)
        return [account_to_gql(a) for a in q.all()]

    @strawberry.field
    def concepts(self, info: strawberry.Info, companyId: Optional[strawberry.ID] = None,
                 conceptType: Optional[ConceptType] = None,
                 activeOnly: Optional[bool] = None) -> List[Concept]:
        db = info.context["db"]
        actor = leer_actor(db, info)
        exigir_permiso(db, actor["company_user"].id, "concepts.read")
        if companyId is not None and int(companyId) != int(actor["company_id"]):
            raise Exception("No puedes acceder a otra empresa")
        q = db.query(models.Concept).filter(models.Concept.company_id == actor["company_id"])
        if conceptType:
            q = q.filter(models.Concept.concept_type == conceptType.value)
        if activeOnly:
            q = q.filter(models.Concept.is_active == True)
        return [concept_to_gql(c) for c in q.all()]

    @strawberry.field
    def conceptAccess(self, info: strawberry.Info) -> ConceptAccess:
        """Permisos efectivos del módulo, sin depender de consultar Usuarios."""
        db = info.context["db"]
        actor = leer_actor(db, info)
        permisos = {
            codigo for (codigo,) in db.query(models.Permission.code)
            .join(models.RolePermission)
            .filter(
                models.RolePermission.role_id == actor["role_id"],
                models.RolePermission.is_active.is_(True),
                models.Permission.is_active.is_(True),
            ).all()
        }
        return ConceptAccess(
            companyId=str(actor["company_id"]),
            canRead="concepts.read" in permisos,
            canWrite="concepts.write" in permisos,
        )

    @strawberry.field
    def accountConcepts(self, info: strawberry.Info, accountId: strawberry.ID) -> List[AccountConcept]:
        db = info.context["db"]
        actor = leer_actor(db, info)
        exigir_permiso(db, actor["company_user"].id, "concepts.read")
        cuenta = db.query(models.Account).filter(models.Account.id == accountId).first()
        if cuenta is None or int(cuenta.company_id) != int(actor["company_id"]):
            raise Exception("La cuenta no pertenece a tu empresa")
        q = db.query(models.AccountConcept).filter(
            models.AccountConcept.account_id == accountId,
            models.AccountConcept.is_active == True,
        ).join(models.Concept).filter(
            models.Concept.company_id == actor["company_id"],
        )
        return [account_concept_to_gql(ac) for ac in q.all()]

    @strawberry.field
    def transactions(self, info: strawberry.Info, accountId: Optional[strawberry.ID] = None,
                     transactionType: Optional[TransactionType] = None,
                     limit: Optional[int] = 50, offset: Optional[int] = 0) -> List[Transaction]:
        db = info.context["db"]
        actor = leer_actor(db, info)
        exigir_permiso(db, actor["company_user"].id, "transactions.read")
        q = (
            db.query(models.Transaction)
            .join(models.Account, models.Transaction.account_id == models.Account.id)
            .filter(
                models.Transaction.is_active == True,
                models.Account.company_id == actor["company_id"],
            )
        )
        if accountId:
            q = q.filter(models.Transaction.account_id == accountId)
        if transactionType:
            q = q.filter(models.Transaction.transaction_type == transactionType.value)
        q = q.offset(offset).limit(limit)
        return [transaction_to_gql(t) for t in q.all()]

    @strawberry.field
    def roles(self, info: strawberry.Info, activeOnly: Optional[bool] = None) -> List[Role]:
        db = info.context["db"]
        actor = leer_actor(db, info)
        # Quien asigna puestos necesita el catálogo, aunque no pueda leer la matriz.
        try:
            exigir_permiso(db, actor["company_user"].id, "roles.read")
        except Exception:
            exigir_permiso(db, actor["company_user"].id, "roles.write")
        q = db.query(models.Role)
        if activeOnly:
            q = q.filter(models.Role.is_active == True)
        return [role_to_gql(r) for r in q.order_by(models.Role.id).all()]

    @strawberry.field
    def role(self, info: strawberry.Info, id: strawberry.ID) -> Optional[Role]:
        db = info.context["db"]
        actor = leer_actor(db, info)
        exigir_permiso(db, actor["company_user"].id, "roles.read")
        r = db.query(models.Role).filter(models.Role.id == id).first()
        return role_to_gql(r) if r else None

    @strawberry.field
    def permissions(self, info: strawberry.Info, activeOnly: Optional[bool] = None) -> List[Permission]:
        db = info.context["db"]
        actor = leer_actor(db, info)
        exigir_permiso(db, actor["company_user"].id, "roles.read")
        q = db.query(models.Permission)
        if activeOnly:
            q = q.filter(models.Permission.is_active == True)
        return [permission_to_gql(p) for p in q.order_by(models.Permission.id).all()]

    @strawberry.field
    def myPermissions(self, info: strawberry.Info) -> List[Permission]:
        """Permisos activos del rol actual de quien consulta (según su JWT)."""
        db = info.context["db"]
        actor = leer_actor(db, info)
        asignacion = db.query(models.CompanyUserRole).filter(
            models.CompanyUserRole.company_user_id == actor["company_user"].id,
            models.CompanyUserRole.is_active.is_(True),
        ).first()
        if asignacion is None:
            return []
        permisos = (
            db.query(models.Permission)
            .join(models.RolePermission, models.RolePermission.permission_id == models.Permission.id)
            .filter(
                models.RolePermission.role_id == asignacion.role_id,
                models.RolePermission.is_active.is_(True),
                models.Permission.is_active.is_(True),
            )
            .order_by(models.Permission.id)
            .all()
        )
        return [permission_to_gql(p) for p in permisos]

    @strawberry.field
    def previewRolePermissions(self, info: strawberry.Info, roleId: strawberry.ID,
                               permissionIds: List[strawberry.ID]) -> RolePermissionUpdate:
        """Vista previa: qué se activaría/desactivaría. No modifica la base de datos."""
        db = info.context["db"]
        actor = leer_actor(db, info)
        exigir_permiso(db, actor["company_user"].id, "roles.read")
        r = aplicar_permisos_rol(db, roleId, permissionIds, solo_vista_previa=True)
        return RolePermissionUpdate(
            role=role_to_gql(r["role"]),
            activated=[permission_to_gql(p) for p in r["activated"]],
            deactivated=[permission_to_gql(p) for p in r["deactivated"]],
            unchanged=[permission_to_gql(p) for p in r["unchanged"]],
            finalCount=r["final_count"], changed=r["changed"],
        )

    @strawberry.field
    def rolePermissions(self, info: strawberry.Info, roleId: strawberry.ID) -> List[RolePermissionType]:
        db = info.context["db"]
        actor = leer_actor(db, info)
        exigir_permiso(db, actor["company_user"].id, "roles.read")
        assignments = (
            db.query(models.RolePermission)
            .filter(
                models.RolePermission.role_id == roleId,
                models.RolePermission.is_active == True,
            )
            .all()
        )
        return [
            RolePermissionType(
                id=str(a.id),
                roleId=str(a.role_id),
                permissionId=str(a.permission_id),
                isActive=a.is_active,
                createdAt=a.created_at,
                role=role_to_gql(a.role),
                permission=permission_to_gql(a.permission),
            )
            for a in assignments
        ]

    @strawberry.field
    def users(self, info: strawberry.Info) -> List[User]:
        db = info.context["db"]
        actor = leer_actor(db, info)
        exigir_permiso(db, actor["company_user"].id, "company.users.read")
        return [User(id=u.id, name=u.name, email=u.email) for u in db.query(models.User).all()]

    @strawberry.field
    def companyUsers(
        self,
        info: strawberry.Info,
        companyId: Optional[strawberry.ID] = None,
        activeOnly: Optional[bool] = None,
    ) -> List[CompanyUserType]:
        db = info.context["db"]
        actor = leer_actor(db, info)
        exigir_permiso(db, actor["company_user"].id, "company.users.read")
        if companyId is not None and int(companyId) != int(actor["company_id"]):
            raise Exception("No puedes acceder a otra empresa")

        q = db.query(models.CompanyUser).filter(
            models.CompanyUser.company_id == actor["company_id"]
        )
        if activeOnly:
            q = q.filter(models.CompanyUser.is_active == True)

        result = []
        for m in q.all():
            cur_role_assoc = (
                db.query(models.CompanyUserRole)
                .filter(
                    models.CompanyUserRole.company_user_id == m.id,
                    models.CompanyUserRole.is_active == True,
                )
                .first()
            )
            role_obj = role_to_gql(cur_role_assoc.role) if cur_role_assoc else None
            user_obj = (
                User(id=m.user.id, name=m.user.name, email=m.user.email)
                if m.user
                else None
            )
            result.append(
                CompanyUserType(
                    id=str(m.id),
                    companyId=str(m.company_id),
                    userId=str(m.user_id),
                    isAdmin=m.is_admin,
                    isActive=m.is_active,
                    userName=m.user.name if m.user else None,
                    userEmail=m.user.email if m.user else None,
                    roleName=cur_role_assoc.role.name if cur_role_assoc else None,
                    roleCode=cur_role_assoc.role.code if cur_role_assoc else None,
                    user=user_obj,
                    role=role_obj,
                )
            )
        return result

    @strawberry.field
    def accountBalance(self, info: strawberry.Info, accountId: strawberry.ID,
                       fromDate: date, toDate: date) -> AccountBalance:
        db = info.context["db"]
        actor = leer_actor(db, info)
        exigir_permisos_balance(db, actor["company_user"].id)
        try:
            id_cuenta = int(accountId)
        except (TypeError, ValueError):
            raise Exception("Cuenta no disponible")
        try:
            filas = calcular_balances_por_cuenta(
                db, int(actor["company_id"]), fromDate, toDate,
                account_id=id_cuenta,
            )
        except ValueError as e:
            raise Exception(str(e))
        if not filas:
            raise Exception("Cuenta no disponible")
        return balance_to_gql(filas[0])

    @strawberry.field
    def generalBalance(self, info: strawberry.Info, fromDate: date, toDate: date) -> GeneralBalance:
        return resolver_balance_general(info, fromDate, toDate)

    @strawberry.field
    def companyBalance(self, info: strawberry.Info, fromDate: date, toDate: date) -> GeneralBalance:
        return resolver_balance_general(info, fromDate, toDate)

    @strawberry.field
    def accountFinancialSeries(
        self,
        info: strawberry.Info,
        accountId: strawberry.ID,
        fromDate: date,
        toDate: date,
    ) -> AccountFinancialSeries:
        db = info.context["db"]
        actor = leer_actor(db, info)
        exigir_permisos_balance(db, actor["company_user"].id)
        serie = calcular_serie_cuenta(
            db, int(actor["company_id"]), accountId, fromDate, toDate
        )
        return AccountFinancialSeries(
            accountId=serie["accountId"],
            accountName=serie["accountName"],
            currency=serie["currency"],
            fromDate=serie["fromDate"],
            toDate=serie["toDate"],
            openingBalance=serie["openingBalance"],
            closingBalance=serie["closingBalance"],
            points=points_to_gql(serie["points"]),
        )

    @strawberry.field
    def companyFinancialSeries(
        self,
        info: strawberry.Info,
        fromDate: date,
        toDate: date,
    ) -> CompanyFinancialSeries:
        db = info.context["db"]
        actor = leer_actor(db, info)
        exigir_permisos_balance(db, actor["company_user"].id)
        serie = calcular_serie_empresa(db, int(actor["company_id"]), fromDate, toDate)
        return CompanyFinancialSeries(
            companyId=serie["companyId"],
            currency=serie["currency"],
            fromDate=serie["fromDate"],
            toDate=serie["toDate"],
            openingBalance=serie["openingBalance"],
            closingBalance=serie["closingBalance"],
            points=points_to_gql(serie["points"]),
        )

# =====================================================================
# MUTATIONS
# =====================================================================
@strawberry.type
class Mutation:
    @strawberry.mutation
    def setRolePermissions(self, info: strawberry.Info, input: SetRolePermissionsInput) -> RolePermissionUpdate:
        db = info.context["db"]
        try:
            actor = leer_actor(db, info)
            exigir_permiso(db, actor["company_user"].id, "roles.write")
            resultado = aplicar_permisos_rol(db, input.roleId, input.permissionIds)
            return RolePermissionUpdate(
                role=role_to_gql(resultado["role"]),
                activated=[permission_to_gql(p) for p in resultado["activated"]],
                deactivated=[permission_to_gql(p) for p in resultado["deactivated"]],
                unchanged=[permission_to_gql(p) for p in resultado["unchanged"]],
                finalCount=resultado["final_count"],
                changed=resultado["changed"],
            )
        except Exception:
            db.rollback()
            raise

    @strawberry.mutation
    def login(self, info: strawberry.Info, input: LoginInput) -> AuthPayload:
        db = info.context["db"]
        user = db.query(models.User).filter(models.User.email == input.email).first()
        if not user or not verify_password(input.password, user.hashed_password):
            raise Exception("Credenciales incorrectas")
        if not user.is_active:
            raise Exception("Usuario inactivo")
        membresia = (
            db.query(models.CompanyUser)
            .filter(models.CompanyUser.user_id == user.id,
                    models.CompanyUser.is_active == True)
            .first()
        )
        if membresia is None:
            raise Exception("El usuario no tiene una membresía activa")
        token = crear_token(company_user_id=membresia.id, company_id=membresia.company_id)
        return AuthPayload(
            token=token,
            tokenType="Bearer",
            user=User(id=user.id, name=user.name, email=user.email),
        )

    @strawberry.mutation
    def createRole(self, info: strawberry.Info, input: CreateRoleInput) -> Role:
        db = info.context["db"]
        actor = leer_actor(db, info)
        exigir_permiso(db, actor["company_user"].id, "roles.write")
        if db.query(models.Role).filter(models.Role.code == input.code).first():
            raise Exception("Ya existe un rol con ese código")
        r = models.Role(code=input.code, name=input.name, description=input.description)
        db.add(r)
        db.commit()
        db.refresh(r)
        return role_to_gql(r)

    @strawberry.mutation
    def deactivateRole(self, info: strawberry.Info, id: strawberry.ID) -> Role:
        db = info.context["db"]
        actor = leer_actor(db, info)
        exigir_permiso(db, actor["company_user"].id, "roles.write")
        r = db.query(models.Role).filter(models.Role.id == id).first()
        if not r:
            raise Exception("Rol no encontrado")
        r.is_active = False
        db.commit()
        db.refresh(r)
        return role_to_gql(r)

    @strawberry.mutation
    def createPermission(self, info: strawberry.Info, input: CreatePermissionInput) -> Permission:
        db = info.context["db"]
        actor = leer_actor(db, info)
        exigir_permiso(db, actor["company_user"].id, "roles.write")
        if db.query(models.Permission).filter(models.Permission.code == input.code).first():
            raise Exception("Ya existe un permiso con ese código")
        p = models.Permission(code=input.code, name=input.name, description=input.description)
        db.add(p)
        db.commit()
        db.refresh(p)
        return permission_to_gql(p)

    @strawberry.mutation
    def createAccount(self, info: strawberry.Info, input: CreateAccountInput) -> Account:
        db = info.context["db"]
        actor = leer_actor(db, info)
        exigir_permiso(db, actor["company_user"].id, "accounts.write")
        if int(input.companyId) != int(actor["company_id"]):
            raise Exception("No puedes acceder a otra empresa")
        existing = db.query(models.Account).filter(
            models.Account.company_id == input.companyId,
            models.Account.name == input.name,
        ).first()
        if existing:
            raise Exception("La cuenta ya existe para esta empresa")
        db_a = models.Account(
            company_id=input.companyId, account_type=input.accountType.value,
            name=input.name, bank_name=input.bankName,
            account_number=input.accountNumber, clabe=input.clabe,
            card_last_digits=input.cardLastDigits,
            short_description=input.shortDescription,
            long_description=input.longDescription,
        )
        db.add(db_a)
        db.commit()
        db.refresh(db_a)
        return account_to_gql(db_a)

    @strawberry.mutation
    def deactivateAccount(self, info: strawberry.Info, id: strawberry.ID) -> Account:
        db = info.context["db"]
        actor = leer_actor(db, info)
        exigir_permiso(db, actor["company_user"].id, "accounts.write")
        cuenta = db.query(models.Account).filter(models.Account.id == id).first()
        if cuenta is None or int(cuenta.company_id) != int(actor["company_id"]):
            raise Exception("Cuenta no disponible")
        cuenta.is_active = False
        db.commit()
        db.refresh(cuenta)
        return account_to_gql(cuenta)

    @strawberry.mutation
    def createConcept(self, info: strawberry.Info, input: CreateConceptInput) -> Concept:
        db = info.context["db"]
        actor = leer_actor(db, info)
        exigir_permiso(db, actor["company_user"].id, "concepts.write")
        if input.companyId is not None and int(input.companyId) != int(actor["company_id"]):
            raise Exception("No puedes acceder a otra empresa")
        nombre = input.name.strip()
        if not nombre:
            raise Exception("El nombre del concepto es obligatorio")
        existing = db.query(models.Concept).filter(
            models.Concept.company_id == actor["company_id"],
            models.Concept.name == nombre,
        ).first()
        if existing:
            raise Exception("El concepto ya existe para esta empresa")
        db_c = models.Concept(
            company_id=actor["company_id"], concept_type=input.conceptType.value,
            name=nombre, short_description=input.shortDescription,
            long_description=input.longDescription,
        )
        db.add(db_c)
        db.commit()
        db.refresh(db_c)
        return concept_to_gql(db_c)

    @strawberry.mutation
    def assignConceptToAccount(self, info: strawberry.Info, input: AssignConceptToAccountInput) -> AccountConcept:
        db = info.context["db"]
        actor = leer_actor(db, info)
        exigir_permiso(db, actor["company_user"].id, "concepts.write")
        cuenta = db.query(models.Account).filter(models.Account.id == input.accountId).first()
        concepto = db.query(models.Concept).filter(models.Concept.id == input.conceptId).first()
        if (not cuenta or not concepto
                or int(cuenta.company_id) != int(actor["company_id"])
                or int(concepto.company_id) != int(actor["company_id"])):
            raise Exception("La cuenta y el concepto deben pertenecer a tu empresa")
        existing = db.query(models.AccountConcept).filter(
            models.AccountConcept.account_id == input.accountId,
            models.AccountConcept.concept_id == input.conceptId,
        ).first()
        if existing:
            if not existing.is_active:
                existing.is_active = True
                db.commit()
                db.refresh(existing)
                return account_concept_to_gql(existing)
            raise Exception("La relación cuenta-concepto ya existe")
        db_ac = models.AccountConcept(account_id=input.accountId, concept_id=input.conceptId)
        db.add(db_ac)
        db.commit()
        db.refresh(db_ac)
        return account_concept_to_gql(db_ac)

    @strawberry.mutation
    def removeConceptFromAccount(self, info: strawberry.Info, accountId: strawberry.ID,
                                 conceptId: strawberry.ID) -> bool:
        db = info.context["db"]
        actor = leer_actor(db, info)
        exigir_permiso(db, actor["company_user"].id, "concepts.write")
        cuenta = db.query(models.Account).filter(models.Account.id == accountId).first()
        if cuenta is None or int(cuenta.company_id) != int(actor["company_id"]):
            raise Exception("La cuenta no pertenece a tu empresa")
        concepto = db.query(models.Concept).filter(models.Concept.id == conceptId).first()
        if concepto is None or int(concepto.company_id) != int(actor["company_id"]):
            raise Exception("El concepto no pertenece a tu empresa")
        ac = db.query(models.AccountConcept).filter(
            models.AccountConcept.account_id == accountId,
            models.AccountConcept.concept_id == conceptId,
        ).first()
        if not ac:
            raise Exception("Relación no encontrada")
        ac.is_active = False
        db.commit()
        return True

    @strawberry.mutation
    def createTransaction(self, info: strawberry.Info, input: CreateTransactionInput) -> Transaction:
        db = info.context["db"]
        actor = leer_actor(db, info)
        exigir_permiso(db, actor["company_user"].id, "transactions.write")
        user = db.query(models.User).filter(models.User.id == actor["company_user"].user_id).first()
        if user is None or not user.is_active:
            raise Exception("Usuario inactivo o inexistente")

        llave = (input.idempotencyKey or "").strip()
        if not llave:
            raise Exception("La llave de idempotencia es obligatoria.")
        if len(llave) > MAX_LLAVE_IDEMPOTENCIA:
            raise Exception(
                f"La llave de idempotencia no puede exceder {MAX_LLAVE_IDEMPOTENCIA} caracteres.")

        try:
            monto_validado = validar_monto(input.amount)
        except ValueError as e:
            raise Exception(str(e))

        hash_actual = hash_cuerpo_movimiento(input, monto_validado)
        existente = buscar_llave(db, actor["company_id"], llave)
        if existente is not None:
            return movimiento_de_llave(db, existente, hash_actual)

        account = db.query(models.Account).filter(
            models.Account.id == input.accountId, models.Account.is_active == True
        ).first()
        if not account:
            raise Exception("La cuenta no existe.")
        concept = db.query(models.Concept).filter(
            models.Concept.id == input.conceptId, models.Concept.is_active == True
        ).first()
        if not concept:
            raise Exception("El concepto no existe.")

        if (int(account.company_id) != int(actor["company_id"])
                or int(concept.company_id) != int(actor["company_id"])):
            raise Exception("La cuenta y el concepto deben pertenecer a tu empresa")

        allowed = db.query(models.AccountConcept).filter(
            models.AccountConcept.account_id == account.id,
            models.AccountConcept.concept_id == concept.id,
            models.AccountConcept.is_active == True,
        ).first()
        if not allowed:
            raise Exception("El concepto no está permitido para la cuenta seleccionada.")

        if input.transactionType.value != concept.concept_type.value:
            raise Exception("El tipo de movimiento debe ser compatible con el tipo de concepto.")

        if input.transactionDate is not None:
            try:
                fecha_operacion = normalizar_datetime_utc(input.transactionDate)
            except ValueError as e:
                raise Exception(str(e))
        else:
            fecha_operacion = ahora_utc_naive()

        db_t = models.Transaction(
            account_id=input.accountId, concept_id=input.conceptId,
            transaction_type=input.transactionType.value, amount=monto_validado,
            transaction_date=fecha_operacion,
            captured_at=ahora_utc_naive(),
            captured_by=user.id,
            short_description=input.shortDescription,
            long_description=input.longDescription,
        )
        try:
            db.add(db_t)
            db.flush()
            db.add(models.IdempotencyKey(
                company_id=int(actor["company_id"]),
                operation=OPERACION_CREATE_TX,
                idempotency_key=llave,
                request_hash=hash_actual,
                transaction_id=db_t.id,
            ))
            db.commit()
        except IntegrityError:
            db.rollback()
            ganador = buscar_llave(db, actor["company_id"], llave)
            if ganador is None:
                raise
            return movimiento_de_llave(db, ganador, hash_actual)
        db.refresh(db_t)
        return transaction_to_gql(db_t)

    @strawberry.mutation
    def deleteTransaction(self, info: strawberry.Info, id: strawberry.ID) -> Transaction:
        db = info.context["db"]
        actor = leer_actor(db, info)
        exigir_permiso(db, actor["company_user"].id, "transactions.write")
        t = db.query(models.Transaction).filter(models.Transaction.id == id).first()
        if not t:
            raise Exception("Movimiento no encontrado")
        if int(t.account.company_id) != int(actor["company_id"]):
            raise Exception("No puedes modificar movimientos de otra empresa")
        t.is_active = False
        db.commit()
        db.refresh(t)
        return transaction_to_gql(t)

    @strawberry.mutation
    def assignPermissionToRole(self, info: strawberry.Info, roleId: strawberry.ID,
                               permissionId: strawberry.ID) -> RolePermissionType:
        db = info.context["db"]
        actor = leer_actor(db, info)
        exigir_permiso(db, actor["company_user"].id, "roles.write")
        role = db.query(models.Role).filter(models.Role.id == roleId).first()
        if not role:
            raise Exception("Rol no encontrado")
        permission = db.query(models.Permission).filter(models.Permission.id == permissionId).first()
        if not permission:
            raise Exception("Permiso no encontrado")
        assignment = db.query(models.RolePermission).filter(
            models.RolePermission.role_id == roleId,
            models.RolePermission.permission_id == permissionId,
        ).first()
        if assignment:
            if assignment.is_active:
                raise Exception("El permiso ya está asignado a este rol")
            assignment.is_active = True
        else:
            assignment = models.RolePermission(
                role_id=role.id, permission_id=permission.id, is_active=True
            )
            db.add(assignment)
        db.commit()
        db.refresh(assignment)
        return RolePermissionType(
            id=str(assignment.id),
            roleId=str(assignment.role_id),
            permissionId=str(assignment.permission_id),
            isActive=assignment.is_active,
            createdAt=assignment.created_at,
            role=role_to_gql(role),
            permission=permission_to_gql(permission),
        )

    @strawberry.mutation
    def removePermissionFromRole(self, info: strawberry.Info, roleId: strawberry.ID,
                                 permissionId: strawberry.ID) -> bool:
        db = info.context["db"]
        actor = leer_actor(db, info)
        exigir_permiso(db, actor["company_user"].id, "roles.write")
        assignment = db.query(models.RolePermission).filter(
            models.RolePermission.role_id == roleId,
            models.RolePermission.permission_id == permissionId,
        ).first()
        if not assignment:
            raise Exception("La asignación entre el rol y el permiso no existe")
        if not assignment.is_active:
            raise Exception("La asignación ya está desactivada")
        assignment.is_active = False
        db.commit()
        return True

    @strawberry.mutation
    def assignRole(self, info: strawberry.Info, companyUserId: strawberry.ID,
                   roleId: strawberry.ID) -> bool:
        db = info.context["db"]
        actor = leer_actor(db, info)
        exigir_permiso(db, actor["company_user"].id, "roles.write")
        company_user = db.query(models.CompanyUser).filter(
            models.CompanyUser.id == companyUserId
        ).first()
        if not company_user:
            raise Exception("La membresía del usuario no existe")
        if int(company_user.company_id) != int(actor["company_id"]):
            raise Exception("No puedes modificar miembros de otra empresa")
        if not company_user.is_active:
            raise Exception("La membresía del usuario está inactiva")
        role = db.query(models.Role).filter(models.Role.id == roleId).first()
        if not role:
            raise Exception("El rol no existe")
        if not role.is_active:
            raise Exception("El rol está inactivo")
        try:
            # Escribir antes de consultar la relación destino serializa las
            # asignaciones concurrentes en SQLite y evita dejar dos roles activos.
            db.query(models.CompanyUserRole).filter(
                models.CompanyUserRole.company_user_id == company_user.id,
                models.CompanyUserRole.is_active.is_(True),
            ).update({models.CompanyUserRole.is_active: False}, synchronize_session="fetch")
            assignment = db.query(models.CompanyUserRole).filter(
                models.CompanyUserRole.company_user_id == company_user.id,
                models.CompanyUserRole.role_id == role.id,
            ).first()
            if assignment:
                assignment.is_active = True
            else:
                db.add(models.CompanyUserRole(
                    company_user_id=company_user.id, role_id=role.id, is_active=True
                ))
            db.commit()
            return True
        except Exception:
            db.rollback()
            raise

    @strawberry.mutation
    def createCompanyUser(
        self, info: strawberry.Info, input: CreateCompanyUserInput
    ) -> CompanyUserType:
        db = info.context["db"]
        actor = leer_actor(db, info)
        exigir_permiso(db, actor["company_user"].id, "company.users.write")

        if input.isAdmin:
            raise Exception(
                "La empresa ya tiene un administrador principal; no se puede crear un segundo."
            )

        email_norm = input.email.strip().lower()
        if (
            db.query(models.User)
            .filter(func.lower(models.User.email) == email_norm)
            .first()
        ):
            raise Exception("Ya existe un usuario con ese correo.")

        new_user = models.User(
            name=input.name,
            email=email_norm,
            hashed_password=get_password_hash(input.password),
            is_active=True,
        )
        db.add(new_user)
        db.flush()

        membership = models.CompanyUser(
            company_id=actor["company_id"],
            user_id=new_user.id,
            is_admin=False,
            is_active=True,
        )
        db.add(membership)
        db.flush()

        role_obj = None
        role_name = None
        role_code = None
        if input.roleCode:
            role_db = (
                db.query(models.Role)
                .filter(
                    models.Role.code == input.roleCode,
                    models.Role.is_active == True,
                )
                .first()
            )
            if role_db is None:
                raise Exception(f"El rol {input.roleCode} no existe o está inactivo.")
            db.add(
                models.CompanyUserRole(
                    company_user_id=membership.id,
                    role_id=role_db.id,
                    is_active=True,
                )
            )
            role_obj = role_to_gql(role_db)
            role_name = role_db.name
            role_code = role_db.code

        db.commit()
        db.refresh(membership)
        return CompanyUserType(
            id=str(membership.id),
            companyId=str(membership.company_id),
            userId=str(membership.user_id),
            isAdmin=membership.is_admin,
            isActive=membership.is_active,
            userName=new_user.name,
            userEmail=new_user.email,
            roleName=role_name,
            roleCode=role_code,
            user=User(id=new_user.id, name=new_user.name, email=new_user.email),
            role=role_obj,
        )

    @strawberry.mutation
    def deactivateCompanyUser(
        self,
        info: strawberry.Info,
        id: Optional[strawberry.ID] = None,
        companyUserId: Optional[strawberry.ID] = None,
    ) -> CompanyUserType:
        db = info.context["db"]
        actor = leer_actor(db, info)
        exigir_permiso(db, actor["company_user"].id, "company.users.write")

        target_id = companyUserId or id
        if target_id is None:
            raise Exception("Se requiere el identificador de la membresía.")

        membership = (
            db.query(models.CompanyUser)
            .filter(models.CompanyUser.id == target_id)
            .first()
        )
        if membership is None:
            raise Exception("Membresía no encontrada.")
        if int(membership.company_id) != int(actor["company_id"]):
            raise Exception("No puedes modificar miembros de otra empresa.")
        if membership.is_admin:
            raise Exception(
                "No se puede desactivar al administrador principal."
            )

        membership.is_active = False
        db.commit()
        db.refresh(membership)

        cur_role_assoc = (
            db.query(models.CompanyUserRole)
            .filter(
                models.CompanyUserRole.company_user_id == membership.id,
                models.CompanyUserRole.is_active == True,
            )
            .first()
        )
        return CompanyUserType(
            id=str(membership.id),
            companyId=str(membership.company_id),
            userId=str(membership.user_id),
            isAdmin=membership.is_admin,
            isActive=membership.is_active,
            userName=membership.user.name if membership.user else None,
            userEmail=membership.user.email if membership.user else None,
            roleName=cur_role_assoc.role.name if cur_role_assoc else None,
            roleCode=cur_role_assoc.role.code if cur_role_assoc else None,
            user=(
                User(
                    id=membership.user.id,
                    name=membership.user.name,
                    email=membership.user.email,
                )
                if membership.user
                else None
            ),
            role=role_to_gql(cur_role_assoc.role) if cur_role_assoc else None,
        )

    @strawberry.mutation
    def createCompanyAdmin(self, info: strawberry.Info, companyName: str, adminName: str,
                           adminEmail: str, adminPassword: str) -> bool:
        db = info.context["db"]
        try:
            if db.query(models.User).filter(models.User.email == adminEmail).first():
                raise Exception("El correo ya está registrado")
            admin_role = db.query(models.Role).filter(
                models.Role.code == "ADMINISTRADOR",
                models.Role.is_active == True,
            ).first()
            if not admin_role:
                raise Exception("No existe un rol ADMINISTRADOR activo")
            company = models.Company(name=companyName, is_active=True)
            db.add(company)
            db.flush()
            user = models.User(
                name=adminName, email=adminEmail,
                hashed_password=get_password_hash(adminPassword), is_active=True,
            )
            db.add(user)
            db.flush()
            membership = models.CompanyUser(
                company_id=company.id, user_id=user.id, is_admin=True, is_active=True
            )
            db.add(membership)
            db.flush()
            db.add(models.CompanyUserRole(
                company_user_id=membership.id, role_id=admin_role.id, is_active=True
            ))
            db.commit()
            return True
        except Exception:
            db.rollback()
            raise

# =====================================================================
# INICIALIZACIÓN DE GRAPHQL (Strawberry)
# =====================================================================
schema = strawberry.Schema(query=Query, mutation=Mutation)

graphql_app = GraphQLRouter(
    schema,
    context_getter=get_context
)

app.include_router(graphql_app, prefix="/graphql")
