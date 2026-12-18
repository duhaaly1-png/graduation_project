from recommendations.recommender import SISCourseRecommender
from fastapi import FastAPI, HTTPException, Depends
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from pydantic import BaseModel
from argon2 import PasswordHasher
from argon2.exceptions import (
    VerifyMismatchError,
    VerificationError,
    InvalidHashError,
)

from auth import create_access_token, get_current_user
from database import engine, test_connection


app = FastAPI(title="UniMate API")

from announcements.routes import router as announcements_router
app.include_router(announcements_router)
from announcements.interaction_routes import router as announcement_interactions_router
app.include_router(announcement_interactions_router)

from academic_journey.routes import router as academic_journey_router
app.include_router(academic_journey_router)


# ==========================================
# HOME
# ==========================================

@app.get("/")
def home():
    return {
        "message": "Welcome to UniMate API"
    }


# ==========================================
# DATABASE HEALTH CHECK
# ==========================================

@app.get("/health")
def health():
    try:
        database_name = test_connection()

        return {
            "status": "connected",
            "database": database_name
        }

    except SQLAlchemyError:
        raise HTTPException(
            status_code=503,
            detail="Database connection failed"
        )


# ==========================================
# GET ALL STUDENTS (TEMPORARILY DISABLED)
# ==========================================

@app.get("/students")
def get_students(
    current_user: dict = Depends(get_current_user)
):
    raise HTTPException(
        status_code=403,
        detail="Student list access is not enabled"
    )


# ==========================================
# GET STUDENT BY ID (PROTECTED)
# ==========================================

@app.get("/students/{student_id}")
def get_student(
    student_id: str,
    current_user: dict = Depends(get_current_user)
):
    try:
        with engine.connect() as connection:

            # Check that the logged-in account
            # still exists, is active, and has
            # the same role as the token.
            account = connection.execute(
                text("""
                    SELECT role
                    FROM user_accounts
                    WHERE user_id = :user_id
                      AND is_active = TRUE
                """),
                {
                    "user_id": current_user["user_id"]
                }
            ).mappings().first()

            if (
                account is None
                or account["role"] != current_user["role"]
            ):
                raise HTTPException(
                    status_code=401,
                    detail="Account is inactive or invalid"
                )

            # Students can only view their own data.
            # Instructor and admin permissions
            # will be implemented later.
            if (
                current_user["role"] != "student"
                or current_user["user_id"] != student_id
            ):
                raise HTTPException(
                    status_code=403,
                    detail="Access denied"
                )

            # Retrieve the authorized student's data
            student = connection.execute(
                text("""
                    SELECT student_id,
                           full_name,
                           faculty,
                           department,
                           academic_year,
                           enrollment_year
                    FROM students
                    WHERE student_id = :student_id
                """),
                {
                    "student_id": student_id
                }
            ).mappings().first()

            if student is None:
                raise HTTPException(
                    status_code=404,
                    detail="Student not found"
                )

            return dict(student)

    except SQLAlchemyError:
        raise HTTPException(
            status_code=503,
            detail="Unable to retrieve student"
        )

# ==========================================
# STUDENT ACADEMIC SUMMARY (PROTECTED)
# ==========================================


