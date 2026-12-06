"""
SuperScout Backend — Controlled Administrator Bootstrap CLI

Never hardcodes default admin credentials. Reads password securely from a
specified environment variable or interactive terminal prompt.

Usage:
  python -m app.services.auth.cli create-admin --email admin@example.com --name "Platform Admin" [--password-env ADMIN_BOOTSTRAP_PASSWORD]
"""
import argparse
from getpass import getpass
import os
import sys

from sqlalchemy import select

from app.core.security import hash_password, normalize_email, validate_password_strength
from app.db.session import SessionLocal
from app.models.auth import User
from app.models.enums import UserRole
from app.services.auth.audit_service import AuditService


def bootstrap_admin(email: str, full_name: str, password: str) -> None:
    norm_email = normalize_email(email)
    validate_password_strength(password)
    clean_name = full_name.strip()
    if len(clean_name) < 2:
        raise ValueError("Admin full name must be at least 2 characters.")

    with SessionLocal() as db:
        existing = db.scalar(select(User).where(User.email == norm_email))
        if existing:
            existing.full_name = clean_name
            existing.password_hash = hash_password(password)
            existing.role = UserRole.ADMIN
            existing.is_active = True
            existing.is_verified = True
            existing.token_version += 1
            existing.failed_login_attempts = 0
            existing.locked_until = None
            AuditService.record(
                db,
                action="admin.bootstrap.updated",
                outcome="success",
                actor_user=existing,
                target_type="User",
                target_id=existing.id,
                details={"email": norm_email},
            )
            db.commit()
            print(f"[Auth CLI] Updated existing account '{norm_email}' as active Administrator (ID {existing.id}).")
            return

        admin = User(
            full_name=clean_name,
            email=norm_email,
            password_hash=hash_password(password),
            role=UserRole.ADMIN,
            is_active=True,
            is_verified=True,
            token_version=1,
        )
        db.add(admin)
        db.flush()
        AuditService.record(
            db,
            action="admin.bootstrap.created",
            outcome="success",
            actor_user=admin,
            target_type="User",
            target_id=admin.id,
            details={"email": norm_email},
        )
        db.commit()
        print(f"[Auth CLI] Created Administrator account '{norm_email}' (ID {admin.id}).")


def main() -> None:
    parser = argparse.ArgumentParser(prog="superscout-auth", description="SuperScout Auth Bootstrap CLI")
    subparsers = parser.add_subparsers(dest="command", required=True)

    admin_p = subparsers.add_parser("create-admin", help="Bootstrap or promote an Administrator user")
    admin_p.add_argument("--email", required=True, help="Administrator email address")
    admin_p.add_argument("--name", required=True, help="Administrator display name")
    admin_p.add_argument(
        "--password-env",
        default=None,
        help="Optional environment variable holding the password (otherwise prompted interactively)",
    )

    args = parser.parse_args()
    if args.command == "create-admin":
        pw = os.environ.get(args.password_env, "") if args.password_env else getpass("Administrator Password: ")
        if not pw:
            print("Error: Empty password provided.", file=sys.stderr)
            sys.exit(1)
        try:
            bootstrap_admin(args.email, args.name, pw)
        except Exception as exc:
            print(f"Error: {exc}", file=sys.stderr)
            sys.exit(1)


if __name__ == "__main__":
    main()

