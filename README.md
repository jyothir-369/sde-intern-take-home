# Alcovia AI Assistant Tool Layer

An HTTP service exposing 8 secure tool endpoints for the Alcovia AI assistant, enabling teens, parents, and coaches to query student data and execute authorized operations.

## Startup & Tests
- **Start Service**: `python app.py`
- **Run Tests**: `pytest test_app.py -v`

## HTTP Endpoints & Tools
- **Endpoints**: `GET /tools` (schemas), `POST /tools/<tool_name>` (execution), `POST /reset` (restore state).
- **The 8 Tools**:
  1. `list_students` — List students accessible to the caller.
  2. `get_roadmap` — Retrieve student goals and milestones.
  3. `list_sessions` — List sessions sorted chronologically (`upcoming` or `past`).
  4. `get_progress` — Get progress entries within a normalized date range.
  5. `search_faqs` — Search public program knowledge base FAQs.
  6. `reschedule_session` — Move an upcoming session enforcing policies.
  7. `escalate_to_coach` — Create an assigned coach task (parents only).
  8. `log_feedback` — Record feedback or complaints securely.

## Dataset Findings & Explicit Decisions
- **Authoritative Clock**: Uses `meta.json` (`now`) as the absolute system clock for all temporal and monthly calculations.
- **Rescheduling & Policies (F002 vs F017)**: Prefers newer F017 policy over F002. Enforces $\ge$12 hours advance notice, max 3 successful reschedules per student per calendar month, and strict IST winter-break blackout dates (December 30 through January 3).
- **Real-World Data Anomalies**: Accommodates shared parent-student relationships (e.g., multiple parents linked to `ST008`), inconsistent date formats (normalized via robust parsing), leading whitespace in student names (`ST011`), and duplicate session IDs (`S057`, which fail closed to prevent ambiguity).
- **Privacy & Security**: Protects sensitive internal fields (`internal_note`, `mentor_id`, `logged_by`) and excludes internal-only FAQs (`audience: internal`) for external callers. Enforces strict server-side RBAC and `additionalProperties: false` schema validation.
- **Auditing & Immutability**: Appends only successful actions to `actions_log.jsonl` with minimal privacy-safe metadata (`tool`, `student_id`, `session_id`, `success`, `timestamp`). Failed actions leave all application datasets and action logs strictly unchanged.
