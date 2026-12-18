"""Central GPA workload policy for conditional academic planning.
No student records are modified. This module does not authorize registration.
"""
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation


def _gpa(value):
    if isinstance(value, bool):
        raise ValueError('GPA must be numeric')
    try:
        result = Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError) as exc:
        raise ValueError('Invalid GPA') from exc
    if not result.is_finite() or not Decimal(0) <= result <= Decimal(4):
        raise ValueError('GPA must be finite and between 0 and 4')
    return result


@dataclass(frozen=True)
class WorkloadPolicy:
    regular_min_gpa: Decimal
    extended_above_gpa: Decimal
    half_load_credits: int
    regular_load_credits: int
    extended_load_credits: int
    policy_source: str

    def __post_init__(self):
        for name in ('regular_min_gpa', 'extended_above_gpa'):
            object.__setattr__(self, name, _gpa(getattr(self, name)))
        if self.regular_min_gpa >= self.extended_above_gpa:
            raise ValueError('GPA thresholds must be ordered')
        limits = (self.half_load_credits, self.regular_load_credits,
                  self.extended_load_credits)
        if any(type(v) is not int or v <= 0 for v in limits):
            raise ValueError('Credit limits must be positive integers')
        if not limits[0] < limits[1] < limits[2]:
            raise ValueError('Credit limits must be ordered')
        if not isinstance(self.policy_source, str) or not self.policy_source.strip():
            raise ValueError('Missing policy source')

    @classmethod
    def load(cls, connection):
        """Load from a DB-API connection (SQLAlchemy connection.connection)."""
        with connection.cursor() as cursor:
            cursor.execute('''SELECT regular_min_gpa, extended_above_gpa,
                half_load_credits, regular_load_credits, extended_load_credits,
                policy_source FROM public.academic_workload_policy
                WHERE policy_key = %s''', ('undergraduate',))
            row = cursor.fetchone()
        if row is None:
            raise LookupError('Undergraduate workload policy is missing')
        return cls(*row)

    def evaluate(self, gpa, *, gpa_source='estimated', request_extended=False):
        """GPA is unrounded where available; caller must provide trusted source.
        Unknown GPA never defaults to a permissive workload. Extended requests
        from ineligible students are denied, retaining their normal planning cap.
        """
        if gpa_source not in ('estimated', 'official', 'hypothetical'):
            raise ValueError('Unsupported GPA source')
        if type(request_extended) is not bool:
            raise ValueError('Extended workload request must be boolean')
        base = dict(policy_source=self.policy_source,
                    gpa_source=gpa_source if gpa is not None else 'unavailable',
                    gpa=None, classification='unavailable',
                    default_credit_limit=None, maximum_eligible_credits=None,
                    planning_credit_limit=None, extended_eligible=False,
                    extended_requested=request_extended, extended_granted=False,
                    planning_only=True, registration_authorized=False)
        if gpa is None:
            return base
        score = _gpa(gpa)
        half = score < self.regular_min_gpa
        eligible = score > self.extended_above_gpa
        default = self.half_load_credits if half else self.regular_load_credits
        granted = eligible and request_extended
        base.update(gpa=str(score),
                    classification=('half_load' if half else
                                    'extended_eligible' if eligible else 'regular_load'),
                    default_credit_limit=default,
                    maximum_eligible_credits=self.extended_load_credits if eligible else default,
                    planning_credit_limit=self.extended_load_credits if granted else default,
                    extended_eligible=eligible, extended_granted=granted)
        return base
