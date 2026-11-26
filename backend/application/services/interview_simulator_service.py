"""Preguntas de práctica y rúbricas de entrevista basadas en señales de texto."""
from typing import List, Dict, Any
import re
import uuid
import unicodedata

_TECH_KEYWORDS = {
    "flutter", "dart", "python", "fastapi", "django", "react", "vue", "angular",
    "node", "nodejs", "javascript", "typescript", "sql", "postgresql", "mysql",
    "docker", "kubernetes", "aws", "gcp", "azure", "git", "java", "spring",
    "c#", ".net", "kotlin", "swift", "mongodb", "redis", "linux", "ci/cd", "rest", "graphql"
}

_NON_TECHNICAL_TERMS = {
    "ingles", "english", "hablar ingles", "b1", "b2", "c1", "c2", "comunicacion",
    "liderazgo", "proactivo", "trabajo en equipo", "bachiller", "profesional", "remoto", "presencial",
    "disponibilidad", "tiempo completo", "experiencia"
}


def _normalize(text: str) -> str:
    return "".join(
        char for char in unicodedata.normalize("NFKD", text.casefold())
        if not unicodedata.combining(char)
    )


def _contains(text: str, phrase: str) -> bool:
    return re.search(rf"(?<!\w){re.escape(_normalize(phrase))}(?!\w)", text) is not None


def _tech_in(text: str) -> list[str]:
    normalized = _normalize(text)
    matches = (
        (match.start(), -len(tech), tech)
        for tech in _TECH_KEYWORDS
        if (match := re.search(rf"(?<!\w){re.escape(tech)}(?!\w)", normalized))
    )
    return [tech for _, _, tech in sorted(matches)]


_RUBRICS = {
    "technical": (
        ("Diagnóstico", ("profiling", "latencia", "metricas", "medir", "memoria", "logs", "trazas")),
        ("Acción concreta", ("arquitectura", "arquitecturas", "cache", "indice", "repintados", "desacoplamos", "asincrono", "batch", "concurrencia")),
        ("Verificación", ("pruebas", "test", "pytest", "benchmark", "comparar", "verificar", "validar")),
    ),
    "architecture": (
        ("Responsabilidades", ("responsabilidad", "responsabilidades", "modulos", "capas", "dominio")),
        ("Dependencias", ("interfaz", "interfaces", "puertos", "adaptadores", "inversion", "inyeccion", "desacoplamiento")),
        ("Verificación", ("pruebas", "test", "mock", "mocks", "validar")),
    ),
    "star_situational": (
        ("Situación", ("situacion", "incidente", "fallo", "problema", "contexto")),
        ("Tarea", ("tarea", "rol", "responsabilidad", "me encargue", "me asignaron")),
        ("Acción", ("accion", "implemente", "implementamos", "coordine", "analice", "propuse", "resolvi")),
        ("Resultado", ("resultado", "logramos", "redujimos", "mejoramos", "evitamos")),
    ),
    "cultural": (
        ("Motivación", ("motiva", "interesa", "apasiona", "objetivo", "meta", "oportunidad")),
        ("Colaboración", ("equipo", "colaborar", "colabore", "compartir", "escuchar", "feedback")),
        ("Ejemplo", ("por ejemplo", "proyecto", "experiencia", "he trabajado", "aprendi")),
    ),
}

_REFERENCE_ANSWERS = {
    "technical": "Primero mediría la latencia y el consumo de recursos. Aislaría el cuello de botella con un perfilador, aplicaría un cambio y compararía las mismas métricas antes y después.",
    "architecture": "Separaría la lógica de negocio de la persistencia con una interfaz. Inyectaría el adaptador y comprobaría las reglas de negocio con pruebas independientes de la base de datos.",
    "star_situational": "Un despliegue interrumpió un servicio. Mi tarea era coordinar la recuperación. Revertí el cambio y documenté la causa con el equipo. Recuperamos el servicio en diez minutos.",
    "cultural": "Me interesa el reto principal de la vacante. En un proyecto anterior afronté un reto parecido, coordiné las entregas con mi equipo y aprendí una práctica que puedo aportar aquí.",
}


