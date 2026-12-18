"""Non-destructive API checks except normal refresh creates genuine notifications/event state."""
import json
from urllib.request import Request,urlopen
from urllib.error import HTTPError
from auth import create_access_token

student='FCDS20260001'
token=create_access_token(user_id=student,role='student')
base='http://127.0.0.1:8001/students/'
def req(suffix='',method='GET',t=token,sid=student,body=None):
    headers={'Authorization':'Bearer '+t} if t else {}
    payload=None
    if body is not None: headers['Content-Type']='application/json'; payload=json.dumps(body).encode()
    try:
        with urlopen(Request(base+sid+'/notifications'+suffix,headers=headers,method=method,data=payload),timeout=60) as r: return r.status,json.load(r)
    except HTTPError as e: return e.code,json.load(e)

passed=0
def check(label,ok):
    global passed
    if not ok: raise SystemExit('FAIL | '+label)
    passed+=1; print('PASS | '+label)

check('Missing token rejected',req('/preferences',t=None)[0]==401)
check('Invalid token rejected',req('/preferences',t='invalid')[0]==401)
check('Cross-student preferences rejected',req('/preferences',sid='FCDS20260002')[0]==403)
check('Cross-student preference mutation rejected',req('/preferences/study_priorities','PATCH',sid='FCDS20260002',body={'enabled':False})[0]==403)
status,prefs=req('/preferences')
check('Five real configured rules retrieved',status==200 and len(prefs.get('preferences',[]))==5)
check('Effective preference values consistent',all(p['effective_enabled']==(p['enabled'] and p['rule_enabled']) for p in prefs['preferences']))
check('Unknown rule rejected',req('/preferences/not_a_rule','PATCH',body={'enabled':True})[0]==422)
check('Non-boolean preference rejected',req('/preferences/study_priorities','PATCH',body={'enabled':'false'})[0]==422)
s,before=req(); check('Existing inbox accessible',s==200)
s,first=req('/refresh','POST'); print('First refresh:',first); check('Dynamic refresh succeeds',s==200)
s,second=req('/refresh','POST'); print('Second refresh:',second); check('Unchanged snapshot generates no duplicates',s==200 and second.get('created_count')==0)
s,after=req(); check('Existing notification history preserved',s==200 and after['total_count']>=before['total_count'])
old={n['notification_id']:n for n in before['notifications']}; new={n['notification_id']:n for n in after['notifications']}
# Compare visible overlapping records; pagination can move old records off page.
check('Existing visible read timestamps preserved',all(new[i]['read_at']==n['read_at'] and new[i]['is_read']==n['is_read'] for i,n in old.items() if i in new))
check('Counters consistent',after['total_count']==after['read_count']+after['unread_count'])
print(f'SUCCESS | {passed} live checks passed')
