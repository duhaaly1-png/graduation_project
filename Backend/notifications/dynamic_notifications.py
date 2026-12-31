"""Revision-based detection on authenticated refresh; transaction owned by router."""
import hashlib
import json
from decimal import Decimal
from sqlalchemy import text
from notifications.student_notifications import valid_score, snapshot_key, persist_notifications
from notifications.timetable_notifications import timetable_notifications
from notifications.recommendation_notifications import recommendation_notifications
from notifications.graduation_notifications import graduation_notifications

RULES = {'recorded_results': 'results', 'study_priorities': 'academic',
         'registered_timetable': 'schedule', 'course_recommendations': 'recommendation',
         'graduation_requirements': 'graduation'}

def digest(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True,
                                    separators=(',', ':')).encode('utf-8')).hexdigest()

def load_rules(conn, student_id):
    rows = conn.execute(text('''SELECT r.*, COALESCE(p.enabled, TRUE) AS student_enabled
        FROM public.notification_rules r
        LEFT JOIN public.student_notification_preferences p
          ON p.rule_key = r.rule_key AND p.student_id = :student_id'''),
        {'student_id': student_id}).mappings().all()
    rules = {r['rule_key']: dict(r) for r in rows if r['rule_key'] in RULES}
    if set(rules) != set(RULES) or any(rules[k]['category'] != v for k,v in RULES.items()):
        raise ValueError('Notification rule configuration missing or invalid')
    return rules

def active(rule):
    return rule['enabled'] and rule['student_enabled']

def period_scope(year, semester):
    return 'period:' + digest([str(year), str(semester)])

def results_candidates(results, rules):
    """Scoped observations, including absent scores so recovery is detectable."""
    observations = {}
    study = rules['study_priorities']
    threshold = Decimal(str(study['study_threshold']))
    high = Decimal(str(study['high_priority_threshold']))
    if not (0 <= high <= threshold <= 100):
        raise ValueError('Invalid study thresholds')
    threshold_label = format(threshold.normalize(), 'f')
    for period in results.get('periods', []):
        year, semester = period['academic_year'], period['semester']
        scope = period_scope(year, semester)
        scored = [(r, valid_score(r.get('recorded_total_score'))) for r in period['records']]
        scored = [(r,s) for r,s in scored if s is not None]
        if ('recorded_results', scope) in observations:
            raise ValueError('Duplicate academic period')
        n = len(scored)
        rkey = snapshot_key('recorded_results', year, semester, scored)
        result = dict(category='results', priority=rules['recorded_results']['default_priority'], source_type='results', source_key=rkey,
            action_target='results', title_en='Recorded academic results available', title_ar='الدرجات الأكاديمية المسجلة متاحة',
            message_en=f'Academic year {year}, semester {semester}: {n} course record(s) have recorded scores. View your provisional results. These are not officially finalized grades.',
            message_ar=f'العام الدراسي {year}، الفصل {semester}: توجد درجات مسجلة لعدد {n} من المقررات. يمكنك الاطلاع على النتائج المبدئية غير المعتمدة نهائيًا.') if n else None
        observations['recorded_results',scope] = result
        lower = [(r,s) for r,s in scored if s < threshold]
        count = len(lower)
        critical = sum(s < high for _,s in lower)
        skey = snapshot_key('study_priorities', year, semester, lower)
        # Preserve legacy key for migration; include configuration in new state fingerprint.
        priority = study['default_priority']
        if critical and priority in ('low','normal'): priority = 'high'
        insight = dict(category='academic', priority=priority, source_type='analytics', source_key=skey,
            action_target='academic_analytics', title_en='Personalized study priorities', title_ar='أولويات المذاكرة الشخصية',
            message_en=f'Academic year {year}, semester {semester}: {count} recorded course score(s) are below the configured advisory threshold of {threshold_label}%. Review Academic Analytics. This is not an official academic warning.',
            message_ar=f'العام الدراسي {year}، الفصل {semester}: يوجد {count} من درجات المقررات المسجلة أقل من الحد الإرشادي المحدد {threshold_label}%. راجع التحليلات الأكاديمية. هذا ليس إنذارًا أكاديميًا رسميًا.') if count else None
        observations['study_priorities',scope] = insight
    return observations

def current_observations(conn, student_id, results, rules):
    obs = results_candidates(results, rules)
    for rule, generator in [('registered_timetable',timetable_notifications),
                            ('course_recommendations',recommendation_notifications),
                            ('graduation_requirements',graduation_notifications)]:
        candidates = generator(conn, student_id)
        if len(candidates) > 1: raise ValueError('Unexpected multi-scope candidate')
        candidate = dict(candidates[0], priority=rules[rule]['default_priority']) if candidates else None
        obs[rule,'current'] = candidate
    return obs

