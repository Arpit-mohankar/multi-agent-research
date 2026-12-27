"""Sign-in with Google. The page gets a signed token from Google, and we check that signature."""

import asyncio
from dataclasses import dataclass

from google.auth.exceptions import GoogleAuthError
from google.auth.transport.requests import Request
from google.oauth2 import id_token
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.tables import User, now


@dataclass(frozen=True)
class GoogleAccount:
    google_id: str
    email: str
    name: str


class NotSignedIn(Exception):
    pass


async def check_google_token(token: str, client_id: str) -> GoogleAccount:
    if not client_id:  # without it, a token made for any other site would be accepted
        raise NotSignedIn("Google sign-in is not set up.")
    try:
        claims = await asyncio.to_thread(id_token.verify_oauth2_token, token, Request(), client_id)
    except (ValueError, GoogleAuthError) as error:
        raise NotSignedIn("Google sign-in did not work. Please try again.") from error
    return GoogleAccount(claims["sub"], claims.get("email", ""), claims.get("name", ""))


async def save_user(session: AsyncSession, account: GoogleAccount) -> int:
    """One statement, so signing in twice at once can't make two users."""
    async with session.begin():
        result = await session.execute(
            insert(User)
            .values(
                google_id=account.google_id,
                email=account.email,
                name=account.name,
                created_at=now(),
            )
            .on_conflict_do_update(
                index_elements=["google_id"], set_={"email": account.email, "name": account.name}
            )
            .returning(User.id)
        )
        return result.scalar_one()
