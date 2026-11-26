
from getpass import getpass

from argon2 import PasswordHasher
from sqlalchemy import text

from database import engine

password_hasher = PasswordHasher()

student_id = "2305002"

password = getpass("Enter a test password for Sara Ali: ")
confirm_password = getpass("Confirm password: ")

if not password:
    raise ValueError("Password cannot be empty.")

if password != confirm_password:
    raise ValueError("Passwords do not match.")

password_hash = password_hasher.hash(password)

with engine.begin() as connection:
    student = connection.execute(
        text("""
            SELECT student_id
            FROM students
            WHERE student_id = :student_id
        """),
        {"student_id": student_id},
    ).first()

    if student is None:
        raise ValueError("Student does not exist.")

    connection.execute(
        text("""
            INSERT INTO user_accounts
                (user_id, role, password_hash)
            VALUES
                (:user_id, :role, :password_hash)
            ON CONFLICT (user_id)
            DO UPDATE SET
                password_hash = EXCLUDED.password_hash,
                role = EXCLUDED.role
        """),
        {
            "user_id": student_id,
            "role": "student",
            "password_hash": password_hash,
        },
    )

print("Sara Ali's test account was created successfully.")
