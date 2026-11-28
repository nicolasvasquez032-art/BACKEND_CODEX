import inspect
from collections.abc import Iterable
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from infrastructure.adapters.persistence.models import UserModel


def resolve_company_name(user: object | None) -> str | None:
    """Devuelve el nombre comercial de la empresa o, en su defecto, el prefijo de correo."""
    if user is None:
        return None
    raw_nombre = getattr(user, "nombre", None)
    if isinstance(raw_nombre, str) and raw_nombre.strip():
        return raw_nombre.strip()
    raw_email = getattr(user, "email", None)
    if isinstance(raw_email, str) and "@" in raw_email:
        prefix = raw_email.split("@", 1)[0].strip()
        if prefix:
            return prefix.capitalize()
    return None


async def fetch_company_names_by_id(
    session: AsyncSession,
    empresa_ids: Iterable[UUID],
) -> dict[UUID, str]:
    """Carga en lote los nombres comerciales de las empresas para evitar consultas N+1."""
    unique_ids = [eid for eid in dict.fromkeys(empresa_ids) if isinstance(eid, UUID)]
    if not unique_ids:
        return {}
    result = await session.execute(select(UserModel).where(UserModel.id.in_(unique_ids)))
    scalars_obj = result.scalars()
    if inspect.isawaitable(scalars_obj):
        scalars_obj.close()
        return {}
    users = scalars_obj.all() if hasattr(scalars_obj, "all") else []
    names: dict[UUID, str] = {}
    if not isinstance(users, list):
        try:
            users = list(users)
        except TypeError:
            return names
    for user in users:
        uid = getattr(user, "id", None)
        if not isinstance(uid, UUID):
            continue
        name = resolve_company_name(user)
        if name:
            names[uid] = name
    return names
