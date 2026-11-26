
"""
Read-only PostgreSQL repository for UniMate Smart Timetable.
"""

from contextlib import contextmanager

from sqlalchemy import text

from database import engine


class StudentNotFoundError(LookupError):
    """Student does not exist in UniMate."""


class SchedulingProfileNotFoundError(LookupError):
    """Student has no imported scheduling profile."""


class TimetableNotFoundError(LookupError):
    """No published timetable is available."""


@contextmanager
def read_only_connection():
    """
    Use the existing UniMate database engine.

    All queries within this transaction see a consistent
    database snapshot and cannot modify database records.
    """
    with engine.connect() as connection:
        with connection.begin():
            connection.execute(
                text(
                    "SET TRANSACTION ISOLATION LEVEL "
                    "REPEATABLE READ, READ ONLY"
                )
            )
            yield connection


def get_student_profile(connection, student_id):
    """
    Retrieve academic information and scheduling metadata.
    """
    query = text("""
        SELECT
            s.student_id,
            s.full_name,
            s.faculty,
            s.department,
            s.academic_year,
            sp.department_id,
            sp.year_level,
            sp.home_group_number,
            sp.home_lab_subgroup

        FROM public.students s

        LEFT JOIN smart_timetable.student_profiles sp
            ON s.student_id = sp.student_id

        WHERE s.student_id = :student_id
    """)

    row = connection.execute(
        query,
        {"student_id": student_id}
    ).mappings().first()

    if row is None:
        raise StudentNotFoundError(
            f"Student {student_id} was not found."
        )

    profile = dict(row)

    if profile["department_id"] is None:
        raise SchedulingProfileNotFoundError(
            f"No scheduling profile for student {student_id}."
        )

    return profile


def get_published_timetable(connection):
    """
    Retrieve the latest published timetable.
    """
    query = text("""
        SELECT
            timetable_id,
            academic_year,
            semester,
            status,
            published_at,
            solver_status,
            objective_score,
            wall_time_ms,
            constraint_audit_passed

        FROM smart_timetable.published_timetables

        WHERE status = 'Published'

        ORDER BY
            published_at DESC NULLS LAST,
            timetable_id DESC

        LIMIT 1
    """)

    row = connection.execute(
        query
    ).mappings().first()

    if row is None:
        raise TimetableNotFoundError(
            "No published timetable is available."
        )

    return dict(row)


def get_current_enrolled_courses(
     
    connection,
    student_id,
    academic_year,
    semester
    
):
    """
    Retrieve UniMate's actual enrolled courses.

    Only verified legacy course mappings are used.
    """
    query = text("""
        SELECT DISTINCT
            COALESCE(
                m.official_course_code,
                e.course_id
            ) AS course_id,

            c.course_name,
            c.credit_hours,
            c.academic_year AS course_year,
            e.semester,
            e.academic_year

        FROM public.enrollments e

        LEFT JOIN public.course_code_mapping m
            ON e.course_id = m.old_course_code
            AND m.mapping_status = 'Verified'

        LEFT JOIN public.courses c
            ON c.course_id = COALESCE(
                m.official_course_code,
                e.course_id
            )

        WHERE e.student_id = :student_id
  AND e.status = 'Enrolled'
  AND REPLACE(TRIM(e.academic_year), '-', '/') =
      REPLACE(TRIM(:academic_year), '-', '/')
  AND e.semester = :semester

        ORDER BY course_id
    """)

    rows = connection.execute(
        query,
        {
            "student_id": student_id,
            "academic_year": academic_year,
            "semester": semester
        }
    ).mappings().all()

    return [dict(row) for row in rows]


