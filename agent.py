"""Upgrade Sentinel. Read-only, deterministic Maven upgrade triage."""
import argparse, dataclasses, html, json, re, subprocess, urllib.request, urllib.parse
from collections import defaultdict
from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
MAX_BYTES=200000
MAX_NODES=600
MAX_DEPTH=48
EVIDENCE_BUDGET=6
COORD=re.compile(r"^[A-Za-z0-9_.+\-]+$")
ROOT_COORD=re.compile(r"^[A-Za-z0-9_.+\-]+:[A-Za-z0-9_.+\-]+:[A-Za-z0-9_.+\-]+:[A-Za-z0-9_.+\-]+$")
SCOPES={"compile","runtime","provided","test","system","import"}
TREE=re.compile(r"^((?:\|  |   )*)(?:\+- |\\- )(.*)$")
MAPPING={"com.fasterxml.jackson.core:jackson-databind":("FasterXML/jackson-databind","jackson-databind-{version}"),"org.springframework.boot:spring-boot":("spring-projects/spring-boot","v{version}"),"org.junit.jupiter:junit-jupiter-api":("junit-team/junit-framework","r{version}")}
@dataclasses.dataclass(frozen=True)
class Dep:
    key:str
    version:str
    scope:str
    path:tuple
    omitted:bool=False
    reason:str=""
    @property
    def direct(self): return len(self.path)==1

def parse(txt):
    deps=[]; warnings=[]; parents=[]; roots=[]
    if len(txt.encode())>MAX_BYTES: return [],["Snapshot exceeds input size limit"]
    for n,raw in enumerate(txt.splitlines(),1):
        line=re.sub(r"^\[(?:INFO|DEBUG|WARNING)\] ?","",raw).rstrip()
        m=TREE.match(line)
        if not m:
            if ROOT_COORD.fullmatch(line.strip()):
                roots.append(line.strip()); parents=[]
                if len(roots)>1: warnings.append(f"Line {n}: multiple module roots; analyze one module per snapshot")
            elif "+-" in line or "\\-" in line or any(x in line for x in ("├", "└", "│", "omitted for")):
                warnings.append(f"Line {n}: malformed/unsupported tree format")
            elif line.strip().startswith(("{","[ {","<dependency")) or re.fullmatch(r"[^ ]+:[^ ]+:[^ ]+:[^ ]+:(?:compile|runtime|provided|test|system|import)",line.strip()):
                warnings.append(f"Line {n}: unsupported structured input")
            continue
        depth=len(m[1])//3
        if depth>MAX_DEPTH or len(deps)>=MAX_NODES:
            warnings.append(f"Line {n}: snapshot exceeds node/depth budget"); break
        node=m[2]; omitted="omitted for" in node
        reason=node.partition(" - ")[2] if omitted else ""
        coords=node.lstrip("(").split(" ",1)[0].rstrip(")")
        parts=coords.split(":")
        if len(parts) not in (5,6) or parts[-1] not in SCOPES or not all(COORD.fullmatch(part) for part in parts):
            warnings.append(f"Line {n}: unsupported dependency coordinate"); continue
        if depth>len(parents): warnings.append(f"Line {n}: missing parent"); continue
        key=":".join(parts[:-2]); path=tuple(parents[:depth]+[key])
        deps.append(Dep(key,parts[-2],parts[-1],path,omitted,reason))
        parents=list(path)
    if not deps: warnings.append("No dependency nodes parsed. Use Maven dependency:tree -Dverbose output.")
    if txt.count("---") and len(roots)==0:
        warnings.append("Maven log lacks a module root; copy the complete single-module tree")
    if re.search(r"(?m)^\[INFO\].*BUILD FAILURE",txt): warnings.append("Maven build failed; snapshot may be incomplete")
    return deps,warnings

def major(version):
    match=re.match(r"^(\d+)(?:\.|$)",version)
    return match[1] if match else None
