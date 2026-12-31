"""Run against the local authenticated API. Refresh creates real alerts only."""
import json
from urllib.request import Request, urlopen
from urllib.error import HTTPError
from auth import create_access_token
from database import engine
from notifications.timetable_notifications import timetable_notifications

STUDENT = 'FCDS20260001'
BASE = 'http://127.0.0.1:8001/students/'
TOKEN = create_access_token(user_id=STUDENT, role='student')

def call(suffix='', method='GET', student=STUDENT, token=TOKEN):
    req = Request(BASE + student + '/notifications' + suffix, method=method,
                  headers={'Authorization': 'Bearer '+token} if token else {})
    try:
        with urlopen(req, timeout=30) as r: return r.status,json.load(r)
    except HTTPError as e: return e.code,json.load(e)

def check(name, condition):
    print(('PASS' if condition else 'FAIL')+' | '+name)
    if not condition: raise SystemExit(1)

with engine.connect() as conn:
    expected = timetable_notifications(conn, STUDENT)
check('Student has registered sessions in audited published timetable', bool(expected))
check('Missing token rejected',call('/refresh','POST',token=None)[0]==401)
check('Cross-student refresh rejected',call('/refresh','POST',student='FCDS20260002')[0]==403)
status, first = call('/refresh','POST')
check('Refresh succeeded',status==200)
print('First refresh:',first)
status, second = call('/refresh','POST')
check('Repeated refresh creates no duplicates',status==200 and second['created_count']==0)
status, data = call('?category=schedule&limit=100')
check('Timetable category retrieval',status==200 and bool(data['notifications']) and all(n['category']=='schedule' for n in data['notifications']))
check('Expected bilingual timetable alert exists',any(all(n[k]==expected[0][k] for k in ('title_en','title_ar','message_en','message_ar','action_target','source_type','priority')) for n in data['notifications']))
for category in ('results','academic'):
    status, data = call('?category='+category)
    check('Existing '+category+' alerts preserved',status==200 and bool(data['notifications']))
print('SUCCESS | 9 live checks passed')
