from uuid import UUID

from sqlalchemy import case, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from domain.entities.vacante import Vacante, VacanteEstado
from infrastructure.adapters.persistence.models import PostulacionModel, UserModel, VacanteModel


class SqlAlchemyVacanteRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def create(
        self,
        empresa_id: UUID,
        titulo: str,
        descripcion: str,
        requisitos: list[str],
        ubicacion: str,
        categoria: str | None,
        salario_min: float | None,
        salario_max: float | None,
        latitud: float | None = None,
        longitud: float | None = None,
    ) -> Vacante:
        model = VacanteModel(
            empresa_id=empresa_id,
            titulo=titulo,
            descripcion=descripcion,
            requisitos=requisitos,
            ubicacion=ubicacion,
            categoria=categoria,
            salario_min=salario_min,
            salario_max=salario_max,
            latitud=latitud,
            longitud=longitud,
        )
        self._session.add(model)
        await self._session.flush()
        return self._to_entity(model)

    async def find_by_id(self, vacante_id: UUID) -> Vacante | None:
        model = await self._session.get(VacanteModel, vacante_id)
        return self._to_entity(model) if model else None

    async def list_activas(
        self,
        ubicacion: str | None = None,
        categoria: str | None = None,
        query: str | None = None,
        offset: int = 0,
        limit: int = 20,
    ) -> list[Vacante]:
        stmt = select(VacanteModel).where(VacanteModel.estado == VacanteEstado.ACTIVA)
        if ubicacion:
            stmt = stmt.where(VacanteModel.ubicacion.ilike(f"%{ubicacion}%"))
        if categoria:
            stmt = stmt.where(VacanteModel.categoria.ilike(f"%{categoria}%"))
        if query and query.strip():
            q = f"%{query.strip()}%"
            stmt = stmt.where(
                or_(
                    VacanteModel.titulo.ilike(q),
                    VacanteModel.descripcion.ilike(q),
                    VacanteModel.categoria.ilike(q),
                    VacanteModel.ubicacion.ilike(q),
                )
            )
        stmt = (
            stmt.order_by(VacanteModel.es_destacada.desc(), VacanteModel.creado_en.desc(), VacanteModel.id.desc())
            .offset(offset)
            .limit(limit)
        )
        result = await self._session.execute(stmt)
        return [self._to_entity(m) for m in result.scalars().all()]

    async def list_for_moderation(
        self, estado: VacanteEstado | None, offset: int, limit: int
    ) -> list[Vacante]:
        stmt = select(VacanteModel)
        if estado is not None:
            stmt = stmt.where(VacanteModel.estado == estado)
        result = await self._session.execute(
            stmt.order_by(VacanteModel.creado_en.desc(), VacanteModel.id.desc())
            .offset(offset)
            .limit(limit)
        )
        return [self._to_entity(model) for model in result.scalars().all()]

    async def list_for_company(
        self, company_id: UUID, estado: VacanteEstado | None, offset: int, limit: int
    ) -> list[Vacante]:
        stmt = select(VacanteModel).where(VacanteModel.empresa_id == company_id)
        if estado is not None:
            stmt = stmt.where(VacanteModel.estado == estado)
        result = await self._session.execute(
            stmt.order_by(VacanteModel.creado_en.desc(), VacanteModel.id.desc())
            .offset(offset)
            .limit(limit)
        )
        return [self._to_entity(model) for model in result.scalars().all()]

    async def company_summary(
        self, company_id: UUID
    ) -> tuple[dict[VacanteEstado, int], int, float | None]:
        states = await self._session.execute(
            select(VacanteModel.estado, func.count())
            .where(VacanteModel.empresa_id == company_id)
            .group_by(VacanteModel.estado)
        )
        score = PostulacionModel.score_match
        applications = await self._session.execute(
            select(func.count(), func.avg(case((score <= 1, score * 100), else_=score)))
            .join(VacanteModel, VacanteModel.id == PostulacionModel.vacante_id)
            .where(VacanteModel.empresa_id == company_id)
        )
        total_applications, average = applications.one()
        return dict(states.all()), total_applications, average

    async def lock_company(self, company_id: UUID) -> None:
        # Serialize publications and reactivations for one company.
        await self._session.execute(
            select(UserModel.id).where(UserModel.id == company_id).with_for_update()
        )

    async def count_company_active(self, company_id: UUID) -> int:
        count = await self._session.scalar(
            select(func.count()).select_from(VacanteModel).where(
                VacanteModel.empresa_id == company_id,
                VacanteModel.estado == VacanteEstado.ACTIVA,
            )
        )
        return count or 0

    async def set_destacada(self, vacante_id: UUID, es_destacada: bool = True) -> Vacante:
        model = await self._session.get(VacanteModel, vacante_id)
        if model is None:
            raise ValueError(f"Vacante {vacante_id} no encontrada en BD")
        model.es_destacada = es_destacada
        await self._session.flush()
        return self._to_entity(model)

    async def update(
        self,
        vacante_id: UUID,
        titulo: str,
        descripcion: str,
        requisitos: list[str],
        ubicacion: str,
        categoria: str | None,
        salario_min: float | None,
        salario_max: float | None,
    ) -> Vacante:
        model = await self._session.get(VacanteModel, vacante_id)
        if model is None:
            raise ValueError(f"Vacante {vacante_id} no encontrada en BD")
        model.titulo = titulo
        model.descripcion = descripcion
        model.requisitos = requisitos
        model.ubicacion = ubicacion
        model.categoria = categoria
        model.salario_min = salario_min
        model.salario_max = salario_max
        await self._session.flush()
        return self._to_entity(model)

    async def change_estado(self, vacante_id: UUID, nuevo_estado: VacanteEstado) -> Vacante:
        model = await self._session.get(VacanteModel, vacante_id)
        if model is None:
            raise ValueError(f"Vacante {vacante_id} no encontrada en BD")
        model.estado = nuevo_estado
        await self._session.flush()
        return self._to_entity(model)

    async def update_embedding(self, vacante_id: UUID, embedding: list[float]) -> None:
        model = await self._session.get(VacanteModel, vacante_id)
        if model:
            model.embedding = embedding
            await self._session.commit()

    async def delete(self, vacante_id: UUID) -> None:
        model = await self._session.get(VacanteModel, vacante_id)
        if model:
            await self._session.delete(model)
            await self._session.flush()

    @staticmethod
    def _to_entity(model: VacanteModel) -> Vacante:
        return Vacante(
            id=model.id,
            empresa_id=model.empresa_id,
            titulo=model.titulo,
            descripcion=model.descripcion,
            requisitos=list(model.requisitos),
            ubicacion=model.ubicacion,
            estado=model.estado,
            creado_en=model.creado_en,
            categoria=model.categoria,
            salario_min=model.salario_min,
            salario_max=model.salario_max,
            latitud=model.latitud,
            longitud=model.longitud,
            es_destacada=getattr(model, "es_destacada", False),
        )