def state_for(candidate, rule_key, rule):
    if candidate is None: return {'present': False}
    value = {'present': True, 'fingerprint': candidate['source_key'], 'priority': candidate['priority']}
    if rule_key == 'study_priorities':
        value['study_threshold'] = format(Decimal(str(rule['study_threshold'])).normalize(),'f')
        value['high_priority_threshold'] = format(Decimal(str(rule['high_priority_threshold'])).normalize(),'f')
    return value

def transition(previous, revision, current, enabled, legacy_exists=False):
    """Return (revision, emit). Absence/disabled observations still advance state."""
    if previous == current: return revision, False
    return revision + 1, bool(current['present'] and enabled and not (previous is None and legacy_exists))

def revision_candidate(candidate, rule, scope, revision, previous):
    n = dict(candidate)
    n['source_key'] = f'{rule}:v2:{digest(scope)}:{revision}'
    if previous and previous.get('present') and previous.get('fingerprint') != candidate['source_key'] and rule == 'registered_timetable':
        n.update(title_en='Your registered timetable has changed', title_ar='تم تغيير جدولك الدراسي المسجل')
    if previous and previous.get('present') and previous.get('fingerprint') != candidate['source_key'] and rule == 'recorded_results':
        n.update(title_en='Your recorded academic results have changed', title_ar='تم تحديث درجاتك الأكاديمية المسجلة')
    return n

def generate_dynamic(conn, student_id, results):
    rules = load_rules(conn, student_id)
    observations = current_observations(conn, student_id, results, rules)
    params = {'student_id':student_id}
    rows = conn.execute(text('''SELECT rule_key, scope_key, snapshot, revision
        FROM public.notification_event_state WHERE student_id=:student_id'''),params).mappings().all()
    old = {(r['rule_key'],r['scope_key']):r for r in rows if r['rule_key'] in RULES}
    # Observe disappeared academic periods too. Never erase the revision history.
    for key in old: observations.setdefault(key,None)
    created = 0
    for (rule, scope), candidate in sorted(observations.items()):
        config = rules[rule]
        previous = old.get((rule,scope))
        prior = previous['snapshot'] if previous else None
        if isinstance(prior,str): prior=json.loads(prior)
        current = state_for(candidate, rule, config)
        if prior == current: continue
        legacy = False
        if previous is None and candidate is not None:
            legacy = conn.execute(text('''SELECT EXISTS(SELECT 1 FROM public.student_notifications
                WHERE student_id=:student_id AND source_type=:source_type AND source_key=:source_key)'''),
                {**params,'source_type':candidate['source_type'],'source_key':candidate['source_key']}).scalar_one()
        revision, emit = transition(prior, previous['revision'] if previous else 0, current, active(config), legacy)
        # Under router REPEATABLE READ, concurrent conflicting writes are retried by run_transaction.
        conn.execute(text('''INSERT INTO public.notification_event_state
            (student_id,rule_key,scope_key,snapshot,revision)
            VALUES (:student_id,:rule_key,:scope_key,CAST(:snapshot AS jsonb),:revision)
            ON CONFLICT (student_id,rule_key,scope_key) DO UPDATE SET
            snapshot=EXCLUDED.snapshot, revision=EXCLUDED.revision, observed_at=CURRENT_TIMESTAMP'''),
            {**params,'rule_key':rule,'scope_key':scope,'snapshot':json.dumps(current),'revision':revision})
        if emit:
            created += persist_notifications(conn,student_id,[revision_candidate(candidate,rule,scope,revision,prior)])
    return created

def get_preferences(conn, student_id):
    rules=load_rules(conn,student_id)
    return {'preferences':[{'rule_key':k,'category':r['category'],'rule_enabled':r['enabled'],
         'enabled':r['student_enabled'],'effective_enabled':bool(active(r))} for k,r in sorted(rules.items())]}

def set_preference(conn, student_id, rule_key, enabled):
    if rule_key not in RULES: raise ValueError('Unknown notification rule')
    conn.execute(text('''INSERT INTO public.student_notification_preferences(student_id,rule_key,enabled)
      VALUES (:student_id,:rule_key,:enabled) ON CONFLICT(student_id,rule_key) DO UPDATE SET
      enabled=EXCLUDED.enabled, updated_at=CURRENT_TIMESTAMP'''),
      {'student_id':student_id,'rule_key':rule_key,'enabled':enabled})
    return get_preferences(conn,student_id)
