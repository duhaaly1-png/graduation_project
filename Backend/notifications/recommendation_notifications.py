"""Advisory notifications from the existing UniMate course recommender."""
import hashlib
import json
from recommendations.recommender import SISCourseRecommender

TOP_N = 6
UNSUPPORTED = {'Student curriculum is not mapped', 'Program curriculum not found'}


def build_recommendation_notification(result, student_id):
    if result['student_id'] != student_id:
        raise ValueError('Recommendation student mismatch')
    count = result['eligible_courses']
    rows = result['recommendations']
    if type(count) is not int or count < 0 or len(rows) != min(count, TOP_N):
        raise ValueError('Invalid recommendation count')
    if not count:
        return []
    codes = [r['course_id'] for r in rows]
    if not all(isinstance(c, str) and c.strip() for c in codes) or len(set(codes)) != len(codes):
        raise ValueError('Invalid recommended course identifiers')
    # Only material changes to count, top-six order, program or level create alerts.
    snapshot = [result['program'], result['academic_year'], count, codes]
    raw = json.dumps(snapshot, ensure_ascii=False, separators=(',', ':'))
    key = 'course_recommendations:v1:' + hashlib.sha256(raw.encode('utf-8')).hexdigest()
    return [dict(category='recommendation', priority='low', source_type='recommender',
        source_key=key, action_target='course_recommender',
        title_en='Personalized course recommendations',
        title_ar='توصيات المقررات الشخصية',
        message_en=f'Your academic profile has {count} eligible course suggestion(s) according to the recommendation engine. Explore your top {len(codes)} suggestions. Course availability and registration approval are not guaranteed.',
        message_ar=f'وفقًا لمحرك التوصيات، يوجد {count} مقررًا مقترحًا يتوافق مع بياناتك الأكاديمية. اطلع على أفضل {len(codes)} توصيات. لا تضمن هذه التوصيات توفر المقررات أو الموافقة على التسجيل.')]


def recommendation_notifications(connection, student_id):
    try:
        result = SISCourseRecommender().recommend(connection=connection, student_id=student_id, top_n=TOP_N)
    except ValueError as exc:
        if str(exc) in UNSUPPORTED:
            return []
        raise
    return build_recommendation_notification(result, student_id)
