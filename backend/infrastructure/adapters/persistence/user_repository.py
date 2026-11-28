from calendar import monthrange
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from domain.entities.candidate_profile import CandidateProfile
from domain.entities.password_reset_token import PasswordResetToken
from domain.entities.user import User, UserRole
from infrastructure.adapters.persistence.models import (
    CandidateProfileModel,
    PasswordResetTokenModel,
    ProPaymentModel,
    UserModel,
)


class SqlAlchemyUserRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    # ── Usuarios ────────────────────────────────────────────────────────────

    async def find_by_email(self, email: str) -> User | None:
        result = await self._session.execute(select(UserModel).where(UserModel.email == email))
        model = result.scalar_one_or_none()
        return self._to_user_entity(model) if model else None

    async def find_by_id(self, user_id: UUID) -> User | None:
        model = await self._session.get(UserModel, user_id)
        return self._to_user_entity(model) if model else None

    async def create_user(self, email: str, password_hash: str, role: UserRole) -> User:
        model = UserModel(email=email, password_hash=password_hash, role=role)
        self._session.add(model)
        await self._session.flush()
        return self._to_user_entity(model)

    async def update_user_password(self, user_id: UUID, new_password_hash: str) -> None:
        model = await self._session.get(UserModel, user_id)
        if model is not None:
            model.password_hash = new_password_hash
            await self._session.flush()

    async def record_pro_payment(
        self, company_id: UUID, payment_id: str, approved_at: datetime
    ) -> bool:
        result = await self._session.execute(
            select(UserModel)
            .where(UserModel.id == company_id, UserModel.role == UserRole.COMPANY)
            .with_for_update()
        )
        company = result.scalar_one_or_none()
        if company is None or await self._session.get(ProPaymentModel, payment_id):
            return False

        starts_at = max(approved_at, company.premium_expires_at or approved_at)
        year = starts_at.year + (starts_at.month == 12)
        month = starts_at.month % 12 + 1
        day = min(starts_at.day, monthrange(year, month)[1])
        expires_at = starts_at.replace(year=year, month=month, day=day)
        company.premium_expires_at = expires_at
        self._session.add(ProPaymentModel(
            payment_id=payment_id,
            company_id=company_id,
            approved_at=approved_at,
            expires_at=expires_at,
        ))
        return True

    # ── Perfiles de candidato ────────────────────────────────────────────────

    async def create_candidate_profile(
        self,
        user_id: UUID,
        full_name: str,
        skills: list[str],
        experience_years: int,
        location: str | None,
        education: str | None,
        phone: str | None = None,
        portfolio_url: str | None = None,
        about_me: str | None = None,
        job_title: str | None = None,
    ) -> CandidateProfile:
        model = CandidateProfileModel(
            user_id=user_id,
            full_name=full_name,
            skills=skills,
            experience_years=experience_years,
            location=location,
            education=education,
            phone=phone,
            portfolio_url=portfolio_url,
            about_me=about_me,
            job_title=job_title,
        )
        self._session.add(model)
        await self._session.flush()
        return self._to_candidate_profile_entity(model)

    async def get_candidate_profile_by_user_id(self, user_id: UUID) -> CandidateProfile | None:
        result = await self._session.execute(
            select(CandidateProfileModel).where(CandidateProfileModel.user_id == user_id)
        )
        model = result.scalar_one_or_none()
        return self._to_candidate_profile_entity(model) if model else None

    async def get_candidate_profile_by_id(self, profile_id: UUID) -> CandidateProfile | None:
        model = await self._session.get(CandidateProfileModel, profile_id)
        return self._to_candidate_profile_entity(model) if model else None

    async def update_candidate_profile(
        self,
        profile_id: UUID,
        full_name: str,
        skills: list[str],
        experience_years: int,
        location: str | None,
        education: str | None,
        phone: str | None = None,
        portfolio_url: str | None = None,
        about_me: str | None = None,
        job_title: str | None = None,
    ) -> CandidateProfile:
        model = await self._session.get(CandidateProfileModel, profile_id)
        if model is None:
            raise ValueError(f"Perfil {profile_id} no encontrado en BD")
        model.full_name = full_name
        model.skills = skills
        model.experience_years = experience_years
        model.location = location
        model.education = education
        model.phone = phone
        model.portfolio_url = portfolio_url
        model.about_me = about_me
        model.job_title = job_title
        await self._session.flush()
        return self._to_candidate_profile_entity(model)

    async def update_cv_text(
        self, profile_id: UUID, cv_text: str, cv_file_url: str | None = None
    ) -> CandidateProfile:
        model = await self._session.get(CandidateProfileModel, profile_id)
        if model is None:
            raise ValueError(f"Perfil {profile_id} no encontrado en BD")
        model.cv_text = cv_text
        if cv_file_url is not None:
            model.cv_file_url = cv_file_url
        await self._session.flush()
        return self._to_candidate_profile_entity(model)

    async def update_embedding_candidato(self, profile_id: UUID, embedding: list[float]) -> None:
        model = await self._session.get(CandidateProfileModel, profile_id)
        if model:
            model.embedding = embedding
            await self._session.commit()

    # --- Password Reset Tokens ---de recuperación de contraseña ────────────────────────────────

    async def create_password_reset_token(
        self,
        user_id: UUID,
        token_hash: str,
        expires_at: datetime,
    ) -> PasswordResetToken:
        model = PasswordResetTokenModel(
            user_id=user_id,
            token_hash=token_hash,
            expires_at=expires_at,
        )
        self._session.add(model)
        await self._session.flush()
        return self._to_reset_token_entity(model)

    async def find_password_reset_token(self, token_hash: str) -> PasswordResetToken | None:
        result = await self._session.execute(
            select(PasswordResetTokenModel).where(
                PasswordResetTokenModel.token_hash == token_hash
            )
        )
        model = result.scalar_one_or_none()
        return self._to_reset_token_entity(model) if model else None

    async def mark_token_used(self, token_id: UUID) -> None:
        model = await self._session.get(PasswordResetTokenModel, token_id)
        if model is not None:
            model.used = True
            await self._session.flush()

    # ── Mapeadores a entidades de dominio ───────────────────────────────────

    @staticmethod
    def _to_user_entity(model: UserModel) -> User:
        expires_at = model.premium_expires_at
        return User(
            id=model.id,
            email=model.email,
            password_hash=model.password_hash,
            role=model.role,
            is_premium=model.is_premium or (expires_at is not None and expires_at > datetime.now(UTC)),
            created_at=model.created_at,
            nombre=getattr(model, "nombre", None),
            premium_expires_at=None if model.is_premium else expires_at,
        )

    @staticmethod
    def _to_candidate_profile_entity(model: CandidateProfileModel) -> CandidateProfile:
        return CandidateProfile(
            id=model.id,
            user_id=model.user_id,
            full_name=model.full_name,
            skills=list(model.skills),
            experience_years=model.experience_years,
            location=model.location,
            education=model.education,
            cv_text=model.cv_text,
            phone=model.phone,
            portfolio_url=model.portfolio_url,
            about_me=model.about_me,
            job_title=model.job_title,
            cv_file_url=model.cv_file_url,
            embedding=list(model.embedding) if model.embedding is not None else None,
        )

    @staticmethod
    def _to_reset_token_entity(model: PasswordResetTokenModel) -> PasswordResetToken:
        return PasswordResetToken(
            id=model.id,
            user_id=model.user_id,
            token_hash=model.token_hash,
            expires_at=model.expires_at,
            used=model.used,
        )
