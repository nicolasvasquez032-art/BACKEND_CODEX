from typing import List, Literal, Optional
from pydantic import BaseModel, Field


class GenerateQuestionsRequest(BaseModel):
    job_title: str = Field(..., min_length=1, max_length=200, description="Título de la vacante, ej: Desarrollador Flutter / FastAPI")
    job_description: Optional[str] = Field(None, max_length=12000, description="Descripción o requisitos de la vacante")
    required_skills: List[str] = Field(default_factory=list, max_length=100, description="Habilidades requeridas por la empresa")
    candidate_skills: List[str] = Field(default_factory=list, max_length=100, description="Habilidades extraídas de la hoja de vida del candidato")
    experience_years: Optional[int] = Field(0, ge=0, description="Años de experiencia del candidato")


class InterviewQuestionDTO(BaseModel):
    id: str
    category: str = Field(..., description="technical, architecture, star_situational o cultural")
    question: str
    context: str
    hints: List[str] = Field(default_factory=list)


class GenerateQuestionsResponse(BaseModel):
    job_title: str
    interviewer_name: str = "Sophia - Guía de práctica TalentMatch"
    questions: List[InterviewQuestionDTO]


class EvaluateAnswerRequest(BaseModel):
    question_id: str
    question: str
    category: Literal["technical", "architecture", "star_situational", "cultural"]
    required_skills: List[str] = Field(default_factory=list, max_length=100)
    candidate_answer: str = Field(..., min_length=2, max_length=6000, description="Respuesta dada por el candidato")


class AnswerEvaluationDTO(BaseModel):
    question_id: str
    score: int = Field(..., ge=0, le=100, description="Porcentaje de criterios de la rúbrica con señales detectadas")
    strengths: List[str] = Field(default_factory=list, description="Puntos fuertes detectados")
    areas_to_improve: List[str] = Field(default_factory=list, description="Oportunidades de mejora")
    star_feedback: Optional[str] = Field(None, description="Consejo basado en la metodología STAR")
    model_answer: str = Field(..., description="Ejemplo de respuesta para la categoría")
    passed: bool
