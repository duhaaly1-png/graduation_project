"""Isolated route tests. Mock authentication, database and solver; live tests verify real integration."""
import importlib.util
from pathlib import Path
import sys
import types
import unittest
from unittest.mock import MagicMock, patch
from fastapi import FastAPI, Header, HTTPException
from fastapi.testclient import TestClient


def fake_auth(authorization: str = Header(None)):
    if authorization not in ('Bearer owner','Bearer other','Bearer instructor'):
        raise HTTPException(401,'Invalid token')
    return {'user_id':'S1' if authorization!='Bearer other' else 'S2',
            'role':'instructor' if authorization=='Bearer instructor' else 'student'}

class RouteTests(unittest.TestCase):
    def setUp(self):
        self.engine=MagicMock(); self.conn=self.engine.begin.return_value.__enter__.return_value
        self.conn.execute.return_value.mappings.return_value.first.return_value={'role':'student'}
        self.service=MagicMock()
        self.service.return_value.plan.return_value={'status':'optimal','audit':{'valid':True},
            'planning_only':True,'registration_authorized':False,'graduation_certified':False,
            'workload':{'planning_credit_limit':18,'extended_granted':False}}
        modules={'auth':types.SimpleNamespace(get_current_user=fake_auth),
                 'database':types.SimpleNamespace(engine=self.engine),
                 'academic_journey.refinement':types.SimpleNamespace(RefinedStudentJourney=self.service)}
        spec=importlib.util.spec_from_file_location('isolated_journey_routes',Path(__file__).resolve().parents[2] / 'academic_journey' / 'routes.py')
        self.route=importlib.util.module_from_spec(spec)
        with patch.dict(sys.modules,modules): spec.loader.exec_module(self.route)
        app=FastAPI(); app.include_router(self.route.router); self.client=TestClient(app)
    def post(self,body=None,token='owner',sid='S1'):
        return self.client.post('/students/'+sid+'/academic-journey',json={} if body is None else body,
                headers={'Authorization':'Bearer '+token} if token else {})
    def test_owner(self):
        r=self.post(); self.assertEqual(r.status_code,200); self.assertEqual(r.headers['Cache-Control'],'no-store')
        self.assertEqual(r.json()['completion_policy'],'conditional_recorded_passes')
        self.service.return_value.plan.assert_called_once_with(self.conn.connection,'S1',assume_recorded_passes=True,
            request_extended=False,elective_target=30,time_limit=20,refinement_time_limit=10)
        self.assertIn('READ ONLY',str(self.conn.execute.call_args_list[0].args[0]))
    def test_missing_token(self): self.assertEqual(self.post(token=None).status_code,401); self.service.assert_not_called()
    def test_invalid_token(self): self.assertEqual(self.post(token='bad').status_code,401); self.service.assert_not_called()
    def test_other_student(self): self.assertEqual(self.post(token='other').status_code,403); self.service.assert_not_called()
    def test_other_role(self): self.assertEqual(self.post(token='instructor').status_code,403); self.service.assert_not_called()
    def test_inactive(self):
        self.conn.execute.return_value.mappings.return_value.first.return_value=None
        self.assertEqual(self.post().status_code,401); self.service.assert_not_called()
    def test_client_controls_rejected(self):
        for key,val in [('gpa',4),('credit_limit',21),('completed',['X']),('elective_target',0),('assume_recorded_passes',False),('student_id','S2')]:
            with self.subTest(key=key): self.assertEqual(self.post({key:val}).status_code,422)
        self.service.assert_not_called()
    def test_strict_boolean(self):
        for val in ['true',1,None]: self.assertEqual(self.post({'request_extended':val}).status_code,422)
        self.service.assert_not_called()
    def test_extended_forwarded(self):
        r=self.post({'request_extended':True}); self.assertEqual(r.status_code,200)
        self.assertTrue(self.service.return_value.plan.call_args.kwargs['request_extended'])
        self.assertFalse(r.json()['workload']['extended_granted'])
    def test_unaudited_plan_rejected(self):
        self.service.return_value.plan.return_value['audit']=None
        self.assertEqual(self.post().status_code,503)
    def test_authorization_flag_rejected(self):
        self.service.return_value.plan.return_value['registration_authorized']=True
        self.assertEqual(self.post().status_code,503)
    def test_solver_error_generic(self):
        self.service.return_value.plan.side_effect=RuntimeError('PRIVATE DB DETAILS')
        r=self.post(); self.assertEqual(r.status_code,503); self.assertNotIn('PRIVATE',r.text)
    def test_busy(self):
        self.route._solver_slots.acquire(); self.route._solver_slots.acquire()
        try: self.assertEqual(self.post().status_code,503); self.service.assert_not_called()
        finally: self.route._solver_slots.release(); self.route._solver_slots.release()
    def test_gpa_unavailable(self):
        p=self.service.return_value.plan.return_value; p.update(status='gpa_unavailable',audit=None)
        self.assertEqual(self.post().json()['status'],'gpa_unavailable')

if __name__=='__main__': unittest.main()
