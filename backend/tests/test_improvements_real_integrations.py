from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

import pytest
from fastapi import HTTPException

from domain.entities.candidate_profile import CandidateProfile
from domain.entities.postulacion import Postulacion, PostulacionEstado
from domain.entities.user import User, UserRole
from domain.entities.vacante import Vacante, VacanteEstado
from infrastructure.adapters.persistence.user_repository import SqlAlchemyUserRepository
from infrastructure.api.company_helpers import resolve_company_name
from infrastructure.api.routers.auth import (
    get_company_profile,
    invite_company_team_member,
    remove_company_team_member,
    update_company_profile,
)
from infrastructure.api.routers.postulaciones import (
    listar_postulaciones_vacante,
    postularse,
)
from infrastructure.api.routers.vacantes import _to_response as vacante_to_response
from infrastructure.api.schemas.auth import CompanyProfileUpdateRequest, CompanyTeamInviteRequest
from infrastructure.api.schemas.postulaciones import PostularseRequest


def test_candidate_profile_entity_maps_embedding():
    user_id = uuid4()
    profile_id = uuid4()
    model = SimpleNamespace(
        id=profile_id,
        user_id=user_id,
        full_name="Laura Gómez",
        skills=["Python", "FastAPI"],
        experience_years=4,
        location="Bogotá",
        education="Ingeniería de Sistemas",
        cv_text="Backend engineer",
        phone="3001112233",
        portfolio_url=None,
        about_me="Especialista en APIs",
        job_title="Backend Developer",
        cv_file_url="/uploads/cv.pdf",
        embedding=[0.25, 0.75, 0.5],
    )

    entity = SqlAlchemyUserRepository._to_candidate_profile_entity(model)
    assert isinstance(entity, CandidateProfile)
    assert entity.embedding == [0.25, 0.75, 0.5]
    assert entity.about_me == "Especialista en APIs"


def test_resolve_company_name_prefers_nombre_then_email_prefix():
    with_name = SimpleNamespace(nombre="  Nubank Colombia  ", email="jobs@nubank.co")
    without_name = SimpleNamespace(nombre="   ", email="acmecorp@gmail.com")
    empty_user = SimpleNamespace(nombre=None, email="invalid")

    assert resolve_company_name(with_name) == "Nubank Colombia"
    assert resolve_company_name(without_name) == "Acmecorp"
    assert resolve_company_name(empty_user) is None
    assert resolve_company_name(None) is None


def test_vacante_to_response_includes_empresa_nombre():
    vacante = Vacante(
        id=uuid4(),
        empresa_id=uuid4(),
        titulo="Desarrollador Backend",
        descripcion="FastAPI y PostgreSQL",
        requisitos=["Python", "FastAPI"],
        ubicacion="Remoto",
        estado=VacanteEstado.ACTIVA,
        creado_en=datetime.now(UTC),
    )

    resp = vacante_to_response(vacante, lang="es", total_postulaciones=4, empresa_nombre="Acme SAS")
    assert resp.empresa_nombre == "Acme SAS"
    assert resp.total_postulaciones == 4