@app.get("/students/{student_id}/academic-summary")
def get_academic_summary(
    student_id: str,
    current_user: dict = Depends(get_current_user)
):
    try:
        with engine.connect() as connection:

            # 1. Verify that the account is active and valid.
            account = connection.execute(
                text("""
                    SELECT role
                    FROM user_accounts
                    WHERE user_id = :user_id
                      AND is_active = TRUE
                """),
                {"user_id": current_user["user_id"]}
            ).mappings().first()

            if account is None or account["role"] != current_user["role"]:
                raise HTTPException(
                    status_code=401,
                    detail="Account is inactive or invalid"
                )

            # 2. Students may only access their own academic summary.
            if (
                current_user["role"] != "student"
                or current_user["user_id"] != student_id
            ):
                raise HTTPException(
                    status_code=403,
                    detail="Access denied"
                )

            # 3. Check that the student exists.
            student = connection.execute(
                text("""
                    SELECT student_id
                    FROM students
                    WHERE student_id = :student_id
                """),
                {"student_id": student_id}
            ).mappings().first()

            if student is None:
                raise HTTPException(
                    status_code=404,
                    detail="Student not found"
                )

            # 4. Count currently enrolled courses and credits.
            enrollment_summary = connection.execute(
                text("""
                    SELECT
                        COUNT(*) AS enrolled_courses,
                        COALESCE(
                            SUM(c.credit_hours), 0
                        ) AS enrolled_credits
                    FROM enrollments e
                    JOIN courses c
                        ON c.course_id = e.course_id
                    WHERE e.student_id = :student_id
                      AND e.status = 'Enrolled'
                """),
                {"student_id": student_id}
            ).mappings().one()

            # 5. Calculate an unverified GPA estimate.
            #
            # source_total_score contains imported recorded scores.
            # total_score may be NULL.
            #
            # This calculation does NOT establish an official GPA.
            provisional = connection.execute(
                text("""
                    SELECT
                        ROUND(
                            SUM(
                                gs.grade_points * c.credit_hours
                            ) / NULLIF(
                                SUM(c.credit_hours), 0
                            ),
                            2
                        ) AS provisional_gpa
                    FROM enrollments e
                    JOIN courses c
                        ON c.course_id = e.course_id
                    JOIN grades g
                        ON g.enrollment_id = e.enrollment_id
                    JOIN grading_scale gs
                        ON COALESCE(
                            g.source_total_score,
                            g.total_score
                        ) >= gs.min_percentage
                       AND (
                            COALESCE(
                                g.source_total_score,
                                g.total_score
                            ) < gs.max_percentage
                            OR (
                                gs.max_percentage = 100
                                AND COALESCE(
                                    g.source_total_score,
                                    g.total_score
                                ) = 100
                            )
                       )
                    WHERE e.student_id = :student_id
                      AND e.status = 'Enrolled'
                      AND COALESCE(
                          g.source_total_score,
                          g.total_score
                      ) IS NOT NULL
                """),
                {"student_id": student_id}
            ).scalar_one_or_none()

            # 6. Always return the complete academic summary.
            return {
                "student_id": student_id,
                "enrolled_courses": int(
                    enrollment_summary["enrolled_courses"]
                ),
                "enrolled_credits": int(
                    enrollment_summary["enrolled_credits"]
                ),
                "cumulative_gpa": None,
                "provisional_gpa": (
                    float(provisional)
                    if provisional is not None
                    else None
                ),
                "academic_standing": None
            }

    except SQLAlchemyError:
        raise HTTPException(
            status_code=503,
            detail="Unable to retrieve academic summary"
        )


# ==========================================
# STUDENT ACADEMIC HISTORY (JWT PROTECTED)
# ==========================================

