import pytest
from httpx import ASGITransport, AsyncClient

from application.services.interview_simulator_service import InterviewSimulatorService
from infrastructure.api.app import create_app


def test_interview_simulator_service_generates_questions():
    questions = InterviewSimulatorService.generate_interview(
        job_title="Desarrollador Flutter Senior",
        job_description="Buscamos experto en Flutter, Dart, Clean Architecture y APIs REST",
        required_skills=["Flutter", "Dart", "Clean Architecture", "PostgreSQL"],
        candidate_skills=["Flutter", "Dart", "Python"],
        experience_years=3,
    )
    assert len(questions) == 4
    categories = [q["category"] for q in questions]
    assert "technical" in categories
    assert "architecture" in categories
    assert "star_situational" in categories
    assert "cultural" in categories
    assert any("Flutter" in q["question"] for q in questions)


def test_interview_simulator_service_evaluates_answer():
    eval_result = InterviewSimulatorService.evaluate_answer(
        question_id="q_123",
        question="¿Cómo optimizarías una app Flutter?",
        category="technical",
        candidate_answer="Para optimizar el rendimiento y la memoria aplicamos profiling continuo, evitamos repintados innecesarios con const widgets. Verificamos el impacto con pruebas de rendimiento en Flutter.",
        required_skills=["Flutter"],
    )
    assert eval_result["score"] >= 70
    assert eval_result["passed"] is True
    assert len(eval_result["strengths"]) > 0
    assert len(eval_result["areas_to_improve"]) > 0
    assert "model_answer" in eval_result


def test_interview_simulator_star_evaluation():
    eval_result = InterviewSimulatorService.evaluate_answer(
        question_id="q_star",
        question="Cuéntame sobre una ocasión de presión...",
        category="star_situational",
        candidate_answer="La situación fue un fallo en pasarela de pagos. Mi tarea fue aislar el fallo. Como acción implementamos un circuito de reintentos y el resultado fue que logramos restaurar el servicio en 10 minutos con cero pérdidas.",
    )
    assert eval_result["score"] >= 75
    assert eval_result["star_feedback"] is not None


def test_interview_simulator_does_not_award_points_for_length_alone():
    evaluation = InterviewSimulatorService.evaluate_answer(
        question_id="q_technical",
        question="¿Cómo medirías el rendimiento de una aplicación Flutter?",
        category="technical",
        candidate_answer="Me entusiasma la posibilidad de presentar una buena respuesta. " * 10,
    )
    assert evaluation["score"] == 0
    assert not evaluation["passed"]


@pytest.mark.asyncio
async def test_interview_simulator_endpoints():
    app = create_app()
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        # 1. Generar preguntas
        resp = await client.post(
            "/interview-simulator/questions",
            json={
                "job_title": "Desarrollador Full Stack Python",
                "required_skills": ["Python", "FastAPI", "Docker"],
            },
        )
        assert resp.status_code == 200
        data = resp.json()
        assert len(data["questions"]) == 4
        q1 = data["questions"][0]

        # 2. Evaluar respuesta
        resp_eval = await client.post(
            "/interview-simulator/evaluate",
            json={
                "question_id": q1["id"],
                "question": q1["question"],
                "category": q1["category"],
                "candidate_answer": "Utilizo arquitecturas limpias con FastAPI, profiling de latencia y pruebas automatizadas con pytest.",
            },
        )
        assert resp_eval.status_code == 200
        eval_data = resp_eval.json()
        assert "score" in eval_data
        assert eval_data["score"] > 50
        assert eval_data["passed"] is True
