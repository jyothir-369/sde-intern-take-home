# Alcovia SDE Intern Take-Home: AI Assistant Tool Layer

## Overview

HTTP service exposing 8 tool endpoints for the Alcovia AI assistant, enabling teens, parents, and coaches to query student data and take authorized actions securely. Enforces strict role-based access control, privacy protection, and maintains an auditable JSONL action log.

## API & Endpoints

- **`GET /tools`**: Returns list of all 8 tools with name, description, and JSON schema.
- **`POST /tools/<tool_name>`**: Executes a tool call with `caller_id`, `role`, and `args`.
- **`POST /reset`**: Restores original datasets from `data/` and clears `actions_log.jsonl`.

## The 8 Tools

1. `list_students`: List accessible students (optional name filter).
2. `get_roadmap`: Goals and milestones for a student.
3. `list_sessions`: Student sessions (optional status filter: `upcoming`, `past`).
4. `get_progress`: Progress entries in a date range (`from`, `to`).
5. `search_faqs`: Search program FAQs by query.
6. `reschedule_session`: Move a session to a new datetime (parent/coach only; requires timezone-aware ISO datetime).
7. `escalate_to_coach`: Create a task for a student's coach (parent only).
8. `log_feedback`: Record feedback/complaint.

## Key Design Decisions & Assumptions

1. **Privacy Enforcement**: Explicit serializers strip internal fields (`internal_note`, `mentor_id`, `logged_by`) from responses and action logs. Internal FAQs (`audience: internal`) are excluded for all external callers.
2. **Date & Time Handling**: All timestamps use timezone-aware datetime comparisons against `meta.json` (`NOW_STR`). Naive datetime inputs are rejected with `400 invalid_request`. Dates in progress logs and queries are normalized; DD/MM/YYYY dates (e.g. `07/12/2026`, `09/11/2026`) are correctly interpreted as day/month/year.
3. **Robust Type Validation**: Request bodies and `args` are strictly validated; malformed JSON, arrays, non-object arguments, and null values return structured `400 invalid_request` responses.
4. **Rescheduling Policy Ambiguity**: FAQ F002 specifies 24 hours' notice and up to 2 sessions/month, whereas FAQ F017 specifies 12 hours' notice and up to 3 sessions/month. The tool layer performs technical rescheduling when authorized, leaving business policy rule enforcement to the model/system.
5. **Action Persistence**: Action tool calls are logged to `actions_log.jsonl`, and state changes persist across calls. Failed calls do not modify state or action logs.

## Setup and Running

```powershell
python app.py
```