@app.get("/students/{student_id}/academic-history")
def get_academic_history(
    student_id: str,
    current_user: dict = Depends(get_current_user),
):
    if (
        current_user["role"] != "student"
        or current_user["user_id"] != student_id
    ):
        raise HTTPException(
            status_code=403,
            detail="Access denied",
        )

    try:
        with engine.connect() as connection:
            account = connection.execute(
                text("""
                    SELECT role
                    FROM user_accounts
                    WHERE user_id = :user_id
                      AND is_active = TRUE
                """),
                {"user_id": current_user["user_id"]},
            ).mappings().first()

            if (
                account is None
                or account["role"] != current_user["role"]
            ):
                raise HTTPException(
                    status_code=401,
                    detail="Account is inactive or invalid",
                )

            student = connection.execute(
                text("""
                    SELECT student_id
                    FROM students
                    WHERE student_id = :student_id
                """),
                {"student_id": student_id},
            ).mappings().first()

            if student is None:
                raise HTTPException(
                    status_code=404,
                    detail="Student not found",
                )

            rows = connection.execute(
                text("""
                    SELECT
                        e.enrollment_id,
                        e.semester,
                        e.academic_year,
                        e.status,
                        c.course_id,
                        c.course_name,
                        c.credit_hours,
                        g.quizzes,
                        g.assignments,
                        g.midterm,
                        g.final_exam,
                        g.total_score,
                        g.source_total_score
                    FROM enrollments e
                    JOIN courses c
                        ON c.course_id = e.course_id
                    LEFT JOIN grades g
                        ON g.enrollment_id = e.enrollment_id
                    WHERE e.student_id = :student_id
                    ORDER BY
                        e.academic_year DESC,
                        e.semester,
                        c.course_name
                """),
                {"student_id": student_id},
            ).mappings().all()

            def number_or_none(value):
                return float(value) if value is not None else None

            history = []

            for row in rows:
                # Imported scores are not automatically
                # considered official final grades.
                score = (
                    row["source_total_score"]
                    if row["source_total_score"] is not None
                    else row["total_score"]
                )

                history.append({
                    "enrollment_id": row["enrollment_id"],
                    "course_id": row["course_id"],
                    "course_name": row["course_name"],
                    "credit_hours": row["credit_hours"],
                    "semester": row["semester"],
                    "academic_year": row["academic_year"],
                    "status": row["status"],
                    "grades": {
                        "quizzes": number_or_none(row["quizzes"]),
                        "assignments": number_or_none(row["assignments"]),
                        "midterm": number_or_none(row["midterm"]),
                        "final_exam": number_or_none(row["final_exam"]),
                        "recorded_total_score": number_or_none(score),
                        "is_official": False,
                    },
                })

            return {
                "student_id": student_id,
                "total_records": len(history),
                "courses": history,
                "note": (
                    "Recorded scores are unverified and must "
                    "not be interpreted as official final grades."
                ),
            }

    except SQLAlchemyError:
        raise HTTPException(
            status_code=503,
            detail="Unable to retrieve academic history",
        )


# ==========================================
# LOGIN REQUEST MODEL
# ==========================================

class LoginRequest(BaseModel):
    user_id: str
    password: str
    role: str


# ==========================================
# PASSWORD HASHER
# ==========================================

password_hasher = PasswordHasher()


# ==========================================
# LOGIN ENDPOINT
# ==========================================

@app.post("/login")
def login(request: LoginRequest):

    # Step 1: Validate the selected role
    if request.role not in (
        "student",
        "instructor",
        "admin"
    ):
        raise HTTPException(
            status_code=400,
            detail="Invalid role"
        )

    # Step 2: Find an active account
    try:
        with engine.connect() as connection:
            account = connection.execute(
                text("""
                    SELECT user_id,
                           role,
                           password_hash
                    FROM user_accounts
                    WHERE user_id = :user_id
                      AND role = :role
                      AND is_active = TRUE
                """),
                {
                    "user_id": request.user_id,
                    "role": request.role
                }
            ).mappings().first()

    except SQLAlchemyError:
        raise HTTPException(
            status_code=503,
            detail="Database unavailable"
        )

    # Step 3: Reject unknown or inactive accounts
    if account is None:
        raise HTTPException(
            status_code=401,
            detail="Invalid credentials"
        )

    # Step 4: Verify password using Argon2
    try:
        password_hasher.verify(
            account["password_hash"],
            request.password
        )

    except (
        VerifyMismatchError,
        VerificationError,
        InvalidHashError
    ):
        raise HTTPException(
            status_code=401,
            detail="Invalid credentials"
        )

    # Step 5: Generate signed JWT access token
    access_token = create_access_token(
        user_id=account["user_id"],
        role=account["role"]
    )

    # Step 6: Return successful login response
    return {
        "message": "Login successful",
        "access_token": access_token,
        "token_type": "bearer",
        "user_id": account["user_id"],
        "role": account["role"]
    }