def get_current_registrations(
    connection,
    student_id,
    timetable_id
):
    """
    Retrieve imported section assignments associated
    with the selected published timetable.
    """
    query = text("""
        SELECT
            cr.registration_id,
            cr.student_id,
            cr.section_id,
            cr.status,

            cs.course_id,
            c.course_name,
            c.credit_hours,

            cs.group_number,
            cs.lab_subgroup,
            cs.lecture_group_key,
            cs.dept_scope,
            cs.max_capacity,
            cs.enrolled_count

        FROM smart_timetable.course_registrations cr

        JOIN smart_timetable.course_sections cs
            ON cr.section_id = cs.section_id

        JOIN public.courses c
            ON cs.course_id = c.course_id

        WHERE cr.student_id = :student_id
          AND cr.status = 'Registered'

          AND EXISTS (
              SELECT 1
              FROM smart_timetable.timetable_sessions ts
              WHERE ts.section_id = cr.section_id
                AND ts.timetable_id = :timetable_id
          )

        ORDER BY
            cs.course_id,
            cr.section_id
    """)

    rows = connection.execute(
        query,
        {
            "student_id": student_id,
            "timetable_id": timetable_id
        }
    ).mappings().all()

    return [dict(row) for row in rows]


def compare_course_assignments(
    enrolled_courses,
    registrations
):
    """
    Compare academic enrollments against imported
    timetable assignments without changing either.
    """
    enrolled_ids = {
        course["course_id"]
        for course in enrolled_courses
    }

    registered_ids = {
        registration["course_id"]
        for registration in registrations
    }

    registration_counts = {}

    for registration in registrations:
        course_id = registration["course_id"]

        registration_counts[course_id] = (
            registration_counts.get(course_id, 0) + 1
        )

    duplicate_courses = sorted(
        course_id
        for course_id, count in registration_counts.items()
        if count > 1
    )

    missing_courses = sorted(
        enrolled_ids - registered_ids
    )

    extra_courses = sorted(
        registered_ids - enrolled_ids
    )

    return {
        "academic_course_count": len(enrolled_ids),
        "timetable_course_count": len(registered_ids),
        "matching_courses": sorted(
            enrolled_ids & registered_ids
        ),
        "missing_from_timetable": missing_courses,
        "extra_in_timetable": extra_courses,
        "duplicate_course_registrations": duplicate_courses,
        "has_discrepancies": bool(
            missing_courses
            or extra_courses
            or duplicate_courses
        )

        
    }


def get_personal_timetable_sessions(
    connection,
    student_id,
    timetable_id
):
    """
    Retrieve lecture and lab sessions for a student's
    imported timetable registrations.

    This function does not modify registrations.
    """
    query = text("""
        SELECT DISTINCT
            ts.session_id,
            ts.timetable_id,
            ts.section_id,
            ts.session_type,
            ts.lecture_group_key,
            ts.lab_subgroup,

            cs.course_id,
            cs.group_number,
            cs.dept_scope,
            cs.max_capacity,
            cs.enrolled_count,

            c.course_name,
            c.credit_hours,

            cm.has_lab,

            ts.slot_id,
            sl.day_of_week,
            sl.period,
            sl.start_time,
            sl.end_time,

            ts.room_id,
            r.building,
            r.room_number,
            r.room_type,
            r.capacity AS room_capacity,

            ts.instructor_id,
            i.instructor_name,
            i.role AS instructor_role

        FROM smart_timetable.course_registrations cr

        JOIN smart_timetable.course_sections cs
            ON cr.section_id = cs.section_id

        JOIN smart_timetable.timetable_sessions ts
            ON cs.section_id = ts.section_id

        JOIN public.courses c
            ON cs.course_id = c.course_id

        JOIN smart_timetable.course_metadata cm
            ON cs.course_id = cm.course_id

        JOIN smart_timetable.time_slots sl
            ON ts.slot_id = sl.slot_id

        JOIN smart_timetable.classrooms r
            ON ts.room_id = r.room_id

        LEFT JOIN smart_timetable.instructors i
            ON ts.instructor_id = i.instructor_id

        WHERE cr.student_id = :student_id
          AND cr.status = 'Registered'
          AND ts.timetable_id = :timetable_id
    """)

    rows = connection.execute(
        query,
        {
            "student_id": student_id,
            "timetable_id": timetable_id
        }
    ).mappings().all()

    sessions = [dict(row) for row in rows]

    day_order = {
        "Sunday": 0,
        "Monday": 1,
        "Tuesday": 2,
        "Wednesday": 3,
        "Thursday": 4
    }

    sessions.sort(
        key=lambda session: (
            day_order.get(session["day_of_week"], 99),
            session["period"],
            session["course_id"],
            session["session_type"]
        )
    )

    return sessions