def gateway():
    info=json.loads(subprocess.run(["sprite-env","connectors","find","github"],capture_output=True,text=True,timeout=8,check=True).stdout)
    if info.get("match")!="connected": raise RuntimeError("GitHub connector not connected")
    url=info["connector"]["gateway_base_url"]
    p=urllib.parse.urlparse(url)
    if p.netloc not in {"sprite.internal","api.sprites.dev"} or p.scheme not in {"http","https"} or p.username or p.password or p.query or p.fragment or not p.path.startswith("/v1/gateway/"):
        raise RuntimeError("Unexpected connector gateway")
    return url.rstrip("/")
class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*a,**kw): return None
def fetch_release(base,repo,tag):
    endpoint=f"{base}/repos/{repo}/releases/tags/{urllib.parse.quote(tag,safe='')}"
    req=urllib.request.Request(endpoint,headers={"Accept":"application/vnd.github+json","User-Agent":"UpgradeSentinel/0.1"})
    with urllib.request.build_opener(NoRedirect()).open(req,timeout=5) as resp:
        result=json.loads(resp.read(1024*1024))
    expected=f"https://github.com/{repo}/releases/tag/"
    link=result.get("html_url","")
    if urllib.parse.unquote(link)!=expected+tag or result.get("tag_name")!=tag: raise ValueError("Unexpected release response")
    return {"status":"verified_connector","source":link,"title":str(result.get("name",""))[:160],"published_at":result.get("published_at"),"excerpt":str(result.get("body") or "")[:700]}
def evidence(key,version,base=None):
    pair=MAPPING.get(":".join(key.split(":")[:2]))
    if not pair: return {"status":"missing","reason":"No trusted repository mapping; verify upstream manually"}
    repo,template=pair; tag=template.format(version=version)
    if not re.fullmatch(r"[0-9A-Za-z_.+-]{1,80}",tag): return {"status":"missing","reason":"Unsupported tag"}
    candidate=f"https://github.com/{repo}/releases/tag/{urllib.parse.quote(tag,safe='')}"
    if not base: return {"status":"unverified_candidate","source":candidate,"reason":"Offline mode; link not verified in this run"}
    try: return fetch_release(base,repo,tag)
    except Exception as e: return {"status":"missing","source":candidate,"reason":type(e).__name__+(f" {e.code}" if isinstance(e,urllib.error.HTTPError) else "")+"; no release claims inferred"}
