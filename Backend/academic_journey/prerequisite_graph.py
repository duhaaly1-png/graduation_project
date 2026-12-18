"""Read-only program graph for conditional academic planning.
A completed set must be supplied by a trusted caller (or explicitly labelled
scenario). This module never interprets recorded grades as completed courses.
"""
from collections import defaultdict
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
import heapq
import re

_CODE = re.compile(r'[A-Z0-9]+', re.ASCII)
_NONE = {'none', 'no prerequisites courses'}


def code(value):
    if not isinstance(value, str) or not _CODE.fullmatch(value.strip().upper()):
        raise ValueError(f'Invalid course code: {value!r}')
    return value.strip().upper()


def parse_prerequisites(raw):
    """Only the audited comma-separated AND format is supported. Fail closed."""
    if not isinstance(raw, str) or not raw.strip():
        raise ValueError('Missing prerequisite information')
    if raw.strip().lower() in _NONE:
        return frozenset()
    parts = [x.strip() for x in raw.split(',')]
    if any(not x or x.lower() in _NONE for x in parts):
        raise ValueError(f'Ambiguous prerequisite expression: {raw!r}')
    return frozenset(code(x) for x in parts)


@dataclass(frozen=True)
class Course:
    code: str
    title: str
    credits: Decimal
    required: bool
    prerequisites: frozenset


class PrerequisiteGraph:
    def __init__(self, rows):
        self.courses = {}
        for row in rows:
            key = code(row['course_code'])
            if key in self.courses:
                raise ValueError(f'Duplicate curriculum course: {key}')
            if not isinstance(row['course_title'], str) or not row['course_title'].strip():
                raise ValueError(f'Missing title: {key}')
            try:
                credits = Decimal(str(row['credit_hours']))
            except (InvalidOperation, TypeError, ValueError) as exc:
                raise ValueError(f'Invalid credits: {key}') from exc
            if not credits.is_finite() or credits <= 0:
                raise ValueError(f'Invalid credits: {key}')
            if type(row['is_required']) is not bool:
                raise ValueError(f'Unknown required status: {key}')
            self.courses[key] = Course(key, row['course_title'], credits,
                                       row['is_required'], parse_prerequisites(row['prerequisites']))
        if not self.courses:
            raise ValueError('Empty curriculum')
        self.dependents = defaultdict(set)
        for c in self.courses.values():
            for p in c.prerequisites:
                self.dependents[p].add(c.code)

    @classmethod
    def load(cls, connection, program_name):
        """DB-API connection; parameterized read-only query."""
        with connection.cursor() as cur:
            cur.execute('''SELECT p.course_code, c.course_title, c.credit_hours,
                p.is_required, p.prerequisites
                FROM public.anu_program_courses p
                LEFT JOIN public.anu_courses c ON c.course_code=p.course_code
                WHERE p.program_name=%s ORDER BY p.course_code''', (program_name,))
            names = [d[0] for d in cur.description]
            rows = [dict(zip(names, row)) for row in cur.fetchall()]
        if not rows:
            raise LookupError('Program curriculum not found')
        return cls(rows)

    def external_dependencies(self):
        return {k: sorted(c.prerequisites - self.courses.keys())
                for k, c in sorted(self.courses.items())
                if c.prerequisites - self.courses.keys()}

    def topological_order(self):
        """Ignore external edges for structural audit only, never eligibility."""
        indegree = {k: len(c.prerequisites & self.courses.keys())
                    for k, c in self.courses.items()}
        ready = [k for k, n in indegree.items() if n == 0]
        heapq.heapify(ready)
        result = []
        while ready:
            k = heapq.heappop(ready)
            result.append(k)
            for dependent in sorted(self.dependents[k]):
                indegree[dependent] -= 1
                if indegree[dependent] == 0:
                    heapq.heappush(ready, dependent)
        return result, sorted(set(self.courses) - set(result))

    def cycle_groups(self):
        """Tarjan SCC: report actual cycles, not courses downstream of cycles."""
        indices, low, stack, active, groups = {}, {}, [], set(), []
        def visit(k):
            indices[k] = low[k] = len(indices)
            stack.append(k)
            active.add(k)
            for p in sorted(self.courses[k].prerequisites & self.courses.keys()):
                if p not in indices:
                    visit(p)
                    low[k] = min(low[k], low[p])
                elif p in active:
                    low[k] = min(low[k], indices[p])
            if low[k] == indices[k]:
                group = []
                while True:
                    p = stack.pop()
                    active.remove(p)
                    group.append(p)
                    if p == k:
                        break
                if len(group) > 1 or k in self.courses[k].prerequisites:
                    groups.append(sorted(group))
        for k in sorted(self.courses):
            if k not in indices:
                visit(k)
        return sorted(groups)

    def descendants(self, course_code):
        k = code(course_code)
        if k not in self.courses and k not in self.dependents:
            raise KeyError(k)
        seen = {k}
        todo = [k]
        while todo:
            for child in self.dependents.get(todo.pop(), ()):
                if child not in seen:
                    seen.add(child)
                    todo.append(child)
        return sorted(seen - {k})

    def chain_depths(self):
        """Internal structural depth (root=1), not an actual semester forecast."""
        order, blocked = self.topological_order()
        if blocked:
            raise ValueError('Cannot compute chain depths on cyclic graph')
        depths = {}
        for k in order:
            depths[k] = 1 + max((depths[p] for p in self.courses[k].prerequisites
                                  if p in self.courses), default=0)
        return depths

    def eligibility(self, completed=(), enrolled=()):
        """Only supplied completed courses satisfy prerequisites. Enrolled do not."""
        done = {code(k) for k in completed}
        current = {code(k) for k in enrolled} - done
        eligible, blocked = [], {}
        for k, c in sorted(self.courses.items()):
            if k in done or k in current:
                continue
            missing = sorted(c.prerequisites - done)
            if missing:
                blocked[k] = missing
            else:
                eligible.append(k)
        return {'eligible': eligible, 'blocked': blocked,
                'enrolled': sorted(current & self.courses.keys()),
                'completed': sorted(done & self.courses.keys())}

    def audit(self):
        order, blocked = self.topological_order()
        external = self.external_dependencies()
        bottlenecks = []
        for k in sorted(self.courses):
            descendants = self.descendants(k)
            bottlenecks.append({'course_code': k, 'affected_courses': len(descendants),
                'affected_required_courses': sum(self.courses[d].required for d in descendants)})
        bottlenecks.sort(key=lambda x: (-x['affected_required_courses'], -x['affected_courses'], x['course_code']))
        return {'course_count': len(self.courses),
                'core_count': sum(c.required for c in self.courses.values()),
                'core_credits': str(sum(c.credits for c in self.courses.values() if c.required)),
                'edge_count': sum(len(c.prerequisites) for c in self.courses.values()),
                'external_dependencies': external, 'cycle_groups': self.cycle_groups(),
                'cycle_blocked_courses': blocked, 'topological_order': order,
                'internal_chain_depth': None if blocked else max(self.chain_depths().values()),
                'bottlenecks': bottlenecks}
