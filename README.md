# TalentMatch Backend

Backend for TalentMatch, implemented with FastAPI, PostgreSQL + pgvector, and a separate ML service.

## Architecture

Both services follow Hexagonal / Clean Architecture:

- `domain`: pure business entities and rules.
- `application`: use cases and ports.
- `infrastructure`: FastAPI routers, persistence adapters, configuration, and external clients.

The domain and application layers must not import FastAPI, SQLAlchemy, pgvector, sentence-transformers, or HTTP clients.

## Services

- `backend`: transactional API for auth, profiles, jobs, applications, notifications, and admin metrics.
- `ml_service`: internal API for embeddings and recommendations.

## Local Development

```bash
docker compose up -d --wait postgres
docker compose run --build --rm --no-deps backend alembic upgrade head
docker compose up --build
```

Backend API:

- `http://localhost:8000/docs`

ML service:

- `http://localhost:8001/docs`

Para habilitar cobros PRO en producción, configura `MP_ACCESS_TOKEN` y
`MP_WEBHOOK_SECRET` en el entorno del backend y registra `/pagos/webhook` en
Mercado Pago. Los pagos nuevos activan un mes calendario. El acceso PRO
preexistente se conserva cuando no hay un historial de pagos con vencimiento.

## Flujo de Trabajo (Git Flow)

Este proyecto utiliza una estrategia de 3 ramas para asegurar la calidad del código:
- `desarrollo`: Rama donde se integran las nuevas funcionalidades y correcciones.
- `pre-produccion`: Rama de pruebas (staging) antes de los lanzamientos.
- `produccion`: Rama principal (equivalente a main) que contiene el código estable desplegado.

## CI/CD y Despliegue en AWS EC2

El pipeline en `.github/workflows/deploy.yml` ejecuta pruebas en `desarrollo` y `main`. En `main` publica imágenes Docker y despliega en EC2 mediante SSH. La instancia ejecuta `talentmatch.service` (puerto 8000) y `talentmatch-ml.service` (puerto 8001) con systemd, desde `~/BACKEND_CODEX` y `~/venv`.

El despliegue verifica un respaldo de PostgreSQL, aplica las migraciones y reinicia los servicios modificados. Si falla la comprobación de salud después del cambio de código, restaura la revisión anterior de los servicios.

## Respaldos Automáticos de Base de Datos

En el directorio `scripts/` se incluyen herramientas automatizadas de mantenimiento:
- **`backup_db.sh`**: Ejecuta `pg_dump` con compresión `.sql.gz`, rotación automática de respaldos (por defecto 7 días) y soporte opcional de subida a **AWS S3**.
- **`restore_db.sh`**: Permite restaurar de forma segura un respaldo previo.
- **Respaldo previo al despliegue:** Se guarda en `~/backups` del servidor EC2 antes de aplicar migraciones.