def analyze(before,after,base=None):
    before,after=before.removeprefix("\ufeff"),after.removeprefix("\ufeff")
    old,ow=parse(before); new,nw=parse(after)
    warnings=[f"before: {w}" for w in ow]+[f"after: {w}" for w in nw]
    roots=lambda txt: [line.strip().removeprefix("[INFO]").strip() for line in txt.splitlines() if ROOT_COORD.fullmatch(line.strip().removeprefix("[INFO]").strip())]
    br,ar=roots(before),roots(after)
    if len(br)!=1 or len(ar)!=1 or br[0].rsplit(":",1)[0]!=ar[0].rsplit(":",1)[0]:
        warnings.append("Snapshots must represent the same single Maven module")
    if warnings:
        return {"mode":"connector" if base else "offline","changes":[],"conflicts":[],"warnings":warnings,"status":"blocked","decision":"BLOCKED: invalid or ambiguous input; comparison was not performed","coverage":"Correct both snapshots before any evidence lookup.","plan":[{"priority":0,"action":"Recapture the complete tree for one module in the same text format","why":"Input cannot support a reliable comparison","state":"blocked"}],"evidence_calls":0}
    buckets=[defaultdict(list),defaultdict(list)]
    for deps,bucket in zip((old,new),buckets):
        for d in deps: bucket[d.key].append(d)
    changes=[]; conflicts=[]
    for key in sorted(buckets[0].keys()|buckets[1].keys()):
        a,b=[bucket.get(key,[]) for bucket in buckets]
        av,bv=[{d.version for d in x if not d.omitted} for x in (a,b)]
        sa,sb=[{d.scope for d in x if not d.omitted} for x in (a,b)]
        pa,pb=[{d.path for d in x if not d.omitted} for x in (a,b)]
        conflict=lambda x: sorted({d.version for d in x if d.omitted and "conflict" in d.reason}|({d.version for d in x if not d.omitted} if len({d.version for d in x if not d.omitted})>1 else set()))
        ca,cb=conflict(a),conflict(b)
        if cb: conflicts.append({"artifact":key,"selected":sorted(bv),"conflicting":cb,"before":ca})
        flags=[]; checks=[]
        if not av and bv: flags.append("added")
        if av and not bv: flags.append("removed")
        if av and bv and av!=bv: flags.append("version_changed")
        if av and bv and sa!=sb: flags.append("scope_changed")
        if av and bv and pa!=pb: flags.append("path_changed")
        if ca!=cb: flags.append("conflict_changed")
        if not flags and cb: flags.append("existing_conflict")
        if not flags: continue
        critical=bool(cb) or ("version_changed" in flags and (None in {major(v) for v in av|bv} or len({major(v) for v in av|bv})>1)) or "scope_changed" in flags
        if cb: checks.append("Inspect dependency mediation with mvn dependency:tree -Dverbose; verify runtime classpath")
        if "version_changed" in flags: checks.append("Review official release/migration notes; run affected module tests")
        if "scope_changed" in flags: checks.append("Check runtime packaging and integration tests for missing classes")
        if "removed" in flags: checks.append("Check direct imports and integration tests before removal")
        if "added" in flags: checks.append("Review necessity and licenses; run dependency convergence")
        if "path_changed" in flags: checks.append("Review parent path/BOM or exclusions")
        ev=[]
        changes.append({"artifact":key,"flags":flags,"risk":"HIGH" if critical else "REVIEW","before":sorted(av),"after":sorted(bv),"before_scope":sorted(sa),"after_scope":sorted(sb),"before_paths":[list(p) for p in sorted(pa)],"after_paths":[list(p) for p in sorted(pb)],"before_direct":any(d.direct and not d.omitted for d in a),"after_direct":any(d.direct and not d.omitted for d in b),"evidence":ev,"checks":checks})
    # Prioritize conflict, high risk, direct dependency changes, then review.
    changes.sort(key=lambda c:(not any(x["artifact"]==c["artifact"] for x in conflicts),c["risk"]!="HIGH",not(c["before_direct"] or c["after_direct"]),c["artifact"]))
    used=0; stopped=False; plan=[]
    for rank,c in enumerate(changes,1):
        reasons=[]
        if any(x["artifact"]==c["artifact"] for x in conflicts): reasons.append("version mediation conflict")
        if "scope_changed" in c["flags"]: reasons.append("classpath scope changed")
        if c["risk"]=="HIGH" and "version_changed" in c["flags"]: reasons.append("potential compatibility break")
        if c["before_direct"] or c["after_direct"]: reasons.append("direct dependency")
        if not reasons: reasons.append("transitive graph change")
        for v in (c["after"] if c["before"]!=c["after"] else []):
            mapped=":".join(c["artifact"].split(":")[:2]) in MAPPING
            if base and mapped and (used>=EVIDENCE_BUDGET or stopped):
                ev={"status":"not_attempted","reason":"Connector request budget or failure stop reached"}
            else:
                if base and mapped: used+=1
                ev=evidence(c["artifact"],v,base)
                if base and mapped and ev["status"]=="missing" and any(x in ev.get("reason","") for x in ("Timeout","URLError","HTTPError 403","HTTPError 429")): stopped=True
            c["evidence"].append(ev)
        c["reason"]="; ".join(reasons)
        missing=any(e["status"]!="verified_connector" for e in c["evidence"])
        plan.append({"priority":rank,"artifact":c["artifact"],"action":"; ".join(c["checks"]),"why":c["reason"]+("; release evidence not verified" if missing else ""),"state":"awaiting_human_review"})
    if not plan:
        plan=[{"priority":1,"action":"Confirm snapshot completeness and run normal regression tests","why":"No parsed changes do not prove upgrade compatibility","state":"awaiting_human_review"}]
    return {"mode":"connector" if base else "offline","status":"review_required","changes":changes,"conflicts":conflicts,"warnings":[],"decision":"HOLD: human review required; inputs are read only","coverage":"Tree snapshots only, not POM semantics, security advisories, or binary compatibility","plan":plan,"evidence_calls":used,"evidence_budget":EVIDENCE_BUDGET,"stop_condition":"Connector budget reached or network/authorization error: defer remaining evidence. Never run commands, edit POMs or approve changes."}