class InterviewSimulatorService:
    @staticmethod
    def generate_interview(
        job_title: str,
        job_description: str | None = None,
        required_skills: List[str] | None = None,
        candidate_skills: List[str] | None = None,
        experience_years: int = 1,
    ) -> List[Dict[str, Any]]:
        requirements = required_skills or []
        profile_skills = candidate_skills or []
        technologies = _tech_in(" ".join([job_title, *requirements, job_description or ""]))
        relevant_skills = [
            skill.strip() for skill in requirements
            if skill.strip() and _normalize(skill.strip()) not in _NON_TECHNICAL_TERMS
        ]
        main_skill = technologies[0] if technologies else (relevant_skills or [job_title])[0]
        secondary_skill = next(
            (tech for tech in technologies if tech != main_skill), main_skill
        )
        main_skill = {"sql": "SQL", "flutter": "Flutter", "fastapi": "FastAPI"}.get(main_skill, main_skill)
        has_english = any(
            _contains(_normalize(requirement), "ingles") or _contains(_normalize(requirement), "english")
            for requirement in requirements
        )
        common_skill = next(
            (skill for skill in requirements if any(
                _contains(_normalize(candidate_skill), skill)
                for candidate_skill in profile_skills
            )),
            None,
        )
        practice_context = (
            f"Relaciona tu respuesta con un ejemplo de {common_skill} de tu perfil."
            if common_skill else "Puedes usar un ejemplo de un proyecto, práctica o experiencia laboral."
        )
        scenario = (
            "Cuéntame cómo coordinaste la solución de un problema bajo presión y cómo mediste el resultado."
            if experience_years >= 3
            else "Cuéntame sobre un problema difícil que resolviste en un proyecto, práctica o trabajo."
        )

        questions: List[Dict[str, Any]] = [
            {
                "id": f"q_{uuid.uuid4().hex[:8]}",
                "category": "technical",
                "question": f"¿Cómo detectarías y corregirías un problema de rendimiento al trabajar con {main_skill}?" if technologies
                else f"¿Cómo mejorarías un proceso o resolverías un problema relacionado con {main_skill}?",
                "context": practice_context,
                "hints": [
                    "Menciona gestión de memoria, concurrencia o prevención de repintados/bloqueos.",
                    "Haz referencia a herramientas de profiling o métricas objetivas.",
                    "Explica cómo aíslas la causa raíz antes de aplicar optimizaciones."
                ],
            },
            {
                "id": f"q_{uuid.uuid4().hex[:8]}",
                "category": "architecture",
                "question": f"Explica cómo aplicarías los principios SOLID o Clean Architecture al diseñar un módulo con {secondary_skill}." if technologies
                else f"¿Cómo organizarías un proyecto propio del puesto de {job_title} y verificarías su resultado?",
                "context": "Esta pregunta evalúa tu capacidad para mantener código modular, testeable y con bajo acoplamiento.",
                "hints": [
                    "Inversión de Dependencias (DIP) y el uso de puertos y adaptadores.",
                    "Sustitución de Liskov para facilitar mocks en pruebas unitarias.",
                    "Principio de Responsabilidad Única (SRP) en casos de uso atómicos."
                ],
            },
            {
                "id": f"q_{uuid.uuid4().hex[:8]}",
                "category": "star_situational",
                "question": scenario,
                "context": "Evaluación conductual bajo Metodología STAR (Situación, Tarea, Acción y Resultado cuantificable).",
                "hints": [
                    "Situación: Describe brevemente el problema y su impacto.",
                    "Tarea: Cuál era tu responsabilidad específica en ese incidente.",
                    "Acción: Qué medidas tomaste junto a tu equipo para mitigarlo.",
                    "Resultado: Cuál fue el resultado y qué medidas preventivas adoptaron."
                ],
            },
            {
                "id": f"q_{uuid.uuid4().hex[:8]}",
                "category": "cultural",
                "question": (
                    f"Dado que la posición requiere inglés, ¿cómo te desenvuelves comunicándote y colaborando técnicamente en este idioma?"
                    if has_english
                    else f"¿Qué te motivó a postularte a esta posición de '{job_title}' y cómo encaja con tus metas profesionales a mediano plazo?"
                ),
                "context": "Alineación cultural, proactividad y proyección en el equipo de trabajo.",
                "hints": [
                    "Conecta las tecnologías del puesto con tus metas de crecimiento.",
                    "Demuestra entusiasmo por resolver problemas reales del producto.",
                    "Destaca tu disposición para colaborar y compartir conocimiento."
                ],
            },
        ]
        return questions

    @staticmethod
    def evaluate_answer(
        question_id: str,
        question: str,
        category: str,
        candidate_answer: str,
        required_skills: List[str] | None = None,
    ) -> Dict[str, Any]:
        text = _normalize(candidate_answer.strip())
        rubric = list(_RUBRICS[category])
        if category in {"technical", "architecture"}:
            topics = _tech_in(question)
            if not topics:
                topics = _tech_in(" ".join(required_skills or []))
            if topics:
                rubric.append(("Tecnología de la pregunta", tuple(topics)))

        matched = [
            label for label, signals in rubric
            if any(_contains(text, signal) for signal in signals)
        ]
        missing = [label for label, _ in rubric if label not in matched]
        score = round(100 * len(matched) / len(rubric))
        return {
            "question_id": question_id,
            "score": score,
            "strengths": [f"Señales detectadas: {', '.join(matched)}."] if matched else [],
            "areas_to_improve": [
                f"Revisa si explicaste estos criterios con un ejemplo: {', '.join(missing)}."
                if missing else "Relee la respuesta y añade un ejemplo que respalde tu razonamiento."
            ],
            "star_feedback": (
                "STAR: describe la situación, tu tarea, la acción que tomaste y el resultado."
                if category == "star_situational" else None
            ),
            "model_answer": _REFERENCE_ANSWERS[category],
            "passed": score >= 65,
        }
