"""Read-only student planning adapter; caller owns authorization and DB transaction."""
from collections import Counter
from decimal import Decimal, InvalidOperation
from results.student_results import SISStudentResults
from academic_journey.workload import WorkloadPolicy
from academic_journey.prerequisite_graph import PrerequisiteGraph, code
from academic_journey.optimizer import optimize_journey

# Same supported department aliases as the existing recommender.
PROGRAMS = {
    'Data Science and AI': 'Data Science & Artificial Intelligence',
    'Data Science & Artificial Intelligence': 'Data Science & Artificial Intelligence',
    'Cyber Security': 'Cyber Security Program',
    'Cyber Security Program': 'Cyber Security Program',
    'Intelligent Systems': 'Intelligent Systems',
}


def number(v):
    if v is None or isinstance(v, bool):
        return None
    try:
        d = Decimal(str(v))
        return d if d.is_finite() else None
    except (InvalidOperation, ValueError, TypeError):
        return None


def load_mappings(connection):
    with connection.cursor() as cur:
        cur.execute('''SELECT old_course_code, official_course_code
            FROM public.course_code_mapping WHERE mapping_status = %s''', ('Verified',))
        rows = cur.fetchall()
    result = {}
    for old, new in rows:
        old, new = code(old), code(new)
        if old in result and result[old] != new:
            raise ValueError('Conflicting verified course mapping')
        result[old] = new
    return result


def prepare_student(results, graph, mappings):
    """Use existing result semantics, but never its rounded GPA for eligibility."""
    records = [r for p in results['periods'] for r in p['records']]
    mapped = []
    weighted = credits = Decimal(0)
    for r in records:
        raw = code(r['course_code'])
        # Direct official curriculum code wins over legacy mapping.
        official = raw if raw in graph.courses else mappings.get(raw, raw)
        course = graph.courses.get(official)
        ch, points, score = (number(r.get(k)) for k in
            ('credit_hours', 'estimated_grade_points', 'recorded_total_score'))
        valid_score = score is not None and 0 <= score <= 100
        valid_points = points is not None and 0 <= points <= 4
        if valid_score and valid_points and ch is not None and ch > 0:
            weighted += ch * points
            credits += ch
        if not valid_score or not valid_points or not r.get('estimated_letter_grade'):
            state = 'result_unavailable'
        elif r['estimated_letter_grade'].strip().upper() == 'F' or points == 0:
            state = 'recorded_fail'
        else:
            state = 'provisional_pass'
        # Current Results service cannot establish any official completion.
        mapped.append(dict(enrollment_id=r['enrollment_id'], recorded_course_code=raw,
            official_course_code=official if course else None,
            course_title=r['course_title'], academic_year=r['academic_year'], semester=r['semester'],
            enrollment_status=r['enrollment_status'], recorded_total_score=float(score) if valid_score else None,
            record_status=state, credit_match=course is not None and ch == course.credits,
            official_completion=False))
    counts = Counter(r['official_course_code'] for r in mapped if r['official_course_code'])
    candidates = sorted({r['official_course_code'] for r in mapped
        if r['record_status']=='provisional_pass' and r['credit_match']
        and counts[r['official_course_code']]==1})
    missing = {k: sorted(graph.courses[k].prerequisites-set(candidates)) for k in candidates
               if graph.courses[k].prerequisites-set(candidates)}
    gpa = weighted/credits if credits else None
    return {'student': results['student'], 'records': mapped,
            'estimated_gpa_unrounded': str(gpa) if gpa is not None else None,
            'estimated_gpa_display': results['summary']['estimated_gpa'],
            'gpa_eligible_credit_hours': float(credits), 'official_cumulative_gpa': None,
            'confirmed_completed_courses': [], 'provisional_pass_candidates': candidates,
            'ambiguous_repeat_courses': sorted(k for k,n in counts.items() if n>1),
            'candidate_missing_prerequisite_evidence': missing,
            'recorded_course_count': len(records),
            'gpa_basis': 'All available scored attempts, credit weighted; repeat policy unverified.'}


class StudentJourney:
    def plan(self, connection, student_id, *, assume_recorded_passes=False,
             request_extended=False, elective_target=30, time_limit=20):
        if type(assume_recorded_passes) is not bool:
            raise ValueError('Completion scenario must be boolean')
        results = SISStudentResults().get_results(connection, student_id)
        program = PROGRAMS.get(results['student']['department'])
        if program is None:
            return {'status':'unsupported_program', 'student':results['student'],
                    'planning_only':True, 'registration_authorized':False, 'graduation_certified':False}
        graph = PrerequisiteGraph.load(connection, program)
        policy = WorkloadPolicy.load(connection)
        context = prepare_student(results, graph, load_mappings(connection))
        assumed = context['provisional_pass_candidates'] if assume_recorded_passes else []
        plan = optimize_journey(graph, policy, context['estimated_gpa_unrounded'],
            elective_target=elective_target, completed=assumed,
            request_extended=request_extended, gpa_source='estimated', time_limit=time_limit)
        plan.update(student_context=context, program_name=program,
            completion_scenario='assume_recorded_passes' if assume_recorded_passes else 'no_confirmed_completions',
            curriculum_core_credits=float(sum(c.credits for c in graph.courses.values() if c.required)),
            assumed_core_credits=float(sum(graph.courses[k].credits for k in assumed if graph.courses[k].required)),
            assumed_elective_credits=float(sum(graph.courses[k].credits for k in assumed if not graph.courses[k].required)))
        plan['assumptions'] += [
            'No official completion evidence exists in the current results service.',
            'Estimated GPA is calculated from available recorded attempts, not an official cumulative GPA.',
            'The plan is an outstanding-curriculum scenario, not a current registration schedule.',
            'Stored core credits differ from the published target; the 30-credit elective target is conditional.' ]
        if assume_recorded_passes:
            plan['assumptions'].append('Only single, mapped, credit-matched recorded passes are assumed complete; missing historical prerequisite evidence is disclosed, not inferred.')
        return plan
