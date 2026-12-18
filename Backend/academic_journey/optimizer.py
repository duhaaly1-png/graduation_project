"""Conditional multi-semester planning. Not a registration or graduation decision.
No database writes; no inference of passed courses from recorded grades.
"""
from decimal import Decimal, InvalidOperation
from academic_journey.prerequisite_graph import code


def units(value):
    """Exact hundredths of a credit hour, never silently round."""
    try:
        d = Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError) as exc:
        raise ValueError('Invalid credit value') from exc
    if not d.is_finite() or d < 0 or d * 100 != (d * 100).to_integral_value():
        raise ValueError('Credits must be nonnegative with at most two decimals')
    return int(d * 100)


def _problem(graph, completed, elective_target):
    if graph.cycle_groups():
        raise ValueError('Curriculum contains prerequisite cycles')
    done = {code(k) for k in completed}
    credit = {k: units(c.credits) for k, c in graph.courses.items()}
    required = {k for k,c in graph.courses.items() if c.required}
    electives = set(credit) - required
    outstanding = required - done
    remaining_target = max(0, units(elective_target) - sum(credit[k] for k in electives & done))
    return done, credit, outstanding, electives, remaining_target


def validate_plan(graph, completed, elective_target, cap, semesters):
    """Independent audit. Raises ValueError if any constraint is violated."""
    done, credit, outstanding, electives, target = _problem(graph, completed, elective_target)
    limit = units(cap)
    if limit <= 0:
        raise ValueError('Credit cap must be positive')
    selected = set()
    for semester in semesters:
        if not semester:
            raise ValueError('Empty semester in plan')
        codes = [code(k) for k in semester]
        if len(set(codes)) != len(codes) or set(codes) & (done | selected):
            raise ValueError('Repeated or already completed course')
        if any(k not in credit for k in codes):
            raise ValueError('Course outside program')
        if sum(credit[k] for k in codes) > limit:
            raise ValueError('Semester exceeds permitted credits')
        for k in codes:
            if not graph.courses[k].prerequisites <= (done | selected):
                raise ValueError(f'Unsatisfied prerequisite: {k}')
        selected.update(codes)
    if outstanding - selected:
        raise ValueError('Outstanding required courses missing')
    if sum(credit[k] for k in selected & electives) < target:
        raise ValueError('Elective target not met')
    return {'valid': True, 'semester_count': len(semesters),
            'planned_credits': sum(credit[k] for k in selected)/100,
            'planned_core_credits': sum(credit[k] for k in selected & outstanding)/100,
            'planned_elective_credits': sum(credit[k] for k in selected & electives)/100}