@pytest.mark.asyncio
async def test_postularse_uses_vector_cosine_similarity_for_passing_and_failing_scores():
    user_id = uuid4()
    profile_id = uuid4()
    empresa_id = uuid4()
    vacante_id = uuid4()
    candidate_user = User(
        id=user_id,
        email="cand@test.com",
        password_hash="h",
        role=UserRole.CANDIDATE,
        created_at=datetime.now(UTC),
    )
    vacante_model = SimpleNamespace(
        id=vacante_id,
        empresa_id=empresa_id,
        titulo="Rust Engineer",
        descripcion="Systems programming",
        requisitos=["Rust", "Systems"],
        ubicacion="Remoto",
        categoria="Tecnología",
        salario_min=None,
        salario_max=None,
        embedding=[1.0, 0.0, 0.0],
    )
    empresa_user = SimpleNamespace(id=empresa_id, nombre="RustLabs", email="hr@rustlabs.io")

    # 1. Similitud alta por embeddings incluso sin coincidencia exacta de keywords
    matching_profile = CandidateProfile(
        id=profile_id,
        user_id=user_id,
        full_name="Carlos Ruiz",
        skills=[],
        experience_years=3,
        cv_text="Systems C++ experience",
        embedding=[1.0, 0.0, 0.0],
    )
    created_post = Postulacion(
        id=uuid4(),
        candidato_id=profile_id,
        vacante_id=vacante_id,
        estado=PostulacionEstado.POSTULADO,
        fecha=datetime.now(UTC),
        score_match=None,
    )
    mock_session = AsyncMock()
    mock_post_model = SimpleNamespace(score_match=None)
    mock_session.get = AsyncMock(
        side_effect=lambda model, key: (
            vacante_model if key == vacante_id else (empresa_user if key == empresa_id else mock_post_model)
        )
    )

    with (
        patch(
            "infrastructure.adapters.persistence.user_repository.SqlAlchemyUserRepository.get_candidate_profile_by_user_id",
            new=AsyncMock(return_value=matching_profile),
        ),
        patch(
            "application.use_cases.postularse_a_vacante.PostularseAVacanteUseCase.execute",
            new=AsyncMock(return_value=created_post),
        ),
    ):
        resp = await postularse(
            PostularseRequest(vacante_id=vacante_id),
            current_user=candidate_user,
            session=mock_session,
        )

    assert resp.score_match == 84.0
    assert resp.empresa_nombre == "RustLabs"
    assert mock_post_model.score_match == pytest.approx(0.84)

    # 2. Similitud ortogonal por embeddings (sim=0 -> 30.0 <= 49.0) rechaza con HTTP 400
    orthogonal_profile = CandidateProfile(
        id=profile_id,
        user_id=user_id,
        full_name="Carlos Ruiz",
        skills=["Rust"],  # incluso teniendo skill, el vector ortogonal pesa primero
        experience_years=3,
        cv_text="CV",
        embedding=[0.0, 1.0, 0.0],
    )
    mock_session_low = AsyncMock()
    mock_session_low.get = AsyncMock(return_value=vacante_model)
    with (
        patch(
            "infrastructure.adapters.persistence.user_repository.SqlAlchemyUserRepository.get_candidate_profile_by_user_id",
            new=AsyncMock(return_value=orthogonal_profile),
        ),
        pytest.raises(HTTPException) as exc_info,
    ):
        await postularse(
            PostularseRequest(vacante_id=vacante_id),
            current_user=candidate_user,
            session=mock_session_low,
        )
    assert exc_info.value.status_code == 400


@pytest.mark.asyncio
async def test_listar_postulaciones_vacante_includes_candidato_about_me():
    empresa_id = uuid4()
    vacante_id = uuid4()
    cand_id = uuid4()
    cand_user_id = uuid4()
    company_user = User(
        id=empresa_id,
        email="emp@test.com",
        password_hash="h",
        role=UserRole.COMPANY,
        created_at=datetime.now(UTC),
    )
    postulacion = Postulacion(
        id=uuid4(),
        candidato_id=cand_id,
        vacante_id=vacante_id,
        estado=PostulacionEstado.POSTULADO,
        fecha=datetime.now(UTC),
        score_match=0.88,
    )
    cand_profile = SimpleNamespace(
        id=cand_id,
        user_id=cand_user_id,
        full_name="Ana María",
        job_title="Flutter Developer",
        skills=["Flutter", "Dart"],
        experience_years=5,
        location="Medellín",
        phone="3009998877",
        cv_file_url="/cv.pdf",
        cv_text="Flutter expert",
        about_me="Apasionada por apps móviles accesibles.",
        embedding=[1.0, 0.0],
    )
    cand_user = SimpleNamespace(id=cand_user_id, email="ana@test.com")
    vacante_model = SimpleNamespace(
        id=vacante_id,
        titulo="Mobile Dev",
        descripcion="Flutter",
        requisitos=["Flutter"],
        embedding=[1.0, 0.0],
    )

    mock_session = AsyncMock()
    mock_session.get = AsyncMock(return_value=vacante_model)
    prof_res = MagicMock()
    prof_res.scalars.return_value.all.return_value = [cand_profile]
    usr_res = MagicMock()
    usr_res.scalars.return_value.all.return_value = [cand_user]
    mock_session.execute = AsyncMock(side_effect=[prof_res, usr_res])

    with patch(
        "application.use_cases.listar_postulaciones.ListarPostulacionesVacanteUseCase.execute",
        new=AsyncMock(return_value=[postulacion]),
    ):
        results = await listar_postulaciones_vacante(
            vacante_id=vacante_id,
            current_user=company_user,
            session=mock_session,
        )

    assert len(results) == 1
    assert results[0].candidato_about_me == "Apasionada por apps móviles accesibles."
    assert results[0].candidato_nombre == "Ana María"


