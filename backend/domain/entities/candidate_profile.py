from dataclasses import dataclass, field
from uuid import UUID


@dataclass(frozen=True)
class CandidateProfile:
    id: UUID
    user_id: UUID
    full_name: str
    skills: list[str] = field(default_factory=list)
    experience_years: int = 0
    location: str | None = None
    education: str | None = None
    cv_text: str | None = None
    phone: str | None = None
    portfolio_url: str | None = None
    about_me: str | None = None
    job_title: str | None = None
    cv_file_url: str | None = None
    embedding: list[float] | None = field(default=None, compare=False, hash=False)