def get_available_sections(
    connection,
    student_id,
    timetable_id,
    course_ids
):
    """
    Retrieve eligible candidate sections and their sessions.

    Existing valid seats can be retained.
    Classroom occupancy includes shared physical lectures.

    This function is read-only.
    """
    from sqlalchemy import bindparam

    course_ids = sorted(set(course_ids))

    if not course_ids:
        return []

    profile = get_student_profile(
        connection,
        student_id
    )

    department_id = profile["department_id"]

    registrations = get_current_registrations(
        connection,
        student_id,
        timetable_id
    )

    held_sections = {
        row["section_id"]
        for row in registrations
    }

    query = text("""
        WITH activity_sessions AS (
            SELECT
                ts.session_id,
                ts.section_id,
                ts.session_type,
                ts.room_id,
                ts.slot_id,
                ts.instructor_id,
                ts.lecture_group_key,
                ts.lab_subgroup,

                cs.course_id,
                cs.enrolled_count,

                CASE
                    WHEN ts.session_type = 'Lecture'
                     AND NULLIF(
                         TRIM(ts.lecture_group_key), ''
                     ) IS NOT NULL
                    THEN 'LEC:' || ts.lecture_group_key
                    ELSE 'SESSION:' || ts.session_id
                END AS activity_key

            FROM smart_timetable.timetable_sessions ts

            JOIN smart_timetable.course_sections cs
                ON ts.section_id = cs.section_id

            WHERE ts.timetable_id = :timetable_id
        ),

        activity_sections AS (
            SELECT DISTINCT
                activity_key,
                course_id,
                session_type,
                room_id,
                slot_id,
                section_id,
                enrolled_count

            FROM activity_sessions
        ),

        room_load AS (
            SELECT
                activity_key,
                course_id,
                session_type,
                room_id,
                slot_id,

                SUM(enrolled_count)
                    AS room_occupied_seats,

                BOOL_OR(
                    EXISTS (
                        SELECT 1
                        FROM smart_timetable.course_registrations cr
                        WHERE cr.section_id =
                            activity_sections.section_id
                          AND cr.student_id = :student_id
                          AND cr.status = 'Registered'
                    )
                ) AS student_already_in_activity

            FROM activity_sections

            GROUP BY
                activity_key,
                course_id,
                session_type,
                room_id,
                slot_id
        )

        SELECT
            cs.section_id,
            cs.course_id,
            cs.group_number,
            cs.lab_subgroup AS section_lab_subgroup,
            cs.dept_scope,
            cs.max_capacity,
            cs.enrolled_count,

            c.course_name,
            c.credit_hours,

            cm.department_id AS course_department_id,
            cm.year_level AS course_year,
            cm.has_lab,

            a.session_id,
            a.session_type,
            a.activity_key,
            a.lecture_group_key,
            a.lab_subgroup,
            a.slot_id,

            sl.day_of_week,
            sl.period,
            sl.start_time,
            sl.end_time,

            a.room_id,
            r.building,
            r.room_number,
            r.room_type,
            r.capacity AS room_capacity,

            rl.room_occupied_seats,
            rl.student_already_in_activity,

            a.instructor_id,
            i.instructor_name,
            i.role AS instructor_role

        FROM smart_timetable.course_sections cs

        JOIN public.courses c
            ON cs.course_id = c.course_id

        JOIN smart_timetable.course_metadata cm
            ON cs.course_id = cm.course_id

        JOIN activity_sessions a
            ON cs.section_id = a.section_id

        JOIN smart_timetable.time_slots sl
            ON a.slot_id = sl.slot_id

        JOIN smart_timetable.classrooms r
            ON a.room_id = r.room_id

        JOIN room_load rl
            ON a.activity_key = rl.activity_key
            AND a.course_id = rl.course_id
            AND a.session_type = rl.session_type
            AND a.room_id = rl.room_id
            AND a.slot_id = rl.slot_id

        LEFT JOIN smart_timetable.instructors i
            ON a.instructor_id = i.instructor_id

        WHERE cs.course_id IN :course_ids

          AND cs.dept_scope IN (
              'SHARED', :department_id
          )

          AND (
              (
                  cm.department_id = '11'
                  OR cs.course_id LIKE '417%'
                  OR UPPER(cs.course_id) LIKE '%SIM%'
              ) = (:department_id = '11')
          )

        ORDER BY
            cs.course_id,
            cs.section_id,
            sl.period,
            a.session_type
    """).bindparams(
        bindparam("course_ids", expanding=True)
    )

    rows = connection.execute(
        query,
        {
            "student_id": student_id,
            "timetable_id": timetable_id,
            "department_id": department_id,
            "course_ids": course_ids
        }
    ).mappings().all()

    sections = {}

    for row in rows:

        session = dict(row)
        section_id = session["section_id"]

        if section_id not in sections:

            sections[section_id] = {
                "section_id": section_id,
                "course_id": session["course_id"],
                "course_name": session["course_name"],
                "credit_hours": session["credit_hours"],
                "course_year": session["course_year"],
                "has_lab": session["has_lab"],
                "group_number": session["group_number"],
                "lab_subgroup": session[
                    "section_lab_subgroup"
                ],
                "dept_scope": session["dept_scope"],
                "max_capacity": session["max_capacity"],
                "enrolled_count": session["enrolled_count"],
                "available_seats": (
                    session["max_capacity"]
                    - session["enrolled_count"]
                ),
                "is_current_section": (
                    section_id in held_sections
                ),
                "sessions": []
            }

        session["room_available_seats"] = (
            session["room_capacity"]
            - session["room_occupied_seats"]
        )

        sections[section_id]["sessions"].append(
            session
        )

    available_sections = []

    day_order = {
        "Sunday": 0,
        "Monday": 1,
        "Tuesday": 2,
        "Wednesday": 3,
        "Thursday": 4
    }

    for section in sections.values():

        # Reject invalid section capacity.
        if section["max_capacity"] <= 0:
            continue

        if section["enrolled_count"] < 0:
            continue

        # A retained section needs no additional seat.
        additional_section_seat = (
            0 if section["is_current_section"] else 1
        )

        if (
            section["enrolled_count"]
            + additional_section_seat
            > section["max_capacity"]
        ):
            continue

        sessions = section["sessions"]

        lectures = [
            s for s in sessions
            if s["session_type"] == "Lecture"
        ]

        labs = [
            s for s in sessions
            if s["session_type"] == "Lab"
        ]

        # Validate required session completeness.
        if section["has_lab"] not in (0, 1):
            continue

        if len(lectures) != 1:
            continue

        if len(labs) != section["has_lab"]:
            continue

        if len(sessions) != len(lectures) + len(labs):
            continue

        # Reject internal section time-slot conflicts.
        slot_ids = [
            s["slot_id"] for s in sessions
        ]

        if len(slot_ids) != len(set(slot_ids)):
            continue

        valid = True

        for session in sessions:

            # Validate time-slot metadata.
            if (
                session["day_of_week"] not in day_order
                or session["period"] not in (1, 2, 3, 4)
            ):
                valid = False
                break

            # Validate classroom type.
            expected_room_type = (
                "Lecture Hall"
                if session["session_type"] == "Lecture"
                else "Computer Lab"
            )

            if session["room_type"] != expected_room_type:
                valid = False
                break

            if not session["instructor_name"]:
                valid = False
                break

            if (
                session["room_capacity"] <= 0
                or session["room_occupied_seats"] < 0
            ):
                valid = False
                break

            # Switching between sections sharing the same
            # physical lecture does not add another seat.
            additional_room_seat = (
                0
                if session["student_already_in_activity"]
                else 1
            )

            if (
                session["room_occupied_seats"]
                + additional_room_seat
                > session["room_capacity"]
            ):
                valid = False
                break

        if not valid:
            continue

        sessions.sort(
            key=lambda s: (
                day_order[s["day_of_week"]],
                s["period"],
                s["session_type"]
            )
        )

        available_sections.append(section)

    return available_sections