# ==========================================
# GPA SIMULATOR (JWT PROTECTED, READ ONLY)
# ==========================================

class SimulatedCourse(BaseModel):
    course_id: str
    expected_grade: str


class GpaSimulationRequest(BaseModel):
    courses: list[SimulatedCourse]


@app.post("/students/{student_id}/simulate-gpa")
def simulate_gpa(
    student_id: str,
    request: GpaSimulationRequest,
    current_user: dict = Depends(get_current_user),
):
    # Only students may simulate their own academic record.
    if (
        current_user["role"] != "student"
        or current_user["user_id"] != student_id
    ):
        raise HTTPException(status_code=403, detail="Access denied")

    if not 1 <= len(request.courses) <= 12:
        raise HTTPException(
            status_code=422,
            detail="Select between 1 and 12 courses",
        )

    normalized = [
        (item.course_id.strip(), item.expected_grade.strip().upper())
        for item in request.courses
    ]
    ids = [course_id for course_id, _ in normalized]
    if any(not course_id or not grade for course_id, grade in normalized):
        raise HTTPException(status_code=422, detail="Course and grade are required")
    if len(set(ids)) != len(ids):
        raise HTTPException(status_code=422, detail="Duplicate courses are not allowed")

    try:
        with engine.connect() as connection:
            account = connection.execute(
                text("""
                    SELECT role FROM user_accounts
                    WHERE user_id = :user_id AND is_active = TRUE
                """),
                {"user_id": current_user["user_id"]},
            ).mappings().first()
            if account is None or account["role"] != current_user["role"]:
                raise HTTPException(
                    status_code=401, detail="Account is inactive or invalid"
                )

            student = connection.execute(
                text("SELECT student_id FROM students WHERE student_id = :id"),
                {"id": student_id},
            ).first()
            if student is None:
                raise HTTPException(status_code=404, detail="Student not found")

            grade_rows = connection.execute(
                text("SELECT letter_grade, grade_points FROM grading_scale")
            ).mappings().all()
            grade_points = {
                str(row["letter_grade"]).strip().upper(): float(row["grade_points"])
                for row in grade_rows
            }

            results = []
            weighted_points = 0.0
            total_credits = 0
            for course_id, grade in normalized:
                if grade not in grade_points:
                    raise HTTPException(
                        status_code=422,
                        detail=f"Invalid expected grade: {grade}",
                    )

                course = connection.execute(
                    text("""
                        SELECT course_id, course_name, credit_hours
                        FROM courses WHERE course_id = :course_id
                    """),
                    {"course_id": course_id},
                ).mappings().first()
                if course is None:
                    raise HTTPException(
                        status_code=422,
                        detail=f"Unknown course: {course_id}",
                    )
                credits = int(course["credit_hours"])
                if credits <= 0:
                    raise HTTPException(
                        status_code=422,
                        detail=f"Invalid credit hours for {course_id}",
                    )
                points = grade_points[grade]
                weighted_points += points * credits
                total_credits += credits
                results.append({
                    "course_id": course_id,
                    "course_name": course["course_name"],
                    "credit_hours": credits,
                    "expected_grade": grade,
                    "grade_points": points,
                })

            return {
                "student_id": student_id,
                "simulation_type": "semester",
                "simulated_gpa": round(weighted_points / total_credits, 2),
                "total_credits": total_credits,
                "courses": results,
                "saved_to_academic_record": False,
            }
    except SQLAlchemyError:
        raise HTTPException(
            status_code=503, detail="Unable to calculate GPA simulation"
        )


# ==========================================
# OFFICIAL ANU CURRICULUM (JWT PROTECTED)
# ==========================================