def optimize_journey(graph, policy, gpa, *, elective_target, completed=(),
                     request_extended=False, gpa_source='hypothetical',
                     max_semesters=20, time_limit=15):
    """Plan from a caller-supplied completion scenario. All remaining courses
    are assumed offered every future semester, and successful when scheduled.
    No future GPA prediction. Requires OR-Tools only when solving.
    """
    if type(max_semesters) is not int or not 1 <= max_semesters <= 30:
        raise ValueError('Planning horizon must be 1 to 30 semesters')
    if isinstance(time_limit, bool) or not isinstance(time_limit,(int,float)) or not 0 < time_limit <= 120:
        raise ValueError('Time limit must be between 0 and 120 seconds')
    workload = policy.evaluate(gpa, gpa_source=gpa_source, request_extended=request_extended)
    done, credit, outstanding, electives, target = _problem(graph, completed, elective_target)
    cap = workload['planning_credit_limit']
    result = {'status': 'not_solved', 'workload': workload, 'semesters': [],
              'audit': None, 'optimal': False, 'elective_target_credits': units(elective_target)/100,
              'assumed_completed_courses': sorted(done), 'planning_only': True,
              'registration_authorized': False, 'graduation_certified': False,
              'assumptions': ['Caller-supplied completed courses are a planning scenario, not verified by this module.',
                              'All planned courses are assumed available every future semester.',
                              'All planned courses are assumed passed before the next semester.',
                              'GPA and credit cap are held constant across the planning horizon.',
                              'All stored core courses and the supplied elective credit target are required for this scenario.',
                              'Elective subgroup rules and official graduation requirements are not certified.']}
    if cap is None:
        result['status'] = 'gpa_unavailable'
        return result
    if not outstanding and not target:
        result.update(status='optimal', optimal=True, audit=validate_plan(graph, done, elective_target, cap, []))
        return result
    # Propagate exclusion of unsatisfied external prerequisites and oversized courses.
    remaining = set(credit) - done
    blocked = {k for k in remaining if credit[k] > units(cap) or graph.courses[k].prerequisites - (set(credit) | done)}
    while True:
        new = {k for k in remaining - blocked if graph.courses[k].prerequisites & blocked}
        if not new:
            break
        blocked |= new
    result['blocked_courses'] = sorted(blocked)
    if outstanding & blocked or sum(credit[k] for k in electives & remaining - blocked) < target:
        result.update(status='infeasible', reason='Required courses or elective target blocked by prerequisites or credit limit')
        return result
    try:
        from ortools.sat.python import cp_model
    except ImportError as exc:
        raise RuntimeError('OR-Tools is required in the backend environment') from exc
    candidates = sorted(remaining - blocked)
    model = cp_model.CpModel()
    selected = {k:model.NewBoolVar('selected_'+k) for k in candidates}
    terms = {k:model.NewIntVar(0,max_semesters,'term_'+k) for k in candidates}
    x = {(k,t):model.NewBoolVar(f'{k}_{t}') for k in candidates for t in range(1,max_semesters+1)}
    for k in candidates:
        model.Add(sum(x[k,t] for t in range(1,max_semesters+1)) == selected[k])
        model.Add(terms[k] == sum(t*x[k,t] for t in range(1,max_semesters+1)))
        if k in outstanding:
            model.Add(selected[k] == 1)
        for p in graph.courses[k].prerequisites - done:
            model.Add(selected[p] == 1).OnlyEnforceIf(selected[k])
            model.Add(terms[k] >= terms[p]+1).OnlyEnforceIf(selected[k])
    model.Add(sum(credit[k]*selected[k] for k in candidates if k in electives) >= target)
    used = {t:model.NewBoolVar(f'used_{t}') for t in range(1,max_semesters+1)}
    for t in range(1,max_semesters+1):
        count = sum(x[k,t] for k in candidates)
        model.Add(count >= used[t])
        model.Add(count <= len(candidates)*used[t])
        model.Add(sum(credit[k]*x[k,t] for k in candidates) <= units(cap))
        if t>1:
            model.Add(used[t] <= used[t-1])
    # Lexicographic: minimum number of terms, then minimum elective credits.
    elective_cost = sum(credit[k]*selected[k] for k in candidates if k in electives)
    weight = sum(credit[k] for k in candidates if k in electives)+1
    model.Minimize(weight*sum(used.values())+elective_cost)
    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = float(time_limit)
    solver.parameters.num_search_workers = 4
    solver.parameters.random_seed = 42
    status = solver.Solve(model)
    if status == cp_model.MODEL_INVALID:
        raise RuntimeError('Invalid CP-SAT model: '+solver.StatusName(status))
    if status not in (cp_model.OPTIMAL,cp_model.FEASIBLE):
        result['status'] = 'infeasible' if status == cp_model.INFEASIBLE else 'unknown'
        return result
    semesters = [[k for k in candidates if solver.Value(x[k,t])] for t in range(1,max_semesters+1) if solver.Value(used[t])]
    audit = validate_plan(graph, done, elective_target, cap, semesters)
    result.update(status='optimal' if status == cp_model.OPTIMAL else 'feasible', optimal=status == cp_model.OPTIMAL,
                  audit=audit, semesters=[{'semester_index': i, 'credit_hours': sum(credit[k] for k in term)/100,
                      'courses': [{'course_code': k, 'course_title': graph.courses[k].title,
                                   'credit_hours': credit[k]/100, 'required': graph.courses[k].required,
                                   'prerequisites': sorted(graph.courses[k].prerequisites)} for k in term]}
                      for i,term in enumerate(semesters,1)])
    return result
