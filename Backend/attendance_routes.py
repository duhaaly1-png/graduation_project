from fastapi import APIRouter, Depends, HTTPException
from auth import get_current_user
from attendance_database import get_attendance_connection
from database import engine
from sqlalchemy import text
from pydantic import BaseModel
from datetime import date
from typing import Literal


def get_attendance_instructor_id(current_user: dict) -> str:
    if current_user["role"] != "instructor":
        raise HTTPException(
            status_code=403,
            detail="Only professors can access attendance"
        )

    try:
        with engine.connect() as conn:
            instructor_id = conn.execute(
                text("""
                    SELECT a.instructor_id
                    FROM public.announcement_instructor_accounts a
                    JOIN smart_timetable.instructors i
                        ON i.instructor_id = a.instructor_id
                    WHERE a.user_id = :user_id
                      AND a.is_enabled = TRUE
                      AND LOWER(i.role) = 'professor'
                """),
                {"user_id": current_user["user_id"]}
            ).scalar_one_or_none()

    except Exception as e:
        print("Instructor mapping error:", str(e))
        raise HTTPException(
            status_code=500,
            detail="Could not verify professor attendance access"
        )

    if not instructor_id:
        raise HTTPException(
            status_code=403,
            detail="Attendance access is only available to enabled professors"
        )

    return instructor_id

class AttendanceEntry(BaseModel):
    student_id: str
    status: Literal["Present", "Absent"]


class AttendanceSubmission(BaseModel):
    course_site_id: int
    section_id: str
    session_date: date
    attendance: list[AttendanceEntry]

router = APIRouter(
    prefix="/attendance",
    tags=["Attendance"]
)


