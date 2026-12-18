
import csv
import re
from pathlib import Path

COURSES_FILE = (
    Path(__file__).resolve().parents[2]
    / "anu_scraper"
    / "university_courses.csv"
)


def extract_course_codes(question):
    """Extract course codes like MED101 or CS201."""
    return list(dict.fromkeys(
        code.upper()
        for code in re.findall(
            r"\b[A-Za-z]{2,10}\s*-?\s*\d{2,4}[A-Za-z]?\b",
            question
        )
    ))


def normalize_code(code):
    return re.sub(r"[\s-]", "", str(code).upper())


def lookup_courses(question):
    """Find courses by their exact code."""
    requested_codes = {
        normalize_code(code)
        for code in extract_course_codes(question)
    }

    if not requested_codes:
        return []

    matches = []

    with open(
        COURSES_FILE,
        "r",
        encoding="utf-8-sig",
        newline=""
    ) as file:
        reader = csv.DictReader(file)

        for row in reader:
            course_code = normalize_code(row.get("code", ""))

            if course_code in requested_codes:
                matches.append(row)

    return matches


def format_course(course):
    """Format a course as grounding context for the LLM."""
    return (
        f"Course Code: {course.get('code', '')}\n"
        f"Course Title: {course.get('title', '')}\n"
        f"Credit Hours: {course.get('credit_hours', '')}\n"
        f"Description: {course.get('description', '')}\n"
        f"Prerequisites: {course.get('prerequisites', '')}\n"
    )
