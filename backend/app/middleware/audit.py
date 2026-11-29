"""Audit logging middleware for HTTP requests."""

import logging
import time
import uuid

from fastapi import Request, Response
from jwt import InvalidTokenError
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint

from app.core.security import decode_token
from app.db.session import SessionLocal
from app.models.audit import AuditLog

logger = logging.getLogger("cloudsentry.audit")

MUTATING_METHODS = {"POST", "PUT", "PATCH", "DELETE"}


class AuditLogMiddleware(BaseHTTPMiddleware):
    """Logs requests and persists mutating / privileged API actions to audit_logs."""

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        request_id = str(uuid.uuid4())
        start = time.perf_counter()

        user_id: uuid.UUID | None = None
        auth_header = request.headers.get("Authorization", "")
        if auth_header.lower().startswith("bearer "):
            token = auth_header.split(" ", 1)[1].strip()
            try:
                payload = decode_token(token)
                if payload.get("type") == "access" and payload.get("sub"):
                    user_id = uuid.UUID(str(payload["sub"]))
            except (InvalidTokenError, ValueError):
                user_id = None

        response = await call_next(request)
        duration_ms = round((time.perf_counter() - start) * 1000, 2)

        logger.info(
            "HTTP request processed",
            extra={
                "request_id": request_id,
                "user_id": str(user_id) if user_id else None,
                "method": request.method,
                "path": request.url.path,
                "status_code": response.status_code,
                "duration_ms": duration_ms,
            },
        )

        if request.method in MUTATING_METHODS and request.url.path.startswith("/api/"):
            db = SessionLocal()
            try:
                entry = AuditLog(
                    user_id=user_id,
                    action=f"{request.method} {request.url.path}",
                    method=request.method,
                    path=request.url.path,
                    status_code=response.status_code,
                    ip_address=request.client.host if request.client else None,
                    details={"request_id": request_id, "duration_ms": duration_ms},
                )
                db.add(entry)
                db.commit()
            except Exception:
                db.rollback()
                logger.exception("Failed to write audit log entry")
            finally:
                db.close()

        response.headers["X-Request-ID"] = request_id
        return response