@pytest.mark.asyncio
async def test_company_profile_and_team_management_endpoints():
    empresa_id = uuid4()
    member_id = uuid4()
    now = datetime.now(UTC)
    company_user = User(
        id=empresa_id,
        email="owner@acme.co",
        password_hash="h",
        role=UserRole.COMPANY,
        created_at=now,
        is_premium=True,
        nombre="Acme Tech",
    )
    user_model = SimpleNamespace(
        id=empresa_id,
        email="owner@acme.co",
        nombre="Acme Tech",
        sector="Fintech",
        ubicacion="Bogotá",
        color_index=2,
    )
    existing_member = SimpleNamespace(
        id=member_id,
        empresa_id=empresa_id,
        email="recruiter@acme.co",
        role="Reclutador",
        status="invitado",
        created_at=now,
    )

    # 1. GET /empresa/perfil
    mock_session = AsyncMock()
    mock_session.get = AsyncMock(return_value=user_model)
    team_res = MagicMock()
    team_res.scalars.return_value.all.return_value = [existing_member]
    mock_session.execute = AsyncMock(return_value=team_res)

    profile = await get_company_profile(current_user=company_user, session=mock_session)
    assert profile.nombre == "Acme Tech"
    assert profile.sector == "Fintech"
    assert profile.ubicacion == "Bogotá"
    assert profile.color_index == 2
    assert len(profile.team_members) == 1
    assert profile.team_members[0].email == "recruiter@acme.co"

    # 2. PATCH /empresa/perfil
    with patch(
        "infrastructure.api.routers.auth.RedisCacheService.get_instance",
        return_value=MagicMock(invalidate_vacantes_cache=AsyncMock()),
    ):
        updated = await update_company_profile(
            CompanyProfileUpdateRequest(
                nombre="Acme Global",
                sector="Salud",
                ubicacion="Medellín",
                color_index=4,
            ),
            current_user=company_user,
            session=mock_session,
        )
    assert updated["nombre"] == "Acme Global"
    assert updated["sector"] == "Salud"
    assert updated["ubicacion"] == "Medellín"
    assert updated["color_index"] == 4

    # 3. POST /empresa/equipo (duplicado -> 409; propio correo -> 400; válido -> 201)
    with pytest.raises(HTTPException) as self_exc:
        await invite_company_team_member(
            CompanyTeamInviteRequest(email="owner@acme.co", role="Reclutador"),
            current_user=company_user,
            session=mock_session,
        )
    assert self_exc.value.status_code == 400

    dup_res = MagicMock()
    dup_res.scalar_one_or_none.return_value = existing_member
    mock_session.execute = AsyncMock(return_value=dup_res)
    with pytest.raises(HTTPException) as dup_exc:
        await invite_company_team_member(
            CompanyTeamInviteRequest(email="recruiter@acme.co", role="Reclutador"),
            current_user=company_user,
            session=mock_session,
        )
    assert dup_exc.value.status_code == 409

    ok_res = MagicMock()
    ok_res.scalar_one_or_none.return_value = None
    mock_session.execute = AsyncMock(return_value=ok_res)
    mock_session.add = MagicMock()

    async def fake_refresh(obj):
        obj.id = uuid4()
        obj.created_at = now

    mock_session.refresh = fake_refresh
    invited = await invite_company_team_member(
        CompanyTeamInviteRequest(email="nuevo@acme.co", role="Visualizador"),
        current_user=company_user,
        session=mock_session,
    )
    assert invited.email == "nuevo@acme.co"
    assert invited.role == "Visualizador"

    # 4. DELETE /empresa/equipo/{id}
    mock_session.get = AsyncMock(return_value=existing_member)
    mock_session.delete = AsyncMock()
    await remove_company_team_member(member_id, current_user=company_user, session=mock_session)
    mock_session.delete.assert_awaited_once_with(existing_member)


