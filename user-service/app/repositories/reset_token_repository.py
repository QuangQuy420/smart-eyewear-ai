"""Access to `password_reset_tokens`. Never commits; services own the transaction."""
import uuid
from datetime import datetime

from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload

from app.db.models import PasswordResetToken


class ResetTokenRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def replace_for_user(
        self, user_id: uuid.UUID, *, token_hash: str, expires_at: datetime
    ) -> None:
        """Stores a new token; the older ones of this user stop working."""
        await self._session.execute(
            delete(PasswordResetToken).where(PasswordResetToken.user_id == user_id)
        )
        self._session.add(
            PasswordResetToken(user_id=user_id, token_hash=token_hash, expires_at=expires_at)
        )

    async def get(self, token_hash: str) -> PasswordResetToken | None:
        """The token with its user."""
        return await self._session.scalar(
            select(PasswordResetToken)
            .where(PasswordResetToken.token_hash == token_hash)
            .options(joinedload(PasswordResetToken.user))
        )

    async def mark_used(self, token_id: uuid.UUID, now: datetime) -> bool:
        """One conditional UPDATE, so that two requests with the same token cannot both win."""
        result = await self._session.execute(
            update(PasswordResetToken)
            .where(
                PasswordResetToken.id == token_id,
                PasswordResetToken.used_at.is_(None),
                PasswordResetToken.expires_at > now,
            )
            .values(used_at=now)
            .execution_options(synchronize_session=False)
        )
        return result.rowcount == 1
