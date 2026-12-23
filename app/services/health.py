"""Health and dependency readiness checks."""

from __future__ import annotations

import logging

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

logger = logging.getLogger(__name__)


async def check_database_readiness(session: AsyncSession) -> bool:
    """Execute a lightweight probe query to confirm database connectivity."""
    try:
        await session.execute(text("SELECT 1"))
        return True
    except Exception:
        logger.warning("Database readiness check failed", exc_info=True)
        return False