@app.get("/students/{student_id}/curriculum")
def get_student_curriculum(
    student_id: str,
    current_user: dict = Depends(get_current_user),
):
    if (
        current_user["role"] != "student"
        or current_user["user_id"] != student_id
    ):
        raise HTTPException(
            status_code=403,
            detail="Access denied"
        )

    try:
        with engine.connect() as connection:
            account = connection.execute(
                text("""
                    SELECT role
                    FROM user_accounts
                    WHERE user_id = :user_id
                      AND is_active = TRUE
                """),
                {"user_id": current_user["user_id"]}
            ).mappings().first()

            if account is None or account["role"] != "student":
                raise HTTPException(
                    status_code=401,
                    detail="Account is inactive or invalid"
                )

            student = connection.execute(
                text("""
                    SELECT department
                    FROM students
                    WHERE student_id = :student_id
                """),
                {"student_id": student_id}
            ).mappings().first()

            if student is None:
                raise HTTPException(
                    status_code=404,
                    detail="Student not found"
                )

            program_mapping = {
                "Cyber Security": "Cyber Security Program",
                "Data Science and AI":
                    "Data Science & Artificial Intelligence",
                "Intelligent Systems": "Intelligent Systems",
            }

            program = program_mapping.get(student["department"])

            if program is None:
                raise HTTPException(
                    status_code=404,
                    detail="No curriculum for this department"
                )

            rows = connection.execute(
                text("""
                    SELECT
                        c.course_code,
                        c.course_title,
                        c.credit_hours,
                        pc.course_type,
                        pc.is_required,
                        pc.prerequisites
                    FROM anu_program_courses pc
                    JOIN anu_courses c
                      ON c.course_code = pc.course_code
                    WHERE pc.program_name = :program
                    ORDER BY c.course_code
                """),
                {"program": program}
            ).mappings().all()

            return {
                "student_id": student_id,
                "program": program,
                "total_courses": len(rows),
                "courses": [
                    {
                        "course_code": row["course_code"],
                        "course_title": row["course_title"],
                        "credit_hours": float(row["credit_hours"]),
                        "course_type": row["course_type"],
                        "is_required": row["is_required"],
                        "prerequisites": row["prerequisites"],
                    }
                    for row in rows
                ],
            }

    except SQLAlchemyError:
        raise HTTPException(
            status_code=503,
            detail="Unable to retrieve curriculum"
        )


# ==========================================
# PREREQUISITE TREE (JWT PROTECTED)
# ==========================================

