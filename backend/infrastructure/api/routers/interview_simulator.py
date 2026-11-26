"""API de práctica guiada para entrevistas."""
from fastapi import APIRouter, status

from application.services.interview_simulator_service import InterviewSimulatorService
from infrastructure.api.schemas.interview_simulator import (
    AnswerEvaluationDTO,
    EvaluateAnswerRequest,
    GenerateQuestionsRequest,
    GenerateQuestionsResponse,
    InterviewQuestionDTO,
)

router = APIRouter(prefix="/interview-simulator", tags=["interview-simulator"])


@router.post(
    "/questions",
    response_model=GenerateQuestionsResponse,
    status_code=status.HTTP_200_OK,
    summary="Prepara preguntas según la vacante y las habilidades del candidato",
)
async def generate_interview_questions(payload: GenerateQuestionsRequest) -> GenerateQuestionsResponse:
    raw_questions = InterviewSimulatorService.generate_interview(
        job_title=payload.job_title,
        job_description=payload.job_description,
        required_skills=payload.required_skills,
        candidate_skills=payload.candidate_skills,
        experience_years=payload.experience_years or 0,
    )
    dto_questions = [InterviewQuestionDTO(**q) for q in raw_questions]
    return GenerateQuestionsResponse(
        job_title=payload.job_title,
        questions=dto_questions,
    )


@router.post(
    "/evaluate",
    response_model=AnswerEvaluationDTO,
    status_code=status.HTTP_200_OK,
    summary="Revisa la respuesta con una rúbrica de práctica",
)
async def evaluate_interview_answer(payload: EvaluateAnswerRequest) -> AnswerEvaluationDTO:
    result = InterviewSimulatorService.evaluate_answer(
        question_id=payload.question_id,
        question=payload.question,
        category=payload.category,
        candidate_answer=payload.candidate_answer,
        required_skills=payload.required_skills,
    )
    return AnswerEvaluationDTO(**result)