@router.get("/instructors/me/courses")
def get_instructor_courses(
    current_user: dict = Depends(get_current_user)
):
    instructor_id = get_attendance_instructor_id(current_user)



    try:
        with get_attendance_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT
                        c.course_site_id,
                        c.course_code,
                        c.course_title,
                        c.section_id,
                        COUNT(DISTINCT c.student_id) AS students_count
                    FROM attendance_courses c
                    INNER JOIN instructor_section_assignments a
                        ON a.section_id = c.section_id
                        AND a.instructor_id = c.instructor_id
                    WHERE a.instructor_id = %s
                    GROUP BY
                        c.course_site_id,
                        c.course_code,
                        c.course_title,
                        c.section_id
                    ORDER BY
                        c.course_code,
                        c.section_id
                    """,
                    (instructor_id,)
                )

                courses = cur.fetchall()

        return [
            {
                "course_site_id": row[0],
                "course_code": row[1],
                "course_title": row[2],
                "section_id": row[3],
                "students_count": row[4]
            }
            for row in courses
        ]

    except Exception as e:
        print("Attendance courses error:", str(e))
        raise HTTPException(
            status_code=500,
            detail="Could not retrieve instructor courses"
        )

@router.get("/instructors/me/sections/{section_id}/students")
def get_section_students(
    section_id: str,
    course_site_id: int,
    current_user: dict = Depends(get_current_user)
):
    instructor_id = get_attendance_instructor_id(current_user)

    try:
        with get_attendance_connection() as conn:
            with conn.cursor() as cur:

                # Verify that this section belongs to the instructor
                cur.execute("""
                    SELECT 1
                    FROM instructor_section_assignments
                    WHERE instructor_id = %s
                      AND section_id = %s
                      AND course_site_id = %s
                """, (
                    instructor_id,
                    section_id,
                    course_site_id
                ))

                if cur.fetchone() is None:
                    raise HTTPException(
                        status_code=403,
                        detail="This section is not assigned to you"
                    )

                # Retrieve enrolled students
                cur.execute("""
                    SELECT
                        c.student_id,
                        s.student_name
                    FROM attendance_courses c
                    INNER JOIN attendance_students s
                        ON s.student_id = c.student_id
                    WHERE c.section_id = %s
                      AND c.course_site_id = %s
                    ORDER BY s.student_name
                """, (section_id, course_site_id))

                students = cur.fetchall()

        return {
            "section_id": section_id,
            "students_count": len(students),
            "students": [
                {
                    "student_id": row[0],
                    "student_name": row[1]
                }
                for row in students
            ]
        }

    except HTTPException:
        raise

    except Exception as e:
        print("Section students error:", str(e))
        raise HTTPException(
            status_code=500,
            detail="Could not retrieve section students"
        )

@router.post("/instructors/me/attendance")
def mark_attendance(
    submission: AttendanceSubmission,
    current_user: dict = Depends(get_current_user)
):
    instructor_id = get_attendance_instructor_id(current_user)

    if not submission.attendance:
        raise HTTPException(
            status_code=400,
            detail="Attendance list cannot be empty"
        )

    student_ids = [
        entry.student_id for entry in submission.attendance
    ]

    if len(student_ids) != len(set(student_ids)):
        raise HTTPException(
            status_code=400,
            detail="Duplicate student IDs in attendance list"
        )

    try:
        with get_attendance_connection() as conn:
            with conn.cursor() as cur:

                # Verify instructor assignment
                cur.execute("""
                    SELECT 1
                    FROM instructor_section_assignments
                    WHERE instructor_id = %s
                      AND section_id = %s
                      AND course_site_id = %s
                """, (
                    instructor_id,
                    submission.section_id,
                    submission.course_site_id
                ))

                if cur.fetchone() is None:
                    raise HTTPException(
                        status_code=403,
                        detail="This section is not assigned to you"
                    )

                # Verify that all students belong to this section
                cur.execute("""
                    SELECT student_id
                    FROM attendance_courses
                    WHERE section_id = %s
                      AND course_site_id = %s
                      AND student_id = ANY(%s)
                """, (
                    submission.section_id,
                    submission.course_site_id,
                    student_ids
                ))

                enrolled_students = {
                    row[0] for row in cur.fetchall()
                }

                invalid_students = set(student_ids) - enrolled_students

                if invalid_students:
                    raise HTTPException(
                        status_code=400,
                        detail={
                            "message": "Some students are not enrolled in this section",
                            "student_ids": sorted(invalid_students)
                        }
                    )

                # Insert attendance or update an existing record
                cur.executemany("""
                    INSERT INTO attendance_records (
                        course_site_id,
                        student_id,
                        instructor_id,
                        session_date,
                        status
                    )
                    VALUES (%s, %s, %s, %s, %s)
                    ON CONFLICT (
                        course_site_id,
                        student_id,
                        session_date
                    )
                    DO UPDATE SET
                        instructor_id = EXCLUDED.instructor_id,
                        status = EXCLUDED.status
                """, [
                    (
                        submission.course_site_id,
                        entry.student_id,
                        instructor_id,
                        submission.session_date,
                        entry.status
                    )
                    for entry in submission.attendance
                ])

        return {
            "message": "Attendance saved successfully",
            "section_id": submission.section_id,
            "session_date": submission.session_date,
            "students_processed": len(student_ids)
        }

    except HTTPException:
        raise

    except Exception as e:
        print("Mark attendance error:", str(e))
        raise HTTPException(
            status_code=500,
            detail="Could not save attendance"
        )


@router.get("/students/me/history")
def get_student_attendance_history(
    current_user: dict = Depends(get_current_user)
):
    if current_user["role"] != "student":
        raise HTTPException(
            status_code=403,
            detail="Only students can access this endpoint"
        )

    try:
        with get_attendance_connection() as conn:
            with conn.cursor() as cur:

                cur.execute("""
                    SELECT DISTINCT
                        ar.attendance_id,
                        ar.course_site_id,
                        c.course_code,
                        c.course_title,
                        c.section_id,
                        ar.session_date,
                        ar.status
                    FROM attendance_records ar
                    INNER JOIN attendance_courses c
                        ON c.course_site_id = ar.course_site_id
                        AND c.student_id = ar.student_id
                    WHERE ar.student_id = %s
                    ORDER BY ar.session_date DESC, c.course_code
                """, (current_user["user_id"],))

                records = cur.fetchall()

        # Calculate overall attendance
        total_sessions = len(records)

        present_sessions = sum(
            1 for row in records if row[6] == "Present"
        )

        absent_sessions = sum(
            1 for row in records if row[6] == "Absent"
        )

        overall_percentage = (
            round((present_sessions / total_sessions) * 100, 2)
            if total_sessions > 0 else 0
        )

        # Calculate attendance for each course
        course_stats = {}

        for row in records:
            course_site_id = row[1]

            if course_site_id not in course_stats:
                course_stats[course_site_id] = {
                    "course_site_id": course_site_id,
                    "course_code": row[2],
                    "course_title": row[3],
                    "total_sessions": 0,
                    "present_sessions": 0,
                    "absent_sessions": 0
                }

            stats = course_stats[course_site_id]
            stats["total_sessions"] += 1

            if row[6] == "Present":
                stats["present_sessions"] += 1
            elif row[6] == "Absent":
                stats["absent_sessions"] += 1

        # Add percentage to each course
        course_summary = []

        for stats in course_stats.values():
            stats["attendance_percentage"] = round(
                stats["present_sessions"]
                / stats["total_sessions"] * 100,
                2
            )

            course_summary.append(stats)

        return {
            "student_id": current_user["user_id"],
            "overall_attendance": {
                "total_sessions": total_sessions,
                "present_sessions": present_sessions,
                "absent_sessions": absent_sessions,
                "attendance_percentage": overall_percentage
            },
            "course_summary": course_summary,
            "attendance_history": [
                {
                    "attendance_id": row[0],
                    "course_site_id": row[1],
                    "course_code": row[2],
                    "course_title": row[3],
                    "section_id": row[4],
                    "session_date": row[5],
                    "status": row[6]
                }
                for row in records
            ]
        }

    except Exception as e:
        print("Student attendance history error:", str(e))
        raise HTTPException(
            status_code=500,
            detail="Could not retrieve attendance history"
        )

@router.get("/instructors/me/sections/{section_id}/attendance")
def get_section_attendance(
    section_id: str,
    course_site_id: int,
    session_date: date,
    current_user: dict = Depends(get_current_user)
):
    # Only instructors can access this endpoint
    instructor_id = get_attendance_instructor_id(current_user)

    conn = get_attendance_connection()

    try:
        with conn.cursor() as cur:

            # Verify that this section belongs to the instructor
            cur.execute(
                """
                SELECT 1
                FROM instructor_section_assignments
                WHERE instructor_id = %s
                  AND section_id = %s
                  AND course_site_id = %s
                """,
                (instructor_id, section_id, course_site_id)
            )

            if not cur.fetchone():
                raise HTTPException(
                    status_code=403,
                    detail="You are not assigned to this section"
                )

            # Get all students and their attendance status
            cur.execute(
                """
                SELECT
                    s.student_id,
                    s.student_name,
                    ar.status
                FROM attendance_courses c
                JOIN attendance_students s
                    ON s.student_id = c.student_id
                LEFT JOIN attendance_records ar
                    ON ar.student_id = c.student_id
                    AND ar.course_site_id = c.course_site_id
                    AND ar.session_date = %s
                WHERE c.section_id = %s
                  AND c.course_site_id = %s
                ORDER BY s.student_name
                """,
                (session_date, section_id, course_site_id)
            )

            rows = cur.fetchall()

            students = [
                {
                    "student_id": row[0],
                    "student_name": row[1],
                    "status": row[2] if row[2] else "Not Recorded"
                }
                for row in rows
            ]

            return {
                "section_id": section_id,
                "course_site_id": course_site_id,
                "session_date": session_date,
                "total_students": len(students),
                "attendance": students
            }

    finally:
        conn.close()
