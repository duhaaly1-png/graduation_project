# Uni Assist Synthetic University Dataset

All records in this dataset are **synthetic/fabricated** and are intended for university projects, prototyping, and testing. They do not represent real students, professors, or institutional records.

## Files
- `students.csv`: 150 student profiles, departments, year levels, and GPA (0–4 scale).
- `professors.csv`: 12 professors, departments, max weekly teaching hours, and office hours.
- `courses.csv`: 18 courses, credits, levels, prerequisites, preferred room types, and default instructors.
- `rooms.csv`: 8 rooms with capacity and room type.
- `time_slots.csv`: 20 possible weekly time slots across Sunday–Thursday.
- `enrollments.csv`: student-course enrollment records for Fall 2026.
- `grades.csv`: completed course grades from Spring 2026.
- `student_activity.csv`: study hours, attendance, quiz performance, assignment completion, and study-period preference.
- `class_sections.csv`: scheduled course sections, professor, room, and time slot for Fall 2026.
- `professor_availability.csv`: availability per professor and time slot.
- `student_time_preferences.csv`: each student's preference score for each time slot (1 = least preferred, 5 = most preferred).

## Suggested use
- GPA / performance prediction: use `student_activity.csv`, `grades.csv`, and `students.csv`.
- At-risk student identification: predict low course grades or define a transparent threshold for support.
- Smart timetable optimization: use `class_sections.csv`, `courses.csv`, `rooms.csv`, `time_slots.csv`, `professor_availability.csv`, and `student_time_preferences.csv`, plus `enrollments.csv` to identify students with overlapping classes.
- Personalized study plans: use study hours, attendance, quiz scores, assignment completion, GPA, and upcoming courses.

## Important notes
- The data is generated for demonstration, not collected from a real university.
- `gpa` is on a 0–4 scale. The values are illustrative; do not treat the generated correlations as validated academic evidence.
- Before training a model, split train/test data by student where appropriate and avoid target leakage. For actual deployment, use authorized, privacy-protected institutional data.