@app.get("/students/{student_id}/prerequisite-tree")
def get_prerequisite_tree(
    student_id: str,
    current_user: dict = Depends(get_current_user),
):
    # Students may only access their own tree.
    if (
        current_user["role"] != "student"
        or current_user["user_id"] != student_id
    ):
        raise HTTPException(
            status_code=403,
            detail="Access denied"
        )

    try:
        with engine.connect() as connection:

            account = connection.execute(
                text("""
                    SELECT role
                    FROM user_accounts
                    WHERE user_id = :user_id
                      AND is_active = TRUE
                """),
                {"user_id": current_user["user_id"]}
            ).mappings().first()

            if account is None or account["role"] != "student":
                raise HTTPException(
                    status_code=401,
                    detail="Account is inactive or invalid"
                )

            student = connection.execute(
                text("""
                    SELECT department
                    FROM students
                    WHERE student_id = :student_id
                """),
                {"student_id": student_id}
            ).mappings().first()

            if student is None:
                raise HTTPException(
                    status_code=404,
                    detail="Student not found"
                )

            program_mapping = {
                "Cyber Security": "Cyber Security Program",
                "Data Science and AI":
                    "Data Science & Artificial Intelligence",
                "Intelligent Systems": "Intelligent Systems",
            }

            program = program_mapping.get(
                student["department"]
            )

            if program is None:
                raise HTTPException(
                    status_code=404,
                    detail="No curriculum found"
                )

            # Retrieve official ANU curriculum.
            courses = connection.execute(
                text("""
                    SELECT
                        c.course_code,
                        c.course_title,
                        c.credit_hours,
                        pc.prerequisites
                    FROM anu_program_courses pc
                    JOIN anu_courses c
                      ON c.course_code = pc.course_code
                    WHERE pc.program_name = :program
                    ORDER BY c.course_code
                """),
                {"program": program}
            ).mappings().all()

            # Existing enrollments use legacy codes.
            # Convert them to official ANU codes.
            enrolled_rows = connection.execute(
                text("""
                    SELECT DISTINCT
                        COALESCE(
                            m.official_course_code,
                            e.course_id
                        ) AS course_code
                    FROM enrollments e
                    LEFT JOIN course_code_mapping m
                      ON m.old_course_code = e.course_id
                    WHERE e.student_id = :student_id
                      AND e.status = 'Enrolled'
                """),
                {"student_id": student_id}
            ).mappings().all()

            enrolled_set = {
                row["course_code"]
                for row in enrolled_rows
            }

            # Phase 1: no verified completed courses yet.
            completed_set = set()

            nodes = []
            edges = []

            curriculum_codes = {
                row["course_code"]
                for row in courses
            }

            for course in courses:
                code = course["course_code"]

                raw_prerequisites = (
                    course["prerequisites"] or ""
                ).strip()

                if raw_prerequisites.lower() in (
                    "", "none", "null", "n/a"
                ):
                    prerequisites = []
                else:
                    prerequisites = [
                        p.strip()
                        for p in raw_prerequisites.split(",")
                        if p.strip()
                    ]

                if code in completed_set:
                    status = "completed"
                elif code in enrolled_set:
                    status = "in_progress"
                elif all(
                    p in completed_set
                    for p in prerequisites
                ):
                    status = "eligible"
                else:
                    status = "locked"

                nodes.append({
                    "id": code,
                    "label": course["course_title"],
                    "credits": float(
                        course["credit_hours"]
                    ),
                    "prerequisites": prerequisites,
                    "status": status,
                })

                for prerequisite in prerequisites:
                    edges.append({
                        "from": prerequisite,
                        "to": code,
                        "fulfilled":
                            prerequisite in completed_set,
                        "in_curriculum":
                            prerequisite in curriculum_codes,
                    })

            return {
                "student_id": student_id,
                "program": program,
                "nodes": nodes,
                "edges": edges,
                "summary": {
                    "total_courses": len(nodes),
                    "completed": sum(
                        n["status"] == "completed"
                        for n in nodes
                    ),
                    "in_progress": sum(
                        n["status"] == "in_progress"
                        for n in nodes
                    ),
                    "eligible": sum(
                        n["status"] == "eligible"
                        for n in nodes
                    ),
                    "locked": sum(
                        n["status"] == "locked"
                        for n in nodes
                    ),
                },
            }

    except SQLAlchemyError:
        raise HTTPException(
            status_code=503,
            detail="Unable to retrieve prerequisite tree"
        )


# ==========================================
# GRADUATION PROGRESS (JWT PROTECTED)
# ==========================================