ROOT=Path(__file__).parent
def demo(): return [(ROOT/"examples"/n).read_text() for n in ("before.txt","after.txt")]
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--before");p.add_argument("--after");p.add_argument("--demo",action="store_true");p.add_argument("--connector",action="store_true");p.add_argument("--serve",type=int);p.add_argument("--bind",default="127.0.0.1")
    a=p.parse_args(); base=gateway() if a.connector else None
    if a.serve:
        serve(a.serve,base,a.bind);return
    if not a.demo and not(a.before and a.after): p.error("provide --demo or both --before and --after")
    before,after=demo() if a.demo else (Path(a.before).read_text(encoding="utf-8-sig"),Path(a.after).read_text(encoding="utf-8-sig"))
    print(json.dumps(analyze(before,after,base),indent=2))
def serve(port,base,bind="127.0.0.1"):
    class Handler(BaseHTTPRequestHandler):
        def setup(self):
            super().setup()
            self.connection.settimeout(8)
        def security(self):
            self.send_header("X-Content-Type-Options","nosniff")
            self.send_header("Cache-Control","no-store")
            self.send_header("Content-Security-Policy","default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; connect-src 'self'; base-uri 'none'; frame-ancestors 'none'; form-action 'none'")
        def json_response(self,report,status=200):
            body=json.dumps(report).encode()
            self.send_response(status);self.security()
            self.send_header("Content-Type","application/json");self.send_header("Content-Length",str(len(body)));self.end_headers();self.wfile.write(body)
        def do_GET(self):
            if self.path!="/": self.send_error(404);return
            s=(ROOT/"index.html").read_text()
            b,a=demo();s=s.replace("__BEFORE__",html.escape(b)).replace("__AFTER__",html.escape(a)).replace("__MODE__","Live connector" if base else "Offline / no verified evidence")
            self.send_response(200);self.security();self.send_header("Content-Type","text/html; charset=utf-8"); self.end_headers();self.wfile.write(s.encode())
        def do_POST(self):
            if self.path!="/analyze": self.send_error(404);return
            try:
                if self.headers.get("Transfer-Encoding") or len(self.headers.get_all("Content-Length") or [])!=1: self.send_error(400,"Unsupported request framing");return
                if self.headers.get_content_type()!="application/json": self.send_error(415,"JSON required");return
                origin=self.headers.get("Origin")
                if origin and urllib.parse.urlsplit(origin).netloc!=self.headers.get("Host"): self.send_error(403,"Cross-origin request denied");return
                n=int(self.headers["Content-Length"])
                if n>MAX_BYTES: self.send_error(413,"Input too large");return
                if n<=0: raise ValueError("Input size")
                raw=self.rfile.read(n)
                if len(raw)!=n: raise ValueError("Incomplete body")
                data=json.loads(raw); b,a=data["before"],data["after"]
                if not isinstance(b,str) or not isinstance(a,str): raise ValueError("Input type")
                report=analyze(b,a,base)
                self.json_response(report,422 if report["status"]=="blocked" else 200)
            except (ValueError,KeyError,TypeError,UnicodeError,TimeoutError): self.send_error(400,"Invalid input")
    ThreadingHTTPServer((bind,port),Handler).serve_forever()
if __name__=="__main__": main()
