# Alcovia AI Assistant Tool Layer

## Overview

HTTP service exposing 8 tool endpoints for the Alcovia AI assistant, enabling teens, parents, and coaches to query student data and take authorized actions securely. Enforces strict role-based access control, privacy protection, robust rescheduling policy rules, minimized privacy-safe action logging, and schema enforcement.

## Architecture & Endpoints

- **`GET /tools`**: Returns the list of all 8 tools with name, description, and JSON schema.
- **`POST /tools/<tool_name>`**: Executes a tool call with `caller_id`, `role`, and `args`. Enforces JSON validity, required fields, and strict `additionalProperties: false`.
- **`POST /reset`**: Restores original datasets from `data/` and clears `actions_log.jsonl`.

## The 8 Tools

1. **`list_students`**: List accessible students (optional case-insensitive `name` filter).
2. **`get_roadmap`**: Goals and milestones for an authorized student.
3. **`list_sessions`**: Student sessions sorted chronologically, optionally filtered by status (`upcoming` or `past`).
4. **`get_progress`**: Progress entries in a date range (`from`, `to`, inclusive, normalized to YYYY-MM-DD).
5. **`search_faqs`**: Search program FAQs by query string (excludes internal FAQs for external callers).
6. **`reschedule_session`**: Move an upcoming session to a new timezone-aware ISO datetime (parent/coach only).
7. **`escalate_to_coach`**: Create a task for a student's assigned coach (parent only).
8. **`log_feedback`**: Record feedback or a complaint about a student (teen for self, parents/coaches for assigned students).

## Authorization & Privacy

- **Role-Based Access Control (RBAC)**: Enforced server-side (`teen`, `parent`, `coach`) to prevent cross-student data leaks.
- **Strict Serialization**: Internal fields (`internal_note`, `mentor_id`, `logged_by`) and internal FAQ entries (`audience: internal`) are stripped and never exposed.
- **Duplicate Session ID Resolution**: Session IDs are resolved before student authorization; ambiguous duplicate session IDs (e.g., `S057`) fail closed immediately with `400 invalid_request`.
- **Minimized Action Log**: Successful action calls append only minimum audit fields (`tool`, `student_id`, `session_id`, `success`, `timestamp`) to `actions_log.jsonl`, keeping logs privacy-safe without storing feedback text, escalation summaries, or response payloads.

## Rescheduling Policy & Assumptions

- **Conflict Resolution (F002 vs F017)**: FAQ F017 supersedes F002. Enforced rules:
  1. **Notice**: At least 12 hours' notice required before existing session start time relative to `meta.json`'s `now`.
  2. **Monthly Limit**: Maximum 3 successful reschedules per student per calendar month according to `meta.json`'s `now`. Failed attempts are not counted.
  3. **Winter Break**: Requested datetimes are converted to `Asia/Kolkata` IST before checking inclusive winter break dates (December 30 through January 3).
  4. **Past Datetimes**: Existing session start times and new session datetimes must be in the future relative to `now`.
  5. **Status Checks**: Completed or cancelled sessions cannot be rescheduled.
  6. **State Immutability**: Failed actions never mutate data or append action-log entries.

## Startup Instructions (PowerShell)

To start the service locally:

```powershell
python app.py
```

To run the test suite:

```powershell
pytest test_app.py -v
```
