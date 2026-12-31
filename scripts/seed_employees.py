from getpass import getpass
from secrets import token_urlsafe

from faker import Faker
from sqlalchemy import select

from backend.core.config import settings
from backend.core.passwords import hash_password
from backend.db.database import SessionLocal
from backend.db.models import Department, Employee

DEPARTMENTS = ("IT", "HR", "Finance", "Operations")

DEMO_LOGINS = {
    "it01@example.com",
    "hr02@example.com",
    "finance03@example.com",
}


def seed_employees() -> None:

    if settings.app_env != "development":
        raise RuntimeError("Only allowed in development")

    fake = Faker("es_ES")
    fake.seed_instance(42)

    created = 0

    with SessionLocal.begin() as db:

        # Retrieve existing employee emails
        existing = set(db.scalars(select(Employee.email)))

        for name in DEPARTMENTS:

            # Retrieve or create department
            department = db.scalar(
                select(Department).where(
                    Department.name == name
                )
            )

            if department is None:

                department = Department(name=name)

                db.add(department)
                db.flush()

            # Generate 50 employees per department
            for number in range(1, 51):

                email = f"{name.lower()}{number:02d}@example.com"

                full_name = fake.name()

                if email in existing:
                    continue

                role = "employee"

                if name == "IT" and number == 1:
                    role = "admin"

                elif number == 2:
                    role = "support"

                # Generate employee password
                password = token_urlsafe(32)

                if email in DEMO_LOGINS:

                    password = getpass(
                        f"Set password for {email} ({role}): "
                    )

                    if len(password) < 15:
                        raise ValueError(
                            "Use at least 15 characters"
                        )
                    
                db.add(
                    Employee(
                        full_name=full_name,
                        email=email,
                        department_id=department.id,
                        role=role,
                        password_hash=hash_password(password),
                    )
                )

                created += 1

    print(f"Employees created: {created}")


if __name__ == "__main__":
    seed_employees()