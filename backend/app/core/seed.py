from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import hash_password
from app.models.auth import Role, User

DEFAULT_ROLES = [
    ("ADMIN", "Full administrative access to restaurant, staff, inventory, and reports"),
    ("CASHIER", "Billing, order payments, and POS operations"),
    ("WAITER", "Mobile waiter application for table orders"),
]


def seed_initial_data(db: Session) -> None:
    """Ensure baseline roles and initial Admin user exist (idempotent)."""
    settings = get_settings()
    role_map: dict[str, Role] = {}

    for role_name, description in DEFAULT_ROLES:
        role = db.query(Role).filter(Role.name == role_name).first()
        if not role:
            role = Role(name=role_name, description=description, is_active=True)
            db.add(role)
            db.flush()
        role_map[role_name] = role

    admin_user = db.query(User).filter(User.username == settings.DEFAULT_ADMIN_USERNAME).first()
    if not admin_user:
        admin_user = User(
            username=settings.DEFAULT_ADMIN_USERNAME,
            password_hash=hash_password(settings.DEFAULT_ADMIN_PASSWORD),
            role_id=role_map["ADMIN"].id,
            is_active=True,
            token_version=1,
        )
        db.add(admin_user)

    db.commit()
