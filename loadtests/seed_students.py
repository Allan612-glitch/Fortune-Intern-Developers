"""Create load-test student accounts in a LOCAL database only.

Usage (from the repository root, with DATABASE_URL pointing at a local database):
    python loadtests/seed_students.py 1000
"""
import sys
from pathlib import Path
from uuid import uuid4

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import insert
from sqlmodel import Session

from Backend.core.security import hash_password
from Backend.database import engine
from Database.models import user, user_profile

PASSWORD = "load-test-password"
CHUNK = 5000

if engine.url.host not in {"localhost", "127.0.0.1"}:
    raise SystemExit("Refusing to run: DATABASE_URL must point at localhost.")

count = int(sys.argv[1]) if len(sys.argv) > 1 else 1000
# One shared hash keeps seeding fast; every login still does a full Argon2 check.
shared_hash = hash_password(PASSWORD)
with Session(engine) as session:
    for start in range(1, count + 1, CHUNK):
        ids = [(uuid4(), number) for number in range(start, min(start + CHUNK, count + 1))]
        defaults = {key: value for key, value in user(name="x", email="x").model_dump().items() if key not in {"id", "name", "email", "password_hash"}}
        session.execute(insert(user), [
            {**defaults, "id": key, "name": f"Load Student {number}", "email": f"load-{number}@example.test", "password_hash": shared_hash}
            for key, number in ids
        ])
        blank = {key: value for key, value in user_profile(user_id=uuid4()).model_dump().items() if key not in {"id", "user_id", "university"}}
        session.execute(insert(user_profile), [
            {**blank, "id": uuid4(), "user_id": key, "university": "KNUST"} for key, _ in ids
        ])
    session.commit()
print(f"Created {count} students: load-1@example.test to load-{count}@example.test, password {PASSWORD}")
