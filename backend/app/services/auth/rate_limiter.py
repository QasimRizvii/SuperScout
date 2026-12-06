"""
SuperScout Backend — Shared Database-Backed Rate Limiter

Stores sliding/fixed window buckets in PostgreSQL (`rate_limit_buckets`) so limits
remain effective across multiple worker processes or Render instances without Redis.
"""
from datetime import datetime, timedelta, timezone
from fastapi import Depends, HTTPException, Request, status
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import get_client_ip
from app.db.session import get_db
from app.models.auth import RateLimitBucket


def _ensure_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


def enforce_rate_limit(
    db: Session,
    *,
    bucket_key: str,
    max_requests: int,
    window_seconds: int,
) -> None:
    """Increment and check rate-limit bucket; raises HTTP 429 if limit exceeded."""
    settings = get_settings()
    if not settings.RATE_LIMIT_ENABLED:
        return

    now = datetime.now(timezone.utc)

    # Periodic cleanup of stale expired entries on same key or opportunistic check
    bind = db.get_bind()
    eng = getattr(bind, "engine", bind)
    is_memory_sqlite = (
        bind is not None
        and bind.dialect.name == "sqlite"
        and ":memory:" in str(getattr(eng, "url", ""))
    )

    def _apply_on_session(sess: Session) -> int:
        bucket = sess.scalar(select(RateLimitBucket).where(RateLimitBucket.key == bucket_key))
        if bucket is None or _ensure_utc(bucket.expires_at) <= now:
            if bucket is None:
                bucket = RateLimitBucket(
                    key=bucket_key,
                    count=1,
                    window_start=now,
                    expires_at=now + timedelta(seconds=window_seconds),
                )
                sess.add(bucket)
            else:
                bucket.count = 1
                bucket.window_start = now
                bucket.expires_at = now + timedelta(seconds=window_seconds)
            if not is_memory_sqlite:
                sess.commit()
            else:
                sess.flush()
            return 0

        bucket.count += 1
        retry_after = max(1, int((_ensure_utc(bucket.expires_at) - now).total_seconds()))
        if not is_memory_sqlite:
            sess.commit()
        else:
            sess.flush()

        if bucket.count > max_requests:
            return retry_after
        return 0

    if is_memory_sqlite:
        retry_after = _apply_on_session(db)
    else:
        # Use a short independent transaction on the same engine so counters survive
        # failed logins or downstream request rollbacks across workers.
        with Session(bind=eng) as rate_sess:
            # Prune old expired buckets opportunistically
            rate_sess.execute(
                delete(RateLimitBucket).where(RateLimitBucket.expires_at < now - timedelta(hours=1))
            )
            retry_after = _apply_on_session(rate_sess)

    if retry_after > 0:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Rate limit exceeded. Please wait before retrying.",
            headers={"Retry-After": str(retry_after)},
        )


def rate_limit(scope: str, max_requests: int, window_seconds: int = 60):
    """FastAPI dependency factory applying shared rate limits by client IP."""

    def _dependency(request: Request, db: Session = Depends(get_db)) -> None:
        client_ip = get_client_ip(request)
        enforce_rate_limit(
            db,
            bucket_key=f"{scope}:ip:{client_ip}",
            max_requests=max_requests,
            window_seconds=window_seconds,
        )

    return _dependency

