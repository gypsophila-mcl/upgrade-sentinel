"""Exercise actual localhost service. No network beyond loopback."""
import contextlib
import json
import socket
import subprocess
import sys
import time
import unittest
from urllib.request import urlopen, Request
from urllib.error import HTTPError
from agent import demo, MAX_BYTES

class HTTPTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with socket.socket() as s:
            s.bind(("127.0.0.1",0)); cls.port=s.getsockname()[1]
        cls.base=f"http://127.0.0.1:{cls.port}"
        cls.proc=subprocess.Popen([sys.executable,"agent.py","--serve",str(cls.port)],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        for _ in range(40):
            try:
                with urlopen(cls.base,timeout=.2) as response:response.read()
                return
            except OSError:time.sleep(.05)
        cls.tearDownClass()
        raise RuntimeError("Local test server did not start")
    @classmethod
    def tearDownClass(cls):
        cls.proc.terminate();cls.proc.wait(timeout=5)
    def post(self,body,content_type="application/json",**headers):
        if not isinstance(body,bytes):body=json.dumps(body).encode()
        req=Request(self.base+"/analyze",data=body,headers={"Content-Type":content_type,**headers})
        try:
            with urlopen(req,timeout=3) as r:return r.status,r.read()
        except HTTPError as e:return e.code,e.read()
    def test_demo_http(self):
        b,a=demo();code,raw=self.post({"before":b,"after":a})
        r=json.loads(raw);self.assertEqual(code,200);self.assertEqual(len(r["changes"]),4);self.assertEqual(r["status"],"review_required")
    def test_invalid_returns_blocked(self):
        code,raw=self.post({"before":"","after":"<script>alert(1)</script>"})
        self.assertEqual(code,422);self.assertEqual(json.loads(raw)["status"],"blocked")
    def test_limit(self):
        code,_=self.post(b"x"*(MAX_BYTES+1))
        self.assertEqual(code,413)
    def test_content_type(self):
        self.assertEqual(self.post(b"{}",content_type="text/plain")[0],415)
    def test_cross_origin_denied(self):
        self.assertEqual(self.post(b"{}",Origin="http://example.invalid")[0],403)
    def test_security_headers_and_text_rendering(self):
        with urlopen(self.base) as r:
            self.assertEqual(r.headers["X-Content-Type-Options"],"nosniff")
            self.assertIn("frame-ancestors 'none'",r.headers["Content-Security-Policy"])
            html=r.read().decode()
        self.assertIn(".textContent=text",html)
        self.assertNotIn(".innerHTML",html)
        self.assertNotIn("document.write",html)
if __name__=="__main__":unittest.main()
