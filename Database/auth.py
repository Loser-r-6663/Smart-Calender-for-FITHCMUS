import os
from dataclasses import dataclass
from typing import Any

import requests
from dotenv import load_dotenv

from ScrapingServer.Standardization.User import User
from Database.Repository.user_repository import UserRepository

load_dotenv()
SUPABASE_URL = os.getenv("SUPABASE_URL")
SUPABASE_PUBLIC_KEY = os.getenv("SUPABASE_PUBLIC_KEY")
AUTH_URL = f"{SUPABASE_URL}/auth/v1"


@dataclass(frozen=True)
class AuthResult:
    access_token: str
    user: User
    refresh_token: str

    def __iter__(self):
        yield self.access_token
        yield self.user


def _load_user(auth_data: dict[str, Any], access_token: str) -> User:
    auth_user = auth_data["user"]
    auth_user["username"] = auth_user.get("email")
    user = UserRepository.row_to_user(auth_user)
    maybe_user = UserRepository(access_token=access_token).get_user(user.id)
    return maybe_user or user


def email_check(username: str) -> str:
    """Check if the username is a valid email."""
    if "@" in username:
        return username
    raise ValueError("Username must be a valid email address. Please provide a valid email.")


def sign_up(username: str, password: str):
    """Create a new user. Returns { id, email, ... }."""
    response = requests.post(
        f"{AUTH_URL}/signup",
        headers={
            "apikey": SUPABASE_PUBLIC_KEY,
            "Content-Type": "application/json",
        },
        json={
            "email": email_check(username),
            "password": password,
        },
        timeout=30,
    )
    UserRepository._raise(response)
    result = sign_in(username, password)
    access_token, user = result
    
    database = UserRepository(access_token=access_token)
    database.save_user(user)
    return result


def sign_in(username: str, password: str):
    """Sign in an existing user. Returns { access_token, user: { id, email, ... } }."""
    response = requests.post(
        f"{AUTH_URL}/token?grant_type=password",
        headers={
            "apikey": SUPABASE_PUBLIC_KEY,
            "Content-Type": "application/json",
        },
        json={
            "email": email_check(username),
            "password": password,
        },
        timeout=30,
    )
    UserRepository._raise(response)
    auth_data = response.json()
    
    access_token: str = auth_data["access_token"]
    refresh_token: str = auth_data["refresh_token"]
    user = _load_user(auth_data, access_token)
    return AuthResult(access_token, user, refresh_token)


def refresh_session(refresh_token: str) -> AuthResult:
    response = requests.post(
        f"{AUTH_URL}/token?grant_type=refresh_token",
        headers={
            "apikey": SUPABASE_PUBLIC_KEY,
            "Content-Type": "application/json",
        },
        json={"refresh_token": refresh_token},
        timeout=30,
    )
    UserRepository._raise(response)
    auth_data = response.json()
    access_token: str = auth_data["access_token"]
    rotated_refresh_token: str = auth_data["refresh_token"]
    user = _load_user(auth_data, access_token)
    return AuthResult(access_token, user, rotated_refresh_token)


def sign_out(access_token: str):
    requests.post(
        f"{AUTH_URL}/logout",
        headers={
            "apikey": SUPABASE_PUBLIC_KEY,
            "Authorization": f"Bearer {access_token}",
        },
        timeout=30,
    )
