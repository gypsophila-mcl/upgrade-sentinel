# Live execution evidence

Recorded results, 2026-12-28 UTC / 2026-12-29 UTC+8, on a private Fly.io Sprite.

- 27/27 unit and HTTP tests passed on the Sprite, Python 3.14.8.
- GitHub connector discovery returned connected, OAuth scope read:user. The access policy limits the project Sprite by name prefix and three public release-tag endpoint families.
- The synthetic before/after trees include a change in Spring Boot 2.x to 3.x, a Jackson runtime scope and version mediation conflict, and a changed transitive dependency.
- The connector run reports 4 changed artifacts, 3 high-risk rows, 1 conflict and 3 evidence requests.
- Spring Boot and JUnit return verified release metadata. Jackson response is HTTP 404; Spring Core lacks a trusted mapping. Neither is treated as verified.
- Result: HOLD for human review, not automatically approved.
- The accompanying video is an annotated replay of these actual stored execution results, not a live screen recording.
- AI assistance: ChatGPT helped design, implement, test and prepare the submission with the entrant's approval. No employer data was used.

Run `python agent.py --connector --demo` from an authorized Sprite to reproduce. Offline mode remains usable without credentials.
