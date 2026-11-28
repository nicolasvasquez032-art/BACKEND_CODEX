from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from application.use_cases.get_admin_metrics import (
    GetEfectividadRecomendacionUseCase,
    GetMetricasResumenUseCase,
    GetSectoresDemandaUseCase,
    GetTiempoContratacionUseCase,
)
from application.use_cases.moderar_vacante import ModerarVacanteUseCase
from domain.entities.user import UserRole
from domain.entities.vacante import VacanteEstado
from infrastructure.adapters.cache.redis_cache_service import RedisCacheService
from infrastructure.adapters.persistence.admin_metrics_repository import (
    SqlAlchemyAdminMetricasRepository,
)
from infrastructure.adapters.persistence.database import get_session
from infrastructure.adapters.persistence.models import UserModel
from infrastructure.adapters.persistence.vacante_repository import (
    SqlAlchemyVacanteRepository,
)
from infrastructure.api.company_helpers import fetch_company_names_by_id, resolve_company_name
from infrastructure.api.dependencies import require_role
from infrastructure.api.schemas.vacantes import VacanteResponse
from infrastructure.api.routers.vacantes import _to_response

router = APIRouter(
    prefix="/admin", 
    tags=["admin"], 
    dependencies=[Depends(require_role(UserRole.ADMIN))]
)


@router.get("/metricas/resumen", response_model=dict[str, int])
async def get_resumen(
    session: AsyncSession = Depends(get_session),
) -> dict[str, int]:
    repo = SqlAlchemyAdminMetricasRepository(session)
    use_case = GetMetricasResumenUseCase(repo)
    res = await use_case.execute()
    return {
        "total_candidatos": res.total_candidatos,
        "total_vacantes_activas": res.total_vacantes_activas,
        "total_postulaciones": res.total_postulaciones,
    }


@router.get("/metricas/sectores-demanda", response_model=list[dict[str, Any]])
async def get_sectores_demanda(
    limite: int = 5,
    session: AsyncSession = Depends(get_session),
) -> list[dict[str, Any]]:
    repo = SqlAlchemyAdminMetricasRepository(session)
    use_case = GetSectoresDemandaUseCase(repo)
    return await use_case.execute(limite)


@router.get("/metricas/tiempo-contratacion", response_model=dict[str, float | None])
async def get_tiempo_contratacion(
    session: AsyncSession = Depends(get_session),
) -> dict[str, float | None]:
    repo = SqlAlchemyAdminMetricasRepository(session)
    use_case = GetTiempoContratacionUseCase(repo)
    tiempo = await use_case.execute()
    return {"tiempo_promedio_dias": tiempo}


@router.get("/metricas/efectividad-recomendacion", response_model=dict[str, float | None])
async def get_efectividad_recomendacion(
    session: AsyncSession = Depends(get_session),
) -> dict[str, float | None]:
    repo = SqlAlchemyAdminMetricasRepository(session)
    use_case = GetEfectividadRecomendacionUseCase(repo)
    porcentaje = await use_case.execute()
    return {"efectividad_porcentaje": porcentaje}


@router.get("/vacantes", response_model=list[VacanteResponse])
async def listar_vacantes_para_moderacion(
    request: Request,
    estado: VacanteEstado | None = None,
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=100),
    session: AsyncSession = Depends(get_session),
) -> list[VacanteResponse]:
    repo = SqlAlchemyVacanteRepository(session)
    vacantes = await repo.list_for_moderation(estado, offset, limit)
    company_names = await fetch_company_names_by_id(
        session, [vacante.empresa_id for vacante in vacantes]
    )
    return [
        _to_response(
            vacante,
            lang=request.headers.get("accept-language"),
            empresa_nombre=company_names.get(vacante.empresa_id),
        )
        for vacante in vacantes
    ]


class ModerarVacanteRequest(BaseModel):
    estado: VacanteEstado


@router.patch("/vacantes/{vacante_id}/estado", response_model=VacanteResponse)
async def moderar_vacante(
    vacante_id: UUID,
    request: ModerarVacanteRequest,
    http_request: Request,
    session: AsyncSession = Depends(get_session),
) -> VacanteResponse:
    vacantes_repo = SqlAlchemyVacanteRepository(session)
    use_case = ModerarVacanteUseCase(vacantes_repo)
    
    try:
        vacante = await use_case.execute(vacante_id, request.estado)
        await session.commit()
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))

    empresa_user = await session.get(UserModel, vacante.empresa_id)
    await RedisCacheService.get_instance().invalidate_vacantes_cache()
    return _to_response(
        vacante,
        lang=http_request.headers.get("accept-language"),
        empresa_nombre=resolve_company_name(empresa_user),
    )
