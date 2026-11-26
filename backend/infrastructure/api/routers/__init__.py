from infrastructure.api.routers.admin import router as admin_router
from infrastructure.api.routers.auth import router as auth_router
from infrastructure.api.routers.health import router as health_router
from infrastructure.api.routers.notificaciones import router as notificaciones_router
from infrastructure.api.routers.postulaciones import router as postulaciones_router
from infrastructure.api.routers.profiles import router as profiles_router
from infrastructure.api.routers.recomendaciones import router as recomendaciones_router
from infrastructure.api.routers.vacantes import router as vacantes_router
from infrastructure.api.routers.pagos import router as pagos_router
from infrastructure.api.routers.chat import router as chat_router
from infrastructure.api.routers.interview_simulator import router as interview_simulator_router

__all__ = [
    "admin_router",
    "auth_router",
    "chat_router",
    "health_router",
    "interview_simulator_router",
    "notificaciones_router",
    "pagos_router",
    "postulaciones_router",
    "profiles_router",
    "recomendaciones_router",
    "vacantes_router",
]
