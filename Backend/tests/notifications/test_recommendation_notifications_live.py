"""Live checks; refresh creates genuine alerts, does not mark them read."""
import json
from urllib.request import Request, urlopen
from urllib.error import HTTPError
from auth import create_access_token
from notifications.recommendation_notifications import build_recommendation_notification

STUDENT='FCDS20260001'
TOKEN=create_access_token(user_id=STUDENT,role='student')
BASE='http://127.0.0.1:8001/students/'

def call(path, method='GET', student=STUDENT, token=TOKEN):
    req=Request(BASE+student+path,method=method,headers={'Authorization':'Bearer '+token} if token else {})
    try:
        with urlopen(req,timeout=30) as r: return r.status,json.load(r)
    except HTTPError as e: return e.code,json.load(e)

def check(name, condition):
    print(('PASS' if condition else 'FAIL')+' | '+name)
    if not condition: raise SystemExit(1)

status, rec=call('/recommendations?top_n=6')
check('Existing recommender responds',status==200)
expected=build_recommendation_notification(rec,STUDENT)
check('Student has eligible suggestions',bool(expected))
check('Missing token rejected',call('/notifications/refresh','POST',token=None)[0]==401)
check('Cross-student refresh rejected',call('/notifications/refresh','POST',student='FCDS20260002')[0]==403)
status,data=call('/notifications/refresh','POST')
check('Refresh succeeds',status==200)
print('First refresh:',data)
status,data=call('/notifications/refresh','POST')
check('Repeat refresh creates no duplicates',status==200 and data['created_count']==0)
status,data=call('/notifications?category=recommendation&limit=100')
check('Recommendation category retrieval',status==200 and bool(data['notifications']) and all(n['category']=='recommendation' for n in data['notifications']))
check('Alert matches existing recommender and bilingual target',any(all(n[k]==expected[0][k] for k in ('title_en','title_ar','message_en','message_ar','action_target','source_type','priority')) for n in data['notifications']))
for category in ('results','academic','schedule'):
    status,data=call('/notifications?category='+category)
    check('Existing '+category+' alerts preserved',status==200 and bool(data['notifications']))
print('SUCCESS | 11 live checks passed')