@app.get("/students/{student_id}/graduation-progress")
def get_graduation_progress(
    student_id: str,
    current_user: dict = Depends(get_current_user),
):
    # Students can only view their own progress.
    if (
        current_user["role"] != "student"
        or current_user["user_id"] != student_id
    ):
        raise HTTPException(
            status_code=403,
            detail="Access denied",
        )

    try:
        with engine.connect() as connection:

            # Verify the account is active.
            account = connection.execute(
                text("""
                    SELECT role
                    FROM user_accounts
                    WHERE user_id = :user_id
                      AND is_active = TRUE
                """),
                {"user_id": current_user["user_id"]},
            ).mappings().first()

            if (
                account is None
                or account["role"] != current_user["role"]
            ):
                raise HTTPException(
                    status_code=401,
                    detail="Account is inactive or invalid",
                )

            # Retrieve the student's department.
            student = connection.execute(
                text("""
                    SELECT department
                    FROM students
                    WHERE student_id = :student_id
                """),
                {"student_id": student_id},
            ).mappings().first()

            if student is None:
                raise HTTPException(
                    status_code=404,
                    detail="Student not found",
                )

            # Match the existing curriculum mapping.
            program_mapping = {
                "Cyber Security": "Cyber Security Program",
                "Data Science and AI":
                    "Data Science & Artificial Intelligence",
                "Intelligent Systems": "Intelligent Systems",
            }

            program = program_mapping.get(
                student["department"]
            )

            if program is None:
                raise HTTPException(
                    status_code=404,
                    detail="No curriculum for this department",
                )

            # Calculate curriculum core requirements.
            curriculum = connection.execute(
                text("""
                    SELECT
                        COUNT(*) FILTER (
                            WHERE pc.is_required = TRUE
                        ) AS required_core_courses,

                        COALESCE(
                            SUM(c.credit_hours) FILTER (
                                WHERE pc.is_required = TRUE
                            ),
                            0
                        ) AS required_core_credits,

                        COUNT(*) FILTER (
                            WHERE pc.is_required = FALSE
                        ) AS available_elective_courses,

                        COALESCE(
                            SUM(c.credit_hours) FILTER (
                                WHERE pc.is_required = FALSE
                            ),
                            0
                        ) AS available_elective_credits

                    FROM anu_program_courses pc
                    JOIN anu_courses c
                      ON c.course_code = pc.course_code
                    WHERE pc.program_name = :program
                """),
                {"program": program},
            ).mappings().one()

            if curriculum["required_core_courses"] == 0:
                raise HTTPException(
                    status_code=404,
                    detail="No required core curriculum found",
                )

            # Calculate enrolled credits from the
            # existing enrollment records.
            enrolled = connection.execute(
                text("""
                    SELECT
                        COUNT(*) AS enrolled_courses,
                        COALESCE(
                            SUM(c.credit_hours), 0
                        ) AS enrolled_credits
                    FROM enrollments e
                    JOIN courses c
                      ON c.course_id = e.course_id
                    WHERE e.student_id = :student_id
                      AND e.status = 'Enrolled'
                """),
                {"student_id": student_id},
            ).mappings().one()

            # No verified completion records have
            # been established in the current data.
            # Do not infer completion from imported scores.
            return {
                "student_id": student_id,
                "program": program,
                "required_core_courses": int(
                    curriculum["required_core_courses"]
                ),
                "required_core_credits": float(
                    curriculum["required_core_credits"]
                ),
                "available_elective_courses": int(
                    curriculum["available_elective_courses"]
                ),
                "available_elective_credits": float(
                    curriculum["available_elective_credits"]
                ),
                "required_elective_credits": None,
                "official_total_required_credits": None,
                "enrolled_courses": int(
                    enrolled["enrolled_courses"]
                ),
                "enrolled_credits": float(
                    enrolled["enrolled_credits"]
                ),
                "verified_completed_credits": None,
                "graduation_percentage": None,
                "remaining_credits": None,
                "completion_verification_status":
                    "not_available",
                "note": (
                    "Core requirements are calculated from "
                    "the imported curriculum. Elective graduation "
                    "requirements are not yet confirmed. "
                    "No verified completed credits are available. "
                    "Enrolled courses and unverified scores "
                    "are not counted as completed."
                ),
            }

    except SQLAlchemyError:
        raise HTTPException(
            status_code=503,
            detail="Unable to retrieve graduation progress",
        )


