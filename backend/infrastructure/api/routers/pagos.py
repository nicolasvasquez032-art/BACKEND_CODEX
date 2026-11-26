import hashlib
import hmac
from datetime import UTC, datetime
from decimal import Decimal
from uuid import UUID

import mercadopago
from mercadopago.config import RequestOptions
from fastapi import APIRouter, Depends, HTTPException, Request
from loguru import logger
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.concurrency import run_in_threadpool

from infrastructure.adapters.persistence.database import get_session
from infrastructure.adapters.persistence.user_repository import SqlAlchemyUserRepository
from infrastructure.api.dependencies import require_role
from domain.entities.user import User, UserRole
from infrastructure.config import settings

router = APIRouter(prefix="/pagos", tags=["pagos"])
PRO_PRICE = Decimal("49.00")
PRO_CURRENCY = "USD"


def verify_mp_signature(
    x_signature: str | None,
    x_request_id: str | None,
    data_id: str | None,
    secret: str,
) -> bool:
    """Valida la firma criptográfica HMAC-SHA256 del webhook de Mercado Pago (OWASP Top 10 - Integridad)."""
    if not secret:
        return True
    if not x_signature or not data_id:
        return False

    try:
        parts: dict[str, str] = {}
        for item in x_signature.split(","):
            if "=" in item:
                k, v = item.strip().split("=", 1)
                parts[k] = v
        ts = parts.get("ts")
        v1 = parts.get("v1")
        if not ts or not v1:
            return False

        manifest = f"id:{data_id};request-id:{x_request_id or ''};ts:{ts};"
        expected = hmac.new(secret.encode(), manifest.encode(), hashlib.sha256).hexdigest()
        return hmac.compare_digest(v1, expected)
    except Exception as e:
        logger.error(f"Error verificando firma de webhook MP: {e}")
        return False


def _get_mp_sdk() -> mercadopago.SDK:
    """Devuelve el SDK de Mercado Pago configurado con el token de entorno.

    Lanza un error claro si MP_ACCESS_TOKEN no está configurado,
    en lugar de usar un valor hardcodeado inseguro.
    """
    if not settings.mp_access_token:
        raise HTTPException(
            status_code=503,
            detail="El servicio de pagos no está configurado. Contacta al administrador.",
        )
    return mercadopago.SDK(settings.mp_access_token, request_options=RequestOptions(connection_timeout=8.0))


class PlanProRequest(BaseModel):
    empresa_id: str
    email: str


@router.get("/pro")
async def consultar_estado_pro(
    current_user: User = Depends(require_role(UserRole.COMPANY)),
) -> dict[str, bool | datetime | None]:
    return {
        "is_premium": current_user.is_premium,
        "premium_expires_at": current_user.premium_expires_at,
    }


@router.post("/crear-preferencia-pro")
async def crear_preferencia_pro(
    request: PlanProRequest,
    current_user: User = Depends(require_role(UserRole.COMPANY)),
):
    """Crea una preferencia de pago en Mercado Pago para la suscripción PRO.

    Retorna el init_point (URL) a la que el Frontend redirigirá al usuario.
    """
    if settings.environment.lower() == "production" and not settings.mp_webhook_secret:
        raise HTTPException(status_code=503, detail="Firma de pagos sin configurar")
    sdk = _get_mp_sdk()

    # Garantizar que la empresa solo pueda generar preferencias para su propia cuenta
    empresa_id = str(current_user.id) if current_user else request.empresa_id
    payer_email = (current_user.email if current_user else request.email) or request.email

    base_url = settings.mp_back_url_base.rstrip("/")
    preference_data = {
        "items": [
            {
                "title": "Suscripción TalentMatch PRO (1 mes)",
                "quantity": 1,
                "unit_price": float(PRO_PRICE),
                "currency_id": PRO_CURRENCY,
            }
        ],
        "payer": {
            "email": payer_email,
        },
        "back_urls": {
            "success": f"{base_url}/pagos/success",
            "failure": f"{base_url}/pagos/failure",
            "pending": f"{base_url}/pagos/pending",
        },
        "auto_return": "approved",
        "external_reference": empresa_id,  # Identificador de la empresa que paga
    }

    try:
        preference_response = await run_in_threadpool(sdk.preference().create, preference_data)
        preference = preference_response["response"]

        return {
            "id": preference["id"],
            "init_point": preference["init_point"],  # URL de pago para redirigir
        }
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=500, detail=f"Error al crear la preferencia de pago: {e!s}"
        )


@router.post("/webhook")
async def mercadopago_webhook(
    request: Request,
    db: AsyncSession = Depends(get_session),
):
    """Activa PRO tras verificar el pago y confirmar la transacción local."""
    try:
        data = await request.json()
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Notificación inválida") from exc

    if not isinstance(data, dict):
        raise HTTPException(status_code=400, detail="Notificación inválida")
    if data.get("action") != "payment.created" and data.get("type") != "payment":
        return {"status": "ignored"}

    payload = data.get("data")
    body_id = payload.get("id") if isinstance(payload, dict) else None
    query_id = request.query_params.get("data.id")
    payment_id = str(query_id or body_id or "")
    if not payment_id or len(payment_id) > 128 or (query_id and body_id and query_id != str(body_id)):
        raise HTTPException(status_code=400, detail="Identificador de pago inválido")

    secret = settings.mp_webhook_secret
    if not secret and settings.environment.lower() == "production":
        raise HTTPException(status_code=503, detail="Firma de pagos sin configurar")
    if not verify_mp_signature(
        request.headers.get("x-signature"),
        request.headers.get("x-request-id"),
        payment_id,
        secret,
    ):
        return {"status": "ignored", "reason": "invalid_signature"}

    sdk = _get_mp_sdk()
    try:
        payment_info = await run_in_threadpool(sdk.payment().get, payment_id)
        payment = payment_info.get("response")
        if payment_info.get("status") != 200 or not isinstance(payment, dict) or not payment.get("status"):
            raise ValueError("Mercado Pago no devolvió el pago consultado")
    except Exception as exc:
        logger.warning("No se pudo consultar el pago {}: {}", payment_id, type(exc).__name__)
        raise HTTPException(status_code=503, detail="No se pudo verificar el pago") from exc

    if (
        payment["status"] != "approved"
        or payment.get("currency_id") != PRO_CURRENCY
        or payment.get("transaction_amount") != float(PRO_PRICE)
    ):
        return {"status": "ignored"}

    try:
        company_id = UUID(payment["external_reference"])
        approved_at = datetime.fromisoformat(payment["date_approved"])
        if approved_at.tzinfo is None:
            raise ValueError("El pago no tiene zona horaria")
    except (KeyError, TypeError, ValueError) as exc:
        raise HTTPException(status_code=422, detail="El pago no contiene datos válidos de la suscripción") from exc

    try:
        await SqlAlchemyUserRepository(db).record_pro_payment(
            company_id, payment_id, approved_at.astimezone(UTC)
        )
        await db.commit()
    except Exception as exc:
        await db.rollback()
        logger.error("No se pudo registrar el pago {}: {}", payment_id, type(exc).__name__)
        raise HTTPException(status_code=503, detail="No se pudo registrar el pago") from exc

    return {"status": "ok"}
