"""Logging middleware."""

import logging
from fastapi import Request
from starlette.middleware.base import BaseHTTPMiddleware

logger = logging.getLogger(__name__)


class LoggingMiddleware(BaseHTTPMiddleware):
    """Request/response logging middleware."""
    
    async def dispatch(self, request: Request, call_next):
        # Skip health checks
        if request.url.path in ["/health", "/ready"]:
            return await call_next(request)
        
        # Log request
        logger.info(
            "%s %s from %s",
            request.method,
            request.url.path,
            request.client.host if request.client else "unknown",
        )
        
        response = await call_next(request)
        
        # Log response
        logger.info("%s %s - %s", request.method, request.url.path, response.status_code)
        
        return response
