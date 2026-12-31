"""Use only with authorized project test accounts on the local backend."""
import json
from urllib.request import Request, urlopen
from urllib.error import HTTPError
from auth import create_access_token

BASE='http://127.0.0.1:8001/students/'
LOW='FCDS20260001'; HIGH='2305002'

def main():
    tokens={s:create_access_token(user_id=s,role='student') for s in (LOW,HIGH)}
    passed=failed=0
    def check(label,ok):
        nonlocal passed,failed
        passed+=bool(ok); failed+=not bool(ok)
        print(('PASS' if ok else 'FAIL')+' | '+label)
    def call(sid,token,body):
        headers={'Content-Type':'application/json'}
        if token is not None: headers['Authorization']='Bearer '+token
        req=Request(BASE+sid+'/academic-journey',data=json.dumps(body).encode(),headers=headers,method='POST')
        try:
            with urlopen(req,timeout=90) as r: return r.status,json.load(r)
        except HTTPError as e: return e.code,json.load(e)
    check('Missing token blocked',call(LOW,None,{})[0]==401)
    check('Invalid token blocked',call(LOW,'invalid',{})[0]==401)
    check('Cross-student access blocked',call(LOW,tokens[HIGH],{})[0]==403)
    check('Reverse cross-student access blocked',call(HIGH,tokens[LOW],{})[0]==403)
    for k,v in [('gpa',4),('credit_limit',21),('assume_recorded_passes',False)]:
        check('Client override rejected: '+k,call(LOW,tokens[LOW],{k:v})[0]==422)
    for sid,extended,cap,granted in [(LOW,False,18,False),(LOW,True,18,False),(HIGH,False,18,False),(HIGH,True,21,True)]:
        print('\nStudent:',sid,'| extended requested:',extended)
        status,p=call(sid,tokens[sid],{'request_extended':extended})
        check('API success',status==200)
        if status!=200: print(p)
        ctx=p.get('student_context',{}); w=p.get('workload',{}); audit=p.get('audit') or {}
        check('Own academic data',ctx.get('student',{}).get('student_id')==sid)
        check('Correct GPA-derived limit',w.get('planning_credit_limit')==cap)
        check('Correct extended-load decision',w.get('extended_granted') is granted)
        check('Validated plan',p.get('status') in ('optimal','feasible') and audit.get('valid') is True and p.get('sequencing',{}).get('status') in ('improved','baseline_retained'))
        check('No registration or graduation authorization',p.get('planning_only') is True and p.get('registration_authorized') is False and p.get('graduation_certified') is False)
        check('Conditional completion policy disclosed',p.get('completion_policy')=='conditional_recorded_passes' and ctx.get('confirmed_completed_courses')==[] and p.get('assumed_completed_courses')==ctx.get('provisional_pass_candidates'))
        terms=p.get('semesters',[]); codes=[c['course_code'] for t in terms for c in t['courses']]
        check('No duplicate or assumed course and all terms within cap',bool(terms) and len(codes)==len(set(codes)) and not set(codes)&set(p.get('assumed_completed_courses',[])) and all(t['credit_hours']<=cap for t in terms))
        print('Status:',p.get('status'),'| GPA:',w.get('gpa'),'| cap:',w.get('planning_credit_limit'),'| semesters:',len(terms))
    print(f'\n=== FINAL TEST SUMMARY ===\nPassed: {passed}\nFailed: {failed}\nTotal: {passed+failed}')
    if failed: raise SystemExit(1)
    print('SUCCESS | Academic journey API verified')
if __name__=='__main__': main()
