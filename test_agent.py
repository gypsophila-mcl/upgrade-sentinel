import unittest, json, urllib.error
from unittest.mock import patch
from agent import analyze,parse,evidence,demo,gateway
class TestAgent(unittest.TestCase):
    def test_demo(self):
        r=analyze(*demo()); self.assertEqual(len(r['changes']),4); self.assertEqual(len(r['conflicts']),1); self.assertEqual(r['warnings'],[])
    def test_windows_bom(self):
        before,after=demo(); self.assertEqual(analyze("\ufeff"+before,"\ufeff"+after),analyze(before,after))
    def test_depth(self):
        deps,w=parse('+- a:b:jar:1:compile\n|  \\- x:y:test-jar:tests:2:test')
        self.assertFalse(w);self.assertTrue(deps[0].direct);self.assertFalse(deps[1].direct);self.assertEqual(deps[1].key,'x:y:test-jar:tests')
    def test_bad(self):
        self.assertTrue(parse('+- x:y:jar:no-scope\n|  \\- a:b:jar:1:compile')[1])
    def test_added(self):
        r=analyze('m:a:jar:1\n+- a:b:jar:1:compile','m:a:jar:2\n+- a:b:jar:1:compile\n\\- x:y:jar:2:test')
        self.assertEqual(r['changes'][0]['flags'],['added'])
    def test_conflict(self):
        r=analyze('m:a:jar:1\n+- a:b:jar:1:compile','m:a:jar:2\n+- a:b:jar:1:compile\n\\- a:b:jar:2:compile')
        self.assertEqual(r['conflicts'][0]['conflicting'],['1','2'])
    def test_missing(self):
        self.assertEqual(evidence('x:y:jar','1')['status'],'missing')
    def test_offline(self):
        self.assertEqual(evidence('org.springframework.boot:spring-boot:jar','3.2.0')['status'],'unverified_candidate')
    @patch('agent.fetch_release',side_effect=urllib.error.HTTPError('http://example',404,'Not found',None,None))
    def test_missing_remote(self,_):
        self.assertEqual(evidence('org.springframework.boot:spring-boot:jar','3.2.0','http://sprite.internal/v1/gateway/github')['status'],'missing')
    @patch('agent.subprocess.run')
    def test_gateway(self,m):
        m.return_value.stdout=json.dumps({'match':'connected','connector':{'gateway_base_url':'http://sprite.internal/v1/gateway/github/abc'}})
        self.assertEqual(gateway(),'http://sprite.internal/v1/gateway/github/abc')
        m.return_value.stdout=json.dumps({'match':'restricted'})
        with self.assertRaises(RuntimeError):gateway()
    def test_unchanged(self):
        t='m:a:jar:1\n+- a:b:jar:1:compile';self.assertEqual(analyze(t,t)['changes'],[]);self.assertEqual(analyze(t,t)['status'],'review_required')
    def test_multimodule_blocks(self):
        b,a=demo();r=analyze(b+b,a)
        self.assertEqual(r["status"],"blocked");self.assertEqual(r["changes"],[])
    def test_empty_blocks(self):
        self.assertEqual(analyze("",demo()[1])["status"],"blocked")
    def test_module_mismatch(self):
        b,a=demo();self.assertEqual(analyze(b,a.replace("demo:inventory","demo:other"))["status"],"blocked")
    def test_partial_blocks(self):
        b,a=demo();self.assertEqual(analyze(b+"\n|   bad +- junk",a)["status"],"blocked")
    def test_missing_root_blocks(self):
        self.assertEqual(analyze("+- x:y:jar:1:compile","+- x:y:jar:2:compile")["status"],"blocked")
    @patch("agent.fetch_release")
    def test_invalid_no_connector(self,fetch):
        self.assertEqual(analyze("bad",demo()[1],"http://sprite.internal/v1/gateway/github")["status"],"blocked")
        fetch.assert_not_called()
    @patch("agent.fetch_release", side_effect=urllib.error.HTTPError("http://example",429,"rate",None,None))
    def test_rate_stop(self,fetch):
        r=analyze(*demo(),"http://sprite.internal/v1/gateway/github")
        self.assertEqual(r["evidence_calls"],1);fetch.assert_called_once()
        self.assertTrue(any(e["status"]=="not_attempted" for c in r["changes"] for e in c["evidence"]))
    def test_priority(self):
        r=analyze(*demo());self.assertIn("conflict",r["plan"][0]["why"])
    def test_existing_conflict(self):
        b,a=demo();r=analyze(a,a)
        self.assertEqual(r["changes"][0]["flags"],["existing_conflict"])
    def test_markup_blocked(self):
        b,a=demo();r=analyze(b,a.replace("2.16.0:runtime","<img>:runtime"))
        self.assertEqual(r["status"],"blocked")
if __name__=='__main__':unittest.main()