@app.get("/students/{student_id}/enrolled-courses")
def get_enrolled_courses(
    student_id: str,
    current_user: dict = Depends(get_current_user)
):
    try:
        with engine.connect() as connection:

            # Verify active account
            account = connection.execute(
                text("""
                    SELECT role
                    FROM user_accounts
                    WHERE user_id = :user_id
                      AND is_active = TRUE
                """),
                {"user_id": current_user["user_id"]}
            ).mappings().first()

            if account is None or account["role"] != current_user["role"]:
                raise HTTPException(
                    status_code=401,
                    detail="Account is inactive or invalid"
                )

            # Students can access only their own courses
            if (
                current_user["role"] != "student"
                or current_user["user_id"] != student_id
            ):
                raise HTTPException(
                    status_code=403,
                    detail="Access denied"
                )

            # Verify student exists
            student = connection.execute(
                text("""
                    SELECT student_id
                    FROM students
                    WHERE student_id = :student_id
                """),
                {"student_id": student_id}
            ).mappings().first()

            if student is None:
                raise HTTPException(
                    status_code=404,
                    detail="Student not found"
                )

            # Retrieve real enrolled courses
            courses = connection.execute(
                text("""
                    SELECT
                        c.course_id,
                        c.course_name,
                        c.credit_hours
                    FROM enrollments e
                    JOIN courses c
                        ON c.course_id = e.course_id
                    WHERE e.student_id = :student_id
                      AND e.status = 'Enrolled'
                    ORDER BY c.course_name
                """),
                {"student_id": student_id}
            ).mappings().all()

            return [
                {
                    "course_id": course["course_id"],
                    "course_name": course["course_name"],
                    "credit_hours": course["credit_hours"]
                }
                for course in courses
            ]

    except SQLAlchemyError:
        raise HTTPException(
            status_code=503,
            detail="Unable to retrieve enrolled courses"
        )



@app.get("/students/{student_id}/recommendations")
def get_course_recommendations(
    student_id: str,
    top_n: int = 6,
    current_user: dict = Depends(get_current_user)
):
    if top_n < 1 or top_n > 20:
        raise HTTPException(
            status_code=400,
            detail="top_n must be between 1 and 20"
        )

    try:
        with engine.connect() as connection:

            # Verify active account
            account = connection.execute(
                text("""
                    SELECT role
                    FROM user_accounts
                    WHERE user_id = :user_id
                      AND is_active = TRUE
                """),
                {"user_id": current_user["user_id"]}
            ).mappings().first()

            if account is None or account["role"] != current_user["role"]:
                raise HTTPException(
                    status_code=401,
                    detail="Account is inactive or invalid"
                )

            # Students can only access their own recommendations
            if (
                current_user["role"] != "student"
                or current_user["user_id"] != student_id
            ):
                raise HTTPException(
                    status_code=403,
                    detail="Access denied"
                )

            # Generate course recommendations
            recommender = SISCourseRecommender()

            return recommender.recommend(
                connection=connection,
                student_id=student_id,
                top_n=top_n
            )

    except LookupError as exc:
        raise HTTPException(
            status_code=404,
            detail=str(exc)
        )

    except ValueError as exc:
        raise HTTPException(
            status_code=422,
            detail=str(exc)
        )

    except SQLAlchemyError:
        raise HTTPException(
            status_code=503,
            detail="Unable to generate course recommendations"
        )


# ============================================================
# SMART TIMETABLE FEATURE
# ============================================================

from smart_timetable.routes import router as smart_timetable_router

app.include_router(smart_timetable_router)


# ============================================================
# ACADEMIC ANALYTICS FEATURE
# ============================================================

from academic_analytics.analytics_routes import router as analytics_router

app.include_router(analytics_router)


# ==========================================
# AUTHENTICATED AI CHATBOT
# ==========================================
from chatbot_integration.chatbot_routes import router as chatbot_router

app.include_router(chatbot_router)

# ==========================================
# STUDENT RESULTS API
# ==========================================

from results.student_results_routes import router as student_results_router

app.include_router(student_results_router)

# ==========================================
# STUDENT NOTIFICATION CENTER
# ==========================================

from notifications.student_notifications_routes import router as student_notifications_router

app.include_router(student_notifications_router)


# UniMate incremental lecture upload
from lecture_routes import router as instructor_lecture_router
app.include_router(instructor_lecture_router)


# UniMate read-only student materials
from materials_routes import router as student_materials_router
app.include_router(student_materials_router)
