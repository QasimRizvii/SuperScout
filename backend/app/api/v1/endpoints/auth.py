"""
SuperScout Backend — Authentication API Endpoints
"""
from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import get_client_ip
from app.db.session import get_db
from app.models.auth import User
from app.schemas.auth import (
    AuthTokenResponse,
    BootstrapAdminRequest,
    BootstrapStatusResponse,
    ChangePasswordRequest,
    LoginRequest,
    RegisterRequest,
    UserResponse,
)
from app.services.auth.auth_service import AuthService, build_user_response
from app.services.auth.dependencies import get_current_user, get_optional_user
from app.services.auth.rate_limiter import rate_limit

router = APIRouter(prefix="/auth", tags=["Authentication"])


def _set_auth_cookies(response: Response, raw_refresh: str, raw_csrf: str) -> None:
    settings = get_settings()
    max_age = settings.REFRESH_TOKEN_EXPIRE_DAYS * 86400
    response.set_cookie(
        key=settings.COOKIE_NAME_REFRESH,
        value=raw_refresh,
        max_age=max_age,
        httponly=True,
        secure=settings.resolved_cookie_secure,
        samesite=settings.resolved_cookie_samesite,
        path="/api/v1/auth",
    )
    response.set_cookie(
        key=settings.COOKIE_NAME_CSRF,
        value=raw_csrf,
        max_age=max_age,
        httponly=False,
        secure=settings.resolved_cookie_secure,
        samesite=settings.resolved_cookie_samesite,
        path="/",
    )


def _clear_auth_cookies(response: Response) -> None:
    settings = get_settings()
    response.delete_cookie(
        key=settings.COOKIE_NAME_REFRESH,
        path="/api/v1/auth",
        secure=settings.resolved_cookie_secure,
        samesite=settings.resolved_cookie_samesite,
    )
    response.delete_cookie(
        key=settings.COOKIE_NAME_CSRF,
        path="/",
        secure=settings.resolved_cookie_secure,
        samesite=settings.resolved_cookie_samesite,
    )


@router.get("/bootstrap-status", response_model=BootstrapStatusResponse)
def get_bootstrap_status(db: Session = Depends(get_db)):
    """Return non-sensitive onboarding status (whether initial Admin setup is needed and public registration state)."""
    return AuthService.get_bootstrap_status(db)


@router.post(
    "/bootstrap-admin",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(rate_limit("auth_bootstrap_admin", max_requests=5, window_seconds=60))],
)
def bootstrap_initial_admin(
    req: BootstrapAdminRequest,
    request: Request,
    db: Session = Depends(get_db),
):
    """
    Create the very first Administrator account ONLY when zero Admins exist in the database
    and caller supplies the matching server-side ADMIN_BOOTSTRAP_SECRET.
    """
    return AuthService.bootstrap_initial_admin(db, req, ip_address=get_client_ip(request))


@router.post(
    "/register",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(rate_limit("auth_register", max_requests=5, window_seconds=60))],
)
def register(
    req: RegisterRequest,
    request: Request,
    db: Session = Depends(get_db),
):
    """Register a new least-privileged Read-only user account when ALLOW_PUBLIC_REGISTRATION is enabled."""
    if not get_settings().ALLOW_PUBLIC_REGISTRATION:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Public registration is disabled. Accounts must be created by an Administrator.",
        )
    return AuthService.register_user(db, req, ip_address=get_client_ip(request))


@router.post(
    "/login",
    response_model=AuthTokenResponse,
    dependencies=[Depends(rate_limit("auth_login", max_requests=5, window_seconds=60))],
)
def login(
    req: LoginRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
):
    """Authenticate user, issue short-lived Bearer access token & HttpOnly refresh cookie."""
    payload, raw_refresh, raw_csrf = AuthService.login_user(
        db,
        email=req.email,
        password=req.password,
        ip_address=get_client_ip(request),
        user_agent=request.headers.get("user-agent"),
    )
    _set_auth_cookies(response, raw_refresh, raw_csrf)
    return payload


@router.post(
    "/refresh",
    response_model=AuthTokenResponse,
    dependencies=[Depends(rate_limit("auth_refresh", max_requests=20, window_seconds=60))],
)
def refresh(
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
):
    """Rotate HttpOnly refresh session (requires CSRF double-submit header) and return fresh access token."""
    settings = get_settings()
    raw_refresh = request.cookies.get(settings.COOKIE_NAME_REFRESH)
    cookie_csrf = request.cookies.get(settings.COOKIE_NAME_CSRF)
    header_csrf = request.headers.get("x-csrf-token")
    payload, new_refresh, new_csrf = AuthService.refresh_session(
        db,
        raw_refresh_token=raw_refresh,
        cookie_csrf=cookie_csrf,
        header_csrf=header_csrf,
        ip_address=get_client_ip(request),
        user_agent=request.headers.get("user-agent"),
    )
    _set_auth_cookies(response, new_refresh, new_csrf)
    return payload


@router.post("/logout", status_code=status.HTTP_200_OK)
def logout(
    request: Request,
    response: Response,
    actor: User | None = Depends(get_optional_user),
    db: Session = Depends(get_db),
):
    """Invalidate active refresh/access session and clear auth cookies."""
    settings = get_settings()
    raw_refresh = request.cookies.get(settings.COOKIE_NAME_REFRESH)
    cookie_csrf = request.cookies.get(settings.COOKIE_NAME_CSRF)
    header_csrf = request.headers.get("x-csrf-token")
    session_uid = getattr(request.state, "session_uid", None)
    AuthService.logout_session(
        db,
        raw_refresh_token=raw_refresh,
        cookie_csrf=cookie_csrf,
        header_csrf=header_csrf,
        actor_user=actor,
        session_uid=session_uid,
        ip_address=get_client_ip(request),
    )
    _clear_auth_cookies(response)
    return {"message": "Logged out cleanly."}


@router.get("/me", response_model=UserResponse)
def get_me(current_user: User = Depends(get_current_user)):
    """Return authenticated user profile and effective RBAC permissions."""
    return build_user_response(current_user)


@router.post(
    "/change-password",
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(rate_limit("auth_change_password", max_requests=5, window_seconds=60))],
)
def change_password(
    req: ChangePasswordRequest,
    request: Request,
    response: Response,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Change authenticated user's password and revoke all active sessions."""
    AuthService.change_password(
        db,
        user=current_user,
        current_password=req.current_password,
        new_password=req.new_password,
        confirm_new_password=req.confirm_new_password,
        ip_address=get_client_ip(request),
    )
    _clear_auth_cookies(response)
    return {"message": "Password changed successfully. Please sign in again."}

