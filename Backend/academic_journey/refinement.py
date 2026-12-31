"""J6: automatic sequencing refinement. No what-if controls or database writes."""
from copy import deepcopy
from math import isfinite
from academic_journey.optimizer import units, validate_plan
from academic_journey.prerequisite_graph import PrerequisiteGraph
from academic_journey.student import StudentJourney


def priority_weights(graph, completed, selected):
    outstanding = {k for k,c in graph.courses.items() if c.required} - set(completed)
    return {k: int(k in outstanding) + len(set(graph.descendants(k)) & outstanding)
            for k in selected}


def sequencing_metrics(graph, completed, semesters):
    selected = {k for term in semesters for k in term}
    weights = priority_weights(graph, completed, selected)
    loads = [sum(units(graph.courses[k].credits) for k in term) for term in semesters]
    return {'priority_timing_score': sum(weights[k]*i for i,term in enumerate(semesters,1) for k in term),
            'load_spread_units': max(loads,default=0)-min(loads,default=0),
            'semester_credit_hours': [v/100 for v in loads]}


def audit_refinement(graph, completed, target, cap, baseline, proposed):
    """Recheck all original constraints and the two non-regression objectives."""
    validate_plan(graph, completed, target, cap, baseline)
    audit = validate_plan(graph, completed, target, cap, proposed)
    if len(baseline) != len(proposed) or {k for t in baseline for k in t} != {k for t in proposed for k in t}:
        raise ValueError('Refinement must preserve semester count and selected courses')
    before = sequencing_metrics(graph, completed, baseline)
    after = sequencing_metrics(graph, completed, proposed)
    if any(after[k] > before[k] for k in ('priority_timing_score','load_spread_units')):
        raise ValueError('Refinement worsens a sequencing objective')
    return audit, before, after


def refine_plan(graph, plan, *, time_limit=10):
    if isinstance(time_limit,bool) or not isinstance(time_limit,(int,float)) or not isfinite(time_limit) or not 0 < time_limit <= 60:
        raise ValueError('Refinement time limit must be between 0 and 60 seconds')
    result = deepcopy(plan)
    if result.get('status') not in ('optimal','feasible'):
        result['sequencing'] = {'status':'not_applicable'}
        return result
    done = set(result['assumed_completed_courses'])
    target = result['elective_target_credits']
    cap = result['workload']['planning_credit_limit']
    baseline = [[r['course_code'] for r in term['courses']] for term in result['semesters']]
    audit, before, _ = audit_refinement(graph, done, target, cap, baseline, baseline)
    selected = sorted({k for term in baseline for k in term})
    weights = priority_weights(graph, done, selected)
    proposed = baseline
    solver_status = 'not_needed'
    if len(baseline) > 1:
        from ortools.sat.python import cp_model
        model = cp_model.CpModel()
        n = len(baseline)
        limit = units(cap)
        slots = range(1,n+1)
        x = {(k,t):model.NewBoolVar(f'{k}_{t}') for k in selected for t in slots}
        term = {k:model.NewIntVar(1,n,'term_'+k) for k in selected}
        for k in selected:
            model.Add(sum(x[k,t] for t in slots)==1)
            model.Add(term[k]==sum(t*x[k,t] for t in slots))
            for p in graph.courses[k].prerequisites-done:
                model.Add(term[k]>=term[p]+1)
        loads = []
        for t in slots:
            load = model.NewIntVar(1,limit,f'load_{t}')
            model.Add(load==sum(units(graph.courses[k].credits)*x[k,t] for k in selected))
            loads.append(load)
        high = model.NewIntVar(0,limit,'max_load')
        low = model.NewIntVar(0,limit,'min_load')
        model.AddMaxEquality(high,loads)
        model.AddMinEquality(low,loads)
        timing = sum(weights[k]*term[k] for k in selected)
        model.Add(timing<=before['priority_timing_score'])
        model.Add(high-low<=before['load_spread_units'])
        # Prioritize earlier bottlenecks, then minimize load spread. Neither may worsen.
        model.Minimize((limit+1)*timing+high-low)
        positions = {k:t for t,items in enumerate(baseline,1) for k in items}
        for k in selected:
            model.AddHint(term[k],positions[k])
            for t in slots: model.AddHint(x[k,t],int(t==positions[k]))
        solver = cp_model.CpSolver()
        solver.parameters.max_time_in_seconds = float(time_limit)
        solver.parameters.num_search_workers = 4
        solver.parameters.random_seed = 42
        status = solver.Solve(model)
        solver_status = solver.StatusName(status).lower()
        if status in (cp_model.OPTIMAL,cp_model.FEASIBLE):
            candidate = [[k for k in selected if solver.Value(x[k,t])] for t in slots]
            # Never return an invalid refinement; a model/validator disagreement must surface.
            _, _, metrics = audit_refinement(graph,done,target,cap,baseline,candidate)
            if (metrics['priority_timing_score'],metrics['load_spread_units']) < (before['priority_timing_score'],before['load_spread_units']):
                proposed = candidate
        elif status in (cp_model.MODEL_INVALID,cp_model.INFEASIBLE):
            # Baseline is a known feasible solution of the refinement model.
            raise RuntimeError('Refinement model inconsistency: '+solver_status)
    audit,before,after = audit_refinement(graph,done,target,cap,baseline,proposed)
    rows = {r['course_code']:r for t in result['semesters'] for r in t['courses']}
    result['semesters'] = [{'semester_index':i,'credit_hours':after['semester_credit_hours'][i-1],
        'courses':[dict(rows[k], prerequisite_priority_weight=weights[k],
                        outstanding_required_descendants=len(set(graph.descendants(k)) & ({p for p,c in graph.courses.items() if c.required}-done))) for k in term]}
        for i,term in enumerate(proposed,1)]
    result['audit'] = audit
    result['sequencing'] = {'status':'improved' if proposed != baseline else 'baseline_retained',
        'solver_status':solver_status, 'before':before, 'after':after,
        'selected_courses_preserved':True,'semester_count_preserved':True,
        'baseline_primary_optimal':result.get('optimal',False),
        'refinement_optimal_within_fixed_course_set':solver_status=='optimal',
        'objective':'Earlier outstanding required courses and prerequisites, then smaller credit spread; neither metric may worsen.'}
    return result


class RefinedStudentJourney:
    """Server-side adapter. Authorization and consistent read transaction belong to caller."""
    def plan(self, connection, student_id, *, assume_recorded_passes=False,
             request_extended=False, elective_target=30, time_limit=20, refinement_time_limit=10):
        plan = StudentJourney().plan(connection,student_id,assume_recorded_passes=assume_recorded_passes,
            request_extended=request_extended,elective_target=elective_target,time_limit=time_limit)
        if plan.get('status') not in ('optimal','feasible'):
            return dict(plan,sequencing={'status':'not_applicable'})
        graph = PrerequisiteGraph.load(connection,plan['program_name'])
        return refine_plan(graph,plan,time_limit=refinement_time_limit)