def get_group_timetable_filters(
    connection,
    timetable_id
):
    """
    Retrieve available department, year, group
    and subgroup combinations from the published
    timetable.

    This function is read-only.
    """

    department_names = {
        "8": "Cyber Security",
        "9": "Intelligent Systems",
        "10": "Data Science and AI",
        "11": "Software Industry and Multimedia"
    }

    query = text("""
        SELECT DISTINCT
            pc.department_id,
            pc.year_level,
            cs.group_number,
            cs.lab_subgroup

        FROM smart_timetable.program_courses pc

        JOIN smart_timetable.course_sections cs
            ON pc.course_id = cs.course_id

        JOIN smart_timetable.course_metadata cm
            ON cs.course_id = cm.course_id

        JOIN smart_timetable.timetable_sessions ts
            ON cs.section_id = ts.section_id

        WHERE ts.timetable_id = :timetable_id

          AND cs.dept_scope IN (
              'SHARED', pc.department_id
          )

          AND (
              (
                  cm.department_id = '11'
                  OR cs.course_id LIKE '417%'
                  OR UPPER(cs.course_id) LIKE '%SIM%'
              ) = (pc.department_id = '11')
          )

        ORDER BY
            pc.department_id,
            pc.year_level,
            cs.group_number,
            cs.lab_subgroup
    """)

    rows = connection.execute(
        query,
        {
            "timetable_id": timetable_id
        }
    ).mappings().all()

    departments = {}

    for row in rows:

        department_id = row["department_id"]
        year_level = row["year_level"]
        group_number = row["group_number"]
        subgroup = row["lab_subgroup"]

        if department_id not in departments:

            departments[department_id] = {
                "department_id": department_id,
                "department_name": department_names.get(
                    department_id,
                    department_id
                ),
                "years": {}
            }

        years = departments[department_id]["years"]

        if year_level not in years:

            years[year_level] = {
                "year_level": year_level,
                "groups": {}
            }

        groups = years[year_level]["groups"]

        if group_number not in groups:

            groups[group_number] = {
                "group_number": group_number,
                "subgroups": {"All"}
            }

        if subgroup in ("A", "B"):

            groups[group_number]["subgroups"].add(
                subgroup
            )

    result = []

    for department_id in sorted(
        departments,
        key=int
    ):

        department = departments[department_id]

        year_list = []

        for year_level in sorted(
            department["years"]
        ):

            year = department["years"][year_level]

            group_list = []

            for group_number in sorted(
                year["groups"]
            ):

                group = year["groups"][group_number]

                group_list.append({
                    "group_number": group_number,
                    "subgroups": [
                        subgroup
                        for subgroup in ("All", "A", "B")
                        if subgroup in group["subgroups"]
                    ]
                })

            year_list.append({
                "year_level": year_level,
                "groups": group_list
            })

        result.append({
            "department_id": department_id,
            "department_name": department[
                "department_name"
            ],
            "years": year_list
        })

    return result



