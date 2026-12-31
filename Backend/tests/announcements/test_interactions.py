import unittest
from unittest.mock import MagicMock, patch
from fastapi import HTTPException
from announcements import attachments as a, interactions as i, service as s

class A4Tests(unittest.TestCase):
    def setUp(self): self.c=MagicMock()
    def reject(self,status,fn,*args):
        with self.assertRaises(HTTPException) as e: fn(*args)
        self.assertEqual(e.exception.status_code,status)
    def test_pdf(self): self.assertEqual(a.validate_file('a.pdf','application/pdf',b'%PDF-1.4'),('a.pdf','document'))
    def test_png(self): self.assertEqual(a.validate_file('a.png','image/png',b'\x89PNG\r\n\x1a\n'),('a.png','image'))
    def test_jpeg(self): self.assertEqual(a.validate_file('a.jpeg','image/jpeg',b'\xff\xd8\xff'),('a.jpeg','image'))
    def test_invalid_signature(self): self.reject(415,a.validate_file,'a.pdf','application/pdf',b'bad')
    def test_empty_file(self): self.reject(413,a.validate_file,'a.pdf','application/pdf',b'')
    def test_large_file(self): self.reject(413,a.validate_file,'a.pdf','application/pdf',b'x'*(a.MAX_BYTES+1))
    def test_executable(self): self.reject(415,a.validate_file,'a.exe','application/octet-stream',b'MZ')
    def test_wrong_extension(self): self.reject(422,a.validate_file,'a.exe','application/pdf',b'%PDF-1.4')
    def test_traversal(self): self.reject(422,a.filename,'../a.pdf')
    def test_header_injection(self): self.reject(422,a.filename,'a\r\n.pdf')
    def test_link(self): self.assertEqual(a.validate_link('Course','https://example.org/a'),('Course','https://example.org/a'))
    def test_http(self): self.reject(422,a.validate_link,'Course','http://example.org')
    def test_javascript(self): self.reject(422,a.validate_link,'Course','javascript:alert(1)')
    def test_credentials(self): self.reject(422,a.validate_link,'Course','https://user@example.org')
    def test_missing_host(self): self.reject(422,a.validate_link,'Course','https:///abc')
    def test_download_headers(self):
        h=a.download_headers('a.pdf','application/pdf'); self.assertTrue(h['Content-Disposition'].startswith('attachment')); self.assertEqual(h['X-Content-Type-Options'],'nosniff')
    @patch.object(s,'owner_post',return_value={'status':'published'})
    def test_published_attachment_immutable(self,m): self.reject(409,a.editable,self.c,'u','i',1)
    @patch.object(s,'one',return_value={'n':5,'bytes':0})
    def test_attachment_count_limit(self,m): self.reject(413,a.quota,self.c,1,1)
    @patch.object(s,'one',return_value={'n':2,'bytes':a.MAX_TOTAL})
    def test_attachment_total_limit(self,m): self.reject(413,a.quota,self.c,1,1)
    @patch.object(s,'student_post',side_effect=HTTPException(404,'Not found'))
    def test_hidden_file(self,m): self.reject(404,a.get_file,self.c,'u',1,2,'student'); self.c.execute.assert_not_called()
    @patch.object(s,'student_post',side_effect=HTTPException(404,'Not found'))
    def test_hidden_interaction(self,m): self.reject(404,i.set_interaction,self.c,'u',1,'liked',True); self.c.execute.assert_not_called()
    def test_invalid_interaction(self): self.reject(422,i.set_interaction,self.c,'u',1,'arbitrary',True)
    def test_invalid_boolean(self): self.reject(422,i.set_interaction,self.c,'u',1,'liked','true')
    @patch.object(s,'rows',side_effect=[[],[],[]])
    def test_empty_interaction_defaults(self,m):
        p=i.enrich(self.c,'u',[{'post_id':1}])[0]; self.assertEqual(p['like_count'],0); self.assertFalse(p['is_read']); self.assertEqual(p['attachments'],[])
    @patch.object(s,'rows',side_effect=[[{'post_id':1,'is_saved':True}], [{'post_id':1,'like_count':2}], [{'post_id':1,'attachment_id':4}]])
    def test_metadata(self,m):
        p=i.enrich(self.c,'u',[{'post_id':1}])[0]; self.assertTrue(p['is_saved']); self.assertEqual(p['like_count'],2); self.assertEqual(p['attachments'][0]['attachment_id'],4)
    @patch.object(s,'owner_post',side_effect=HTTPException(404,'Not found'))
    def test_private_statistics(self,m): self.reject(404,i.statistics,self.c,'u',1)
