from fastapi import APIRouter, HTTPException, status

from app.auth import create_access_token
from app.config import settings
from app.schemas import LoginRequest, TokenResponse

router = APIRouter(tags=["Авторизация"])


@router.post("/login", response_model=TokenResponse, summary="Выдать JWT по верным учётным данным")
def login(request: LoginRequest) -> TokenResponse:
    if request.username != settings.admin_username or request.password != settings.admin_password:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Неверный логин или пароль",
        )
    token = create_access_token(request.username)
    return TokenResponse(
        access_token=token,
        expires_in=settings.jwt_expire_minutes * 60,
        username=request.username,
    )
