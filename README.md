# Upgrade Sentinel
Maven upgrade triage agent for the Fly.io Hack-mas developer challenge. Read-only; no model key, no automatic modifications or commands on user projects. New implementation built during contest on Dec 28, 2026.

## Quick replay (Python 3.10+)
```sh
python -m unittest -v
python agent.py --demo
python agent.py --serve 8080
# visit http://127.0.0.1:8080
```
Both files in examples are synthetic, with real library versions to illustrate risks. The example finds four changed artifacts, three high-risk rows and one mediation conflict. Candidate links to upstream release pages are not claims of a successful connector lookup. 3 example target release landing pages were checked separately in public research:
- https://github.com/spring-projects/spring-boot/releases/tag/v3.2.0
- https://github.com/FasterXML/jackson-databind/releases/tag/jackson-databind-2.16.0
- https://github.com/junit-team/junit-framework/releases/tag/r5.10.1
Spring Framework release evidence intentionally unresolved; all mappings are allow-listed, not blindly inferred from library names.

For a real module, capture `mvn dependency:tree -Dverbose` from both revisions (the agent does not run Maven). One module per snapshot; no multi-module aggregation, no nonstandard Maven tree formats. Classifier-aware identities; version major change is an heuristic not a compatibility judgment. Report distinguishes resolved and omitted-for-conflict versions, scope and paths, and direct/transitive changes; scope or conflict changes are high risk. It flags missing evidence; it never declares an upgrade safe. POM semantics, CVE databases and binary compatibility not checked.

## Fly Sprites connector run
Reference: https://docs.fly.io/sprites/concepts/connectors
With an already authorized private Sprite, configure only a least-privilege GitHub connector that can GET public upstream release routes; do not grant writes or private-repository access. Restrict Sprite access. In the Sprite, use `sprite-env connectors find github`; the agent reads only the discovered gateway base URL. No access tokens ever enter the process, source or report. It issues only allow-listed GET /repos/{owner}/{repo}/releases/tags/{tag} requests, does not follow redirects, rejects unexpected responses, and marks errors as missing evidence.
```sh
python agent.py --connector --demo > live-report.json
python agent.py --connector --serve 8080 --bind 0.0.0.0
```
Run live UI only on a private Sprite with access restricted. For a required demonstration, use synthetic inputs, capture report and then stop the service to avoid spend. Public service and publication require owner consent. On Dec 29, 2026 (UTC+8), the private Sprite replay passed all 27 unit/HTTP tests. The live GitHub connector reported connected; three bounded calls returned two verified official release records (Spring Boot v3.2.0 and JUnit r5.10.1) and one HTTP 404 for Jackson Databind. Spring Core has no trusted mapping in this prototype. The actual result is in examples/live-report.json; the decision remains HOLD for human review. No credentials or private repositories were accessed.

### Bounded autonomous planner and input safety
This is a **deterministic rules-based agent**, not an LLM-powered assistant. It automatically validates snapshots, identifies differences, prioritizes conflicts/high-risk/direct changes, spends at most six connector requests per analysis, stops on a network/authorization/rate-limit failure, and produces a prioritized approval-required checklist with reasons. Each report distinguishes review-required and blocked states. Nothing is automatically executed or accepted; remaining evidence is deferred when the budget is reached. A local offline run uses no service or model credits.

Both snapshots must include one matching Maven module root and at least one supported dependency node. Empty, malformed, multi-module, mismatched-module, or over-budget snapshots block comparison and perform zero connector lookups. The HTTP endpoint requires JSON, rejects cross-origin browser requests and unsupported framing, limits the body to 200,000 bytes, and sends a 422 blocked result rather than a misleading success. Input and upstream release content are rendered through DOM text nodes rather than interpreted as HTML; candidate links are limited to trusted GitHub release URLs. Private demo only; do not expose a general shared network service or treat these controls as comprehensive web security.

The test suite includes actual local HTTP tests (GET, POST, bad input, 413 body limit, 415 content type, cross-origin denial and security headers/text-only rendering assertion). These tests are not a full browser security audit; the separate live connector run described above verifies two upstream release records.

## Windows / PowerShell quick workflow

A runtime `NoSuchFieldError` or `NoSuchMethodError` can be caused by incompatible resolved dependency versions, but a tree difference alone does not prove that diagnosis. Reproduce on a safe test branch, save verbose trees from the same module before and after an intentional upgrade, and compare with `Upgrade Sentinel`:

```powershell
# Run each command from the same module, on the corresponding version.
mvn dependency:tree -Dverbose "-Dstyle.color=never" | Out-File -Encoding utf8 before.txt
# Switch to your upgrade branch, then capture the second tree:
mvn dependency:tree -Dverbose "-Dstyle.color=never" | Out-File -Encoding utf8 after.txt
# Optional inspection, native to PowerShell (rather than grep):
Select-String -Path before.txt,after.txt -Pattern 'omitted for conflict|pdfbox|tika'
```

Use the CLI or local web page as described above. The bundled examples are synthetic and safe to demonstrate; do not upload internal project dependency trees to a public demo. Treat a suspected linkage risk as a prompt to check dependency mediation, packaged runtime classpath and the affected integration smoke test, not a proven cause or automatic fix.

## License
Apache-2.0. Copyright 2026 Ma CangLong.
