from app.auth.models import SessionLocal, User
from app.auth.security import hash_password

db = SessionLocal()

users = [
    ("Care Manager", "manager@test.com", "manager123", "manager"),
    ("Registered Nurse", "nurse@test.com", "nurse123", "nurse"),
    ("Caregiver", "caregiver@test.com", "care123", "caregiver"),
]

for name, email, pwd, role in users:
    if not db.query(User).filter(User.email == email).first():
        db.add(User(name=name, email=email, password_hash=hash_password(pwd), role=role))

db.commit()
db.close()
print("Seeded users")