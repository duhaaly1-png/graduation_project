import getpass
from sqlalchemy import text
from database import engine
from argon2 import PasswordHasher

STUDENT_ID = "FCDS20260001"

password_hasher = PasswordHasher()

password = getpass.getpass(
    f"Enter a new password for {STUDENT_ID}: "
)

if len(password) < 12:
    raise ValueError("Password must contain at least 12 characters.")

password_hash = password_hasher.hash(password)

with engine.begin() as connection:

    student = connection.execute(
        text("""
            SELECT student_id
            FROM public.students
            WHERE student_id = :student_id
        """),
        {"student_id": STUDENT_ID}
    ).first()

    if student is None:
        raise ValueError("Student does not exist.")

    existing_account = connection.execute(
        text("""
            SELECT user_id
            FROM public.user_accounts
            WHERE user_id = :student_id
        """),
        {"student_id": STUDENT_ID}
    ).first()

    if existing_account is not None:
        raise ValueError("Student already has a login account.")

    connection.execute(
        text("""
            INSERT INTO public.user_accounts (
                user_id,
                role,
                password_hash,
                is_active
            )
            VALUES (
                :student_id,
                'student',
                :password_hash,
                TRUE
            )
        """),
        {
            "student_id": STUDENT_ID,
            "password_hash": password_hash
        }
    )

print(f"SUCCESS: Account created for {STUDENT_ID}")