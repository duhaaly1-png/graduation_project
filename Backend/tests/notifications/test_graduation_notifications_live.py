"""Compare notification content with the current graduation endpoint; no read status changes."""
import json
from urllib.request import Request, urlopen
from urllib.error import HTTPError
from auth import create_access_token
from notifications.graduation_notifications import build_graduation_notification
S='FCDS20260001'
TOKEN=create_access_token(user_id=S,role='student')
def call(path, method='GET', student=S, token=TOKEN):
    req=Request('http://127.0.0.1:8001/students/'+student+path,method=method,headers={'Authorization':'Bearer '+token} if token else {})
    try:
        with urlopen(req,timeout=30) as r: return r.status,json.load(r)
    except HTTPError as e: return e.code,json.load(e)
def check(name, condition):
    print(('PASS' if condition else 'FAIL')+' | '+name)
    if not condition: raise SystemExit(1)
status,data=call('/graduation-progress')
check('Graduation endpoint responds',status==200)
expected=build_graduation_notification(data,S)
check('Mapped curriculum has core requirements',bool(expected))
check('Missing token rejected',call('/notifications/refresh','POST',token=None)[0]==401)
check('Cross-student refresh rejected',call('/notifications/refresh','POST',student='FCDS20260002')[0]==403)
status,data=call('/notifications/refresh','POST')
check('Refresh succeeds',status==200)
print('Refresh:',data)
status,data=call('/notifications/refresh','POST')
check('Repeat refresh creates no duplicates',status==200 and data['created_count']==0)
status,data=call('/notifications?category=graduation&limit=100')
check('Graduation category retrieval',status==200 and bool(data['notifications']) and all(n['category']=='graduation' for n in data['notifications']))
check('Alert matches existing graduation endpoint and bilingual target',any(all(n[k]==expected[0][k] for k in ('title_en','title_ar','message_en','message_ar','action_target','source_type','priority')) for n in data['notifications']))
for cat in ('results','academic','schedule','recommendation'):
    status,data=call('/notifications?category='+cat)
    check('Existing '+cat+' alerts preserved',status==200 and bool(data['notifications']))
print('SUCCESS | 12 live checks passed')