@pytest.mark.asyncio
async def test_profile_endpoints_expose_cv_file_url_and_unified_10mb_limit():
    from infrastructure.api.routers.profiles import (
        get_my_profile,
        get_profile,
        update_profile,
        upload_cv,
    )
    from infrastructure.api.schemas.profiles import ProfileUpdateRequest

    user_id = uuid4()
    profile_id = uuid4()
    candidate_user = User(
        id=user_id,
        email="cand@cv.co",
        password_hash="h",
        role=UserRole.CANDIDATE,
        created_at=datetime.now(UTC),
    )
    profile = CandidateProfile(
        id=profile_id,
        user_id=user_id,
        full_name="Valentina Rojas",
        skills=["Python", "SQL"],
        experience_years=3,
        location="Bogotá",
        education="Ingeniería",
        cv_text="Python developer CV",
        cv_file_url="cvs/valentina.pdf",
    )
    mock_session = AsyncMock()

    with patch(
        "infrastructure.adapters.persistence.user_repository.SqlAlchemyUserRepository.get_candidate_profile_by_user_id",
        new=AsyncMock(return_value=profile),
    ):
        me_resp = await get_my_profile(current_user=candidate_user, session=mock_session)
    assert me_resp.cv_file_url == "cvs/valentina.pdf"

    with patch(
        "application.use_cases.get_candidate_profile.GetCandidateProfileUseCase.execute",
        new=AsyncMock(return_value=profile),
    ):
        by_id_resp = await get_profile(profile_id, current_user=candidate_user, session=mock_session)
    assert by_id_resp.cv_file_url == "cvs/valentina.pdf"

    with patch(
        "application.use_cases.update_candidate_profile.UpdateCandidateProfileUseCase.execute",
        new=AsyncMock(return_value=profile),
    ):
        updated_resp = await update_profile(
            profile_id,
            ProfileUpdateRequest(full_name="Valentina Rojas", skills=["Python"], experience_years=3),
            current_user=candidate_user,
            session=mock_session,
        )
    assert updated_resp.cv_file_url == "cvs/valentina.pdf"

    # 8 MB PDF pasa el límite unificado de 10 MB; >10 MB falla con 413
    file_8mb = MagicMock()
    file_8mb.content_type = "application/pdf"
    file_8mb.filename = "cv_8mb.pdf"
    file_8mb.read = AsyncMock(return_value=b"%" + b"0" * (8 * 1024 * 1024))
    mock_bg = MagicMock()
    mock_parser = MagicMock()
    with (
        patch(
            "application.use_cases.upload_cv.UploadCvUseCase.execute",
            new=AsyncMock(return_value=profile),
        ),
        patch(
            "infrastructure.adapters.storage.s3_file_storage.S3FileStorageAdapter.generate_presigned_url",
            new=AsyncMock(return_value="https://s3/cv.pdf"),
        ),
    ):
        res_8mb = await upload_cv(
            profile_id,
            file_8mb,
            mock_bg,
            current_user=candidate_user,
            cv_parser=mock_parser,
            session=mock_session,
        )
    assert res_8mb.cv_download_url == "https://s3/cv.pdf"

    file_11mb = MagicMock()
    file_11mb.content_type = "application/pdf"
    file_11mb.filename = "cv_11mb.pdf"
    file_11mb.read = AsyncMock(return_value=b"0" * (10 * 1024 * 1024 + 1))
    with pytest.raises(HTTPException) as exc_info:
        await upload_cv(
            profile_id,
            file_11mb,
            mock_bg,
            current_user=candidate_user,
            cv_parser=mock_parser,
            session=mock_session,
        )
    assert exc_info.value.status_code == 413


@pytest.mark.asyncio
async def test_notifications_store_and_return_structured_metadata():
    from application.use_cases.publicar_vacante import (
        PublicarVacanteCommand,
        PublicarVacanteUseCase,
    )
    from domain.entities.notificacion import Notificacion
    from infrastructure.api.routers.notificaciones import obtener_notificaciones

    user_id = uuid4()
    vacante_id = uuid4()
    empresa_id = uuid4()
    saved_notifs: list[Notificacion] = []

    class _FakeNotifRepo:
        async def save_notificacion(self, notif: Notificacion) -> None:
            saved_notifs.append(notif)

        async def get_device_token_by_usuario_id(self, uid):
            return None

    class _FakePush:
        async def send_notification(self, **kwargs):
            return True

    created_vac = Vacante(
        id=vacante_id,
        empresa_id=empresa_id,
        titulo="Data Engineer",
        descripcion="ETL",
        requisitos=["Python"],
        ubicacion="Remoto",
        estado=VacanteEstado.ACTIVA,
        creado_en=datetime.now(UTC),
    )
    fake_vac_repo = MagicMock(
        create=AsyncMock(return_value=created_vac),
        update_embedding=AsyncMock(),
    )
    fake_ml = MagicMock(
        get_vacante_embedding=AsyncMock(return_value=[0.1, 0.2]),
        get_match_candidatos=AsyncMock(return_value=[SimpleNamespace(usuario_id=user_id)]),
    )
    uc = PublicarVacanteUseCase(fake_vac_repo, fake_ml, _FakeNotifRepo(), _FakePush())
    await uc.execute(
        PublicarVacanteCommand(
            empresa_id=empresa_id,
            titulo="Data Engineer",
            descripcion="ETL",
            requisitos=["Python"],
            ubicacion="Remoto",
        )
    )
    assert len(saved_notifs) == 1
    assert saved_notifs[0].metadata == {
        "vacante_id": str(vacante_id),
        "empresa_id": str(empresa_id),
    }

    cand_user = User(
        id=user_id,
        email="u@test.co",
        password_hash="h",
        role=UserRole.CANDIDATE,
        created_at=datetime.now(UTC),
    )
    with patch(
        "application.use_cases.get_notificaciones.GetNotificacionesUseCase.execute",
        new=AsyncMock(return_value=saved_notifs),
    ):
        resp = await obtener_notificaciones(
            usuario_id=user_id,
            current_user=cand_user,
            session=AsyncMock(),
        )
    assert len(resp) == 1
    assert resp[0].metadata == {
        "vacante_id": str(vacante_id),
        "empresa_id": str(empresa_id),
    }