def get_group_timetable_sessions(
    connection,
    timetable_id,
    department_id,
    year_level,
    group_number,
    subgroup="All"
):
    """
    Retrieve published sessions for a selected group.

    Shared physical lectures are displayed once.
    Lecture-only courses remain visible for all subgroups.

    This function is read-only.
    """

    department_id = str(department_id)

    # Validate the selected filters.
    filters = get_group_timetable_filters(
        connection,
        timetable_id
    )

    valid_selection = any(
        department["department_id"] == department_id
        and year["year_level"] == year_level
        and group["group_number"] == group_number
        and subgroup in group["subgroups"]

        for department in filters
        for year in department["years"]
        for group in year["groups"]
    )

    if not valid_selection:
        raise ValueError(
            "Invalid group timetable selection."
        )

    query = text("""
        SELECT
            ts.session_id,
            ts.timetable_id,
            ts.section_id,
            ts.session_type,
            ts.lecture_group_key,
            ts.lab_subgroup,

            cs.course_id,
            cs.group_number,
            cs.lab_subgroup AS section_lab_subgroup,
            cs.dept_scope,
            cs.max_capacity,
            cs.enrolled_count,

            c.course_name,
            c.credit_hours,

            cm.department_id AS course_department_id,
            cm.has_lab,

            pc.department_id AS program_department_id,
            pc.year_level,
            pc.course_type,
            pc.is_required,
            pc.course_block_id,

            ts.slot_id,
            sl.day_of_week,
            sl.period,
            sl.start_time,
            sl.end_time,

            ts.room_id,
            r.building,
            r.room_number,
            r.room_type,
            r.capacity AS room_capacity,

            ts.instructor_id,
            i.instructor_name,
            i.role AS instructor_role

        FROM smart_timetable.program_courses pc

        JOIN smart_timetable.course_sections cs
            ON pc.course_id = cs.course_id

        JOIN public.courses c
            ON cs.course_id = c.course_id

        JOIN smart_timetable.course_metadata cm
            ON cs.course_id = cm.course_id

        JOIN smart_timetable.timetable_sessions ts
            ON cs.section_id = ts.section_id

        JOIN smart_timetable.time_slots sl
            ON ts.slot_id = sl.slot_id

        JOIN smart_timetable.classrooms r
            ON ts.room_id = r.room_id

        LEFT JOIN smart_timetable.instructors i
            ON ts.instructor_id = i.instructor_id

        WHERE ts.timetable_id = :timetable_id

          AND pc.department_id = :department_id

          AND pc.year_level = :year_level

          AND cs.group_number = :group_number

          AND cs.dept_scope IN (
              'SHARED', :department_id
          )

          AND (
              (
                  cm.department_id = '11'
                  OR cs.course_id LIKE '417%'
                  OR UPPER(cs.course_id) LIKE '%SIM%'
              ) = (:department_id = '11')
          )

          AND (
              :subgroup = 'All'

              OR cs.lab_subgroup = :subgroup

              OR (
                  cm.has_lab = 0
                  AND ts.session_type = 'Lecture'
              )
          )

        ORDER BY
            cs.course_id,
            cs.section_id,
            sl.period,
            ts.session_id
    """)

    rows = connection.execute(
        query,
        {
            "timetable_id": timetable_id,
            "department_id": department_id,
            "year_level": year_level,
            "group_number": group_number,
            "subgroup": subgroup
        }
    ).mappings().all()

    sessions = []
    seen_lectures = {}

    for row in rows:

        session = dict(row)

        section_id = session["section_id"]

        lecture_key = session["lecture_group_key"]

        if (
            session["session_type"] == "Lecture"
            and lecture_key
            and lecture_key.strip()
        ):

            # Identify the same physical lecture.
            physical_key = (
                session["course_id"],
                lecture_key,
                session["slot_id"],
                session["room_id"],
                session["instructor_id"]
            )

            if physical_key in seen_lectures:

                existing = seen_lectures[physical_key]

                if section_id not in existing["section_ids"]:

                    existing["section_ids"].append(
                        section_id
                    )

                    existing["enrolled_count"] += (
                        session["enrolled_count"]
                    )

                    existing["max_capacity"] += (
                        session["max_capacity"]
                    )

                continue

            session["section_ids"] = [section_id]

            # A lecture belongs to the whole group,
            # rather than a separate lab subgroup.
            session["lab_subgroup"] = None
            session["section_lab_subgroup"] = None

            seen_lectures[physical_key] = session

        else:

            session["section_ids"] = [section_id]

        sessions.append(session)

    day_order = {
        "Sunday": 0,
        "Monday": 1,
        "Tuesday": 2,
        "Wednesday": 3,
        "Thursday": 4
    }

    sessions.sort(
        key=lambda session: (
            day_order.get(
                session["day_of_week"], 99
            ),
            session["period"],
            session["session_type"],
            session["course_id"],
            session["lab_subgroup"] or ""
        )
    )

    return sessions
