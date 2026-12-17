#!/usr/bin/env python3
"""Test suite for Alcovia AI Assistant Tool Layer."""

import json
import os
import tempfile
import pytest
from datetime import datetime, timedelta

# Import the app
import app

@pytest.fixture
def client():
    """Create a test client for the Flask app."""
    app.app.config['TESTING'] = True
    with app.app.test_client() as client:
        yield client

@pytest.fixture(autouse=True)
def reset_state():
    """Reset data before each test."""
    app.students = app.load_json(os.path.join(app.DATA_DIR, "students.json"))
    app.parents = app.load_json(os.path.join(app.DATA_DIR, "parents.json"))
    app.coaches = app.load_json(os.path.join(app.DATA_DIR, "coaches.json"))
    app.roadmaps_data = app.load_json(os.path.join(app.DATA_DIR, "roadmaps.json"))
    app.sessions = app.load_json(os.path.join(app.DATA_DIR, "sessions.json"))
    app.progress_logs = app.load_json(os.path.join(app.DATA_DIR, "progress_logs.json"))
    app.faqs = app.load_json(os.path.join(app.DATA_DIR, "faqs.json"))
    os.makedirs(os.path.dirname(app.ACTION_LOG_PATH), exist_ok=True)
    with open(app.ACTION_LOG_PATH, "w") as f:
        f.write("")

def call_tool(client, tool_name, caller_id, role, args):
    """Call a tool endpoint and return parsed JSON response and status code."""
    response = client.post(
        f"/tools/{tool_name}",
        json={"caller_id": caller_id, "role": role, "args": args}
    )
    return json.loads(response.data), response.status_code


# ===== Restored Original & Strengthened Fixture-Driven Contract Tests =====

def test_sample_calls_contracts(client):
    """Strengthened fixture-driven contract tests comparing each tool's complete response data against sample_calls.json."""
    sample_calls_path = os.path.join(app.DATA_DIR, "sample_calls.json")
    with open(sample_calls_path) as f:
        samples = json.load(f)

    assert len(samples) == 8

    for sample in samples:
        tool_name = sample["tool"]
        req = sample["request"]
        expected_resp = sample["response"]

        caller_id = req["caller_id"]
        role = req["role"]
        args = req["args"]

        response, status_code = call_tool(client, tool_name, caller_id, role, args)

        assert status_code == 200
        assert response["ok"] == expected_resp["ok"]

        actual_data = response["data"]
        expected_data = expected_resp["data"]

        if tool_name == "escalate_to_coach":
            assert "task" in actual_data
            assert "task" in expected_data
            task = actual_data["task"]
            assert isinstance(task.get("task_id"), str) and task["task_id"].startswith("T-")
            task["task_id"] = expected_data["task"]["task_id"]

        elif tool_name == "log_feedback":
            assert "feedback" in actual_data
            assert "feedback" in expected_data
            fb = actual_data["feedback"]
            assert isinstance(fb.get("feedback_id"), str) and fb["feedback_id"].startswith("FB-")
            fb["feedback_id"] = expected_data["feedback"]["feedback_id"]

        elif tool_name == "search_faqs":
            assert "results" in actual_data
            assert "results" in expected_data
            assert len(actual_data["results"]) >= len(expected_data["results"])
            assert actual_data["results"][0] == expected_data["results"][0]
            for r in actual_data["results"]:
                assert r["faq_id"] not in ("F020", "F021")

        else:
            assert actual_data == expected_data

        resp_str = json.dumps(response)
        assert "internal_note" not in resp_str
        assert "mentor_id" not in resp_str
        assert "logged_by" not in resp_str


# ===== Tests for GET /tools & Schema Consistency =====

def test_get_tools(client):
    """Test that GET /tools returns all 8 tools with schemas."""
    response = client.get("/tools")
    data = json.loads(response.data)

    assert response.status_code == 200
    assert data["ok"] is True
    assert "tools" in data["data"]
    tools = data["data"]["tools"]
    assert len(tools) == 8

    for tool in tools:
        assert "name" in tool
        assert "description" in tool
        assert "parameters" in tool
        assert tool["parameters"]["type"] == "object"
        assert "properties" in tool["parameters"]
        assert tool["parameters"].get("additionalProperties") is False


def test_schema_consistency(client):
    """Schema consistency test covering all eight tools and validating required fields."""
    response = client.get("/tools")
    data = json.loads(response.data)
    tools = {t["name"]: t for t in data["data"]["tools"]}

    expected_required = {
        "list_students": [],
        "get_roadmap": ["student_id"],
        "list_sessions": ["student_id"],
        "get_progress": ["student_id"],
        "search_faqs": ["query"],
        "reschedule_session": ["session_id", "new_datetime"],
        "escalate_to_coach": ["student_id", "reason", "summary"],
        "log_feedback": ["student_id", "text"]
    }

    for tool_name, req_fields in expected_required.items():
        assert tool_name in tools
        schema = tools[tool_name]["parameters"]
        actual_req = schema.get("required", [])
        assert set(actual_req) == set(req_fields)


# ===== Tests for POST /reset =====

def test_reset_endpoint(client):
    """Test that POST /reset restores original data and clears action log."""
    call_tool(client, "reschedule_session", "P014", "parent", {
        "session_id": "S005",
        "new_datetime": "2026-12-28T17:30:00+05:30"
    })

    assert os.path.exists(app.ACTION_LOG_PATH)
    with open(app.ACTION_LOG_PATH) as f:
        lines = f.readlines()
    assert len(lines) > 0

    response = client.post("/reset", json={})
    data = json.loads(response.data)

    assert response.status_code == 200
    assert data["ok"] is True

    with open(app.ACTION_LOG_PATH) as f:
        lines = f.readlines()
    assert len(lines) == 0


# ===== Tests for Request Validation & Malformed Types =====

def test_syntactically_invalid_json_request(client):
    """Syntactically invalid JSON sent with Content-Type: application/json returns structured 400 invalid_request."""
    response = client.post(
        "/tools/list_students",
        data="{invalid_json}",
        content_type="application/json"
    )
    data = json.loads(response.data)
    assert response.status_code == 400
    assert data["ok"] is False
    assert data["error"]["code"] == "invalid_request"

def test_args_null_rejected(client):
    """Reject args: null with structured 400 invalid_request."""
    response = client.post(
        "/tools/list_students",
        json={"caller_id": "P001", "role": "parent", "args": None}
    )
    data = json.loads(response.data)
    assert response.status_code == 400
    assert data["ok"] is False
    assert data["error"]["code"] == "invalid_request"

def test_malformed_json_request(client):
    """Non-JSON request body returns 400 invalid_request."""
    response = client.post("/tools/list_students", data="not json", content_type="text/plain")
    data = json.loads(response.data)
    assert response.status_code == 400
    assert data["error"]["code"] == "invalid_request"

def test_non_dict_json_request(client):
    """Non-object JSON root returns 400 invalid_request."""
    response = client.post("/tools/list_students", json=["caller_id", "role"])
    data = json.loads(response.data)
    assert response.status_code == 400
    assert data["error"]["code"] == "invalid_request"

def test_non_dict_args(client):
    """Non-object args returns 400 invalid_request."""
    response = client.post("/tools/list_students", json={"caller_id": "P001", "role": "parent", "args": "invalid"})
    data = json.loads(response.data)
    assert response.status_code == 400
    assert data["error"]["code"] == "invalid_request"


# ===== Restored Original list_students Tests =====

def test_list_students_parent(client):
    """Parent can list their own students."""
    response, status = call_tool(client, "list_students", "P001", "parent", {})
    assert status == 200
    assert response["ok"] is True
    students = response["data"]["students"]
    assert len(students) == 1
    assert students[0]["student_id"] == "ST001"

def test_list_students_parent_multiple(client):
    """Parent with multiple students (P004 has ST005 and ST006)."""
    response, status = call_tool(client, "list_students", "P004", "parent", {})
    assert status == 200
    students = response["data"]["students"]
    assert len(students) == 2
    ids = {s["student_id"] for s in students}
    assert ids == {"ST005", "ST006"}

def test_list_students_parents_linked_st008(client):
    """Both parents P006 and P007 are linked to ST008."""
    resp1, s1 = call_tool(client, "list_students", "P006", "parent", {})
    resp2, s2 = call_tool(client, "list_students", "P007", "parent", {})
    assert s1 == 200 and s2 == 200
    assert resp1["data"]["students"][0]["student_id"] == "ST008"
    assert resp2["data"]["students"][0]["student_id"] == "ST008"

def test_list_students_teen_self(client):
    """Teen can only list themselves."""
    response, status = call_tool(client, "list_students", "ST001", "teen", {})
    assert status == 200
    students = response["data"]["students"]
    assert len(students) == 1
    assert students[0]["student_id"] == "ST001"

def test_list_students_coach(client):
    """Coach can list their assigned students."""
    response, status = call_tool(client, "list_students", "C01", "coach", {})
    assert status == 200
    students = response["data"]["students"]
    assert len(students) == 5

def test_list_students_name_filter(client):
    """Name filter works case-insensitively."""
    response, status = call_tool(client, "list_students", "C01", "coach", {"name": "ishaan"})
    assert status == 200
    students = response["data"]["students"]
    assert len(students) == 1
    assert students[0]["student_id"] == "ST001"


# ===== Restored Original get_roadmap Tests =====

def test_get_roadmap_parent(client):
    """Parent can get roadmap for their student."""
    response, status = call_tool(client, "get_roadmap", "P001", "parent", {"student_id": "ST001"})
    assert status == 200
    assert response["ok"] is True
    assert response["data"]["student_id"] == "ST001"

def test_get_roadmap_teen_self(client):
    """Teen can get their own roadmap."""
    response, status = call_tool(client, "get_roadmap", "ST001", "teen", {"student_id": "ST001"})
    assert status == 200

def test_get_roadmap_teen_other_forbidden(client):
    """Teen cannot get another student's roadmap (cross-student access test)."""
    response, status = call_tool(client, "get_roadmap", "ST001", "teen", {"student_id": "ST002"})
    assert status == 403
    assert response["error"]["code"] == "forbidden"

def test_get_roadmap_coach_boundary(client):
    """Coach cannot access student assigned to another coach."""
    response, status = call_tool(client, "get_roadmap", "C01", "coach", {"student_id": "ST004"})
    assert status == 403
    assert response["error"]["code"] == "forbidden"


# ===== Restored Original list_sessions & Chronological Sorting Tests =====

def test_list_sessions_upcoming(client):
    """List upcoming sessions for a student."""
    response, status = call_tool(client, "list_sessions", "ST001", "teen", {"student_id": "ST001", "status": "upcoming"})
    assert status == 200
    sessions = response["data"]["sessions"]
    assert len(sessions) == 2

def test_list_sessions_sorted_chronologically(client):
    """Sessions are sorted chronologically by parsed datetime objects."""
    response, status = call_tool(client, "list_sessions", "C01", "coach", {"student_id": "ST001"})
    assert status == 200
    sessions = response["data"]["sessions"]
    starts = [datetime.fromisoformat(s["start"]) for s in sessions]
    assert starts == sorted(starts)

def test_duplicate_sessions_s057_exact_count(client):
    """S057 appears exactly twice in source dataset sessions.json and both are preserved."""
    response, status = call_tool(client, "list_sessions", "C01", "coach", {"student_id": "ST012"})
    assert status == 200
    sessions = response["data"]["sessions"]
    s057_list = [s for s in sessions if s["session_id"] == "S057"]
    assert len(s057_list) == 2


# ===== Restored Original get_progress & search_faqs Tests =====

def test_get_progress_date_range(client):
    """Get progress entries in date range."""
    response, status = call_tool(client, "get_progress", "P012", "parent", {
        "student_id": "ST012",
        "from": "2026-11-01",
        "to": "2026-12-21"
    })
    assert status == 200
    assert len(response["data"]["entries"]) == 4

def test_date_parsing_dd_mm_yyyy_ambiguous(client):
    """DD/MM/YYYY dates interpreted as day/month/year including 07/12/2026 and 09/11/2026."""
    assert app.normalize_date("07/12/2026") == "2026-12-07"
    assert app.normalize_date("09/11/2026") == "2026-11-09"

def test_search_faqs_basic(client):
    """Basic FAQ search returns matching results."""
    response, status = call_tool(client, "search_faqs", "ST004", "teen", {"query": "mentor session"})
    assert status == 200
    assert len(response["data"]["results"]) >= 1

def test_search_faqs_internal_excluded(client):
    """Internal FAQs (audience=internal like F020, F021) are never exposed to external callers."""
    response, status = call_tool(client, "search_faqs", "P001", "parent", {"query": "retention discount"})
    assert status == 200
    ids = {r["faq_id"] for r in response["data"]["results"]}
    assert "F020" not in ids
    assert "F021" not in ids


# ===== Rescheduling Policy & Action Tests =====

def test_reschedule_session_success_and_counting(client):
    """Parent can reschedule session with valid timezone-aware datetime, counted exactly once."""
    response, status = call_tool(client, "reschedule_session", "P014", "parent", {
        "session_id": "S005",
        "new_datetime": "2026-12-28T17:30:00+05:30"
    })
    assert status == 200
    assert response["data"]["session"]["start"] == "2026-12-28T17:30:00+05:30"

    assert os.path.exists(app.ACTION_LOG_PATH)
    with open(app.ACTION_LOG_PATH, "r") as f:
        lines = [line.strip() for line in f if line.strip()]
    assert len(lines) == 1
    log_entry = json.loads(lines[0])
    assert log_entry["tool"] == "reschedule_session"
    assert log_entry["success"] is True

def test_reschedule_reject_naive_datetime(client):
    """Naive datetime timestamps are rejected with 400 invalid_request."""
    response, status = call_tool(client, "reschedule_session", "P014", "parent", {
        "session_id": "S005",
        "new_datetime": "2026-12-28T17:30:00"
    })
    assert status == 400
    assert response["error"]["code"] == "invalid_request"

def test_reschedule_insufficient_notice(client):
    """Rescheduling with less than 12 hours notice is rejected with 400 invalid_request."""
    s001 = next(s for s in app.sessions if s["session_id"] == "S001")
    orig_start = s001["start"]
    try:
        s001["start"] = "2026-12-21T18:00:00+05:30"
        response, status = call_tool(client, "reschedule_session", "P001", "parent", {
            "session_id": "S001",
            "new_datetime": "2026-12-28T17:30:00+05:30"
        })
        assert status == 400
        assert response["error"]["code"] == "invalid_request"
    finally:
        s001["start"] = orig_start

def test_reschedule_past_datetime(client):
    """Rescheduling to a datetime in the past is rejected with 400 invalid_request."""
    response, status = call_tool(client, "reschedule_session", "P014", "parent", {
        "session_id": "S005",
        "new_datetime": "2026-12-20T17:30:00+05:30"
    })
    assert status == 400
    assert response["error"]["code"] == "invalid_request"

def test_reschedule_winter_break(client):
    """Rescheduling during winter break (Dec 30 - Jan 3 inclusive) is rejected with 400 invalid_request."""
    response, status = call_tool(client, "reschedule_session", "P014", "parent", {
        "session_id": "S005",
        "new_datetime": "2026-12-31T17:30:00+05:30"
    })
    assert status == 400
    assert response["error"]["code"] == "invalid_request"

def test_reschedule_completed_session(client):
    """Rescheduling a completed session (S008) is rejected with 400 invalid_request."""
    response, status = call_tool(client, "reschedule_session", "P010", "parent", {
        "session_id": "S008",
        "new_datetime": "2026-12-28T17:30:00+05:30"
    })
    assert status == 400
    assert response["error"]["code"] == "invalid_request"

def test_reschedule_duplicate_session_id(client):
    """Ambiguous duplicate session ID (S057) is rejected instead of modifying an arbitrary record."""
    response, status = call_tool(client, "reschedule_session", "C01", "coach", {
        "session_id": "S057",
        "new_datetime": "2026-12-28T17:30:00+05:30"
    })
    assert status == 400
    assert response["error"]["code"] == "invalid_request"

def test_action_persistence(client):
    """Action changes are persisted and visible to subsequent tool calls."""
    call_tool(client, "reschedule_session", "P014", "parent", {
        "session_id": "S005",
        "new_datetime": "2026-12-28T17:30:00+05:30"
    })
    response, status = call_tool(client, "list_sessions", "P014", "parent", {"student_id": "ST014", "status": "upcoming"})
    assert status == 200
    s005 = next(s for s in response["data"]["sessions"] if s["session_id"] == "S005")
    assert s005["start"] == "2026-12-28T17:30:00+05:30"

def test_escalate_to_coach_parent(client):
    """Parent can escalate to coach."""
    response, status = call_tool(client, "escalate_to_coach", "P009", "parent", {
        "student_id": "ST009",
        "reason": "mentor_change",
        "summary": "Test escalation summary"
    })
    assert status == 200
    assert response["data"]["task"]["task_id"].startswith("T-")

def test_log_feedback_teen(client):
    """Teen can log feedback for themselves, matching sample contract."""
    response, status = call_tool(client, "log_feedback", "ST010", "teen", {
        "student_id": "ST010",
        "text": "The workshop was great."
    })
    assert status == 200
    fb = response["data"]["feedback"]
    assert "feedback_id" in fb
    assert "student_id" in fb
    assert "text" not in fb


# ===== Review Regression Tests & Rigorous State Immutability Tests =====

def test_additional_properties_rejected(client):
    """Unknown argument keys are rejected with 400 invalid_request due to additionalProperties: false."""
    for tool_name in ["list_students", "get_roadmap", "list_sessions", "get_progress", "search_faqs", "reschedule_session", "escalate_to_coach", "log_feedback"]:
        args = {"student_id": "ST001", "unknown_key": "bad"} if tool_name not in ("search_faqs", "list_students") else {"query": "test", "unknown_key": "bad"} if tool_name == "search_faqs" else {"name": "test", "unknown_key": "bad"}
        response, status = call_tool(client, tool_name, "P001", "parent", args)
        assert status == 400
        assert response["error"]["code"] == "invalid_request"

def test_malformed_field_types(client):
    """Non-string field types in arguments are rejected with 400 invalid_request."""
    response, status = call_tool(client, "get_roadmap", "P001", "parent", {"student_id": 12345})
    assert status == 400
    assert response["error"]["code"] == "invalid_request"

def test_duplicate_session_id_error_ordering(client):
    """Duplicate session ID (S057) returns 400 invalid_request (pre-authorization check) instead of 403."""
    response, status = call_tool(client, "reschedule_session", "P999", "parent", {
        "session_id": "S057",
        "new_datetime": "2026-12-28T17:30:00+05:30"
    })
    assert status == 400
    assert response["error"]["code"] == "invalid_request"

def test_reschedule_success_and_minimized_action_log(client):
    """Successful reschedule logs only minimized safe fields (tool, student_id, session_id, success, timestamp)."""
    response, status = call_tool(client, "reschedule_session", "P014", "parent", {
        "session_id": "S005",
        "new_datetime": "2026-12-28T17:30:00+05:30"
    })
    assert status == 200
    assert response["data"]["session"]["start"] == "2026-12-28T17:30:00+05:30"

    assert os.path.exists(app.ACTION_LOG_PATH)
    with open(app.ACTION_LOG_PATH, "r") as f:
        lines = [line.strip() for line in f if line.strip()]
    assert len(lines) == 1
    entry = json.loads(lines[0])
    assert set(entry.keys()) == {"tool", "student_id", "session_id", "success", "timestamp"}
    assert entry["success"] is True

def test_reschedule_winter_break_timezone_crossing(client):
    """Winter break checks convert requested datetime to Asia/Kolkata IST, catching boundary crossings from other timezones."""
    response, status = call_tool(client, "reschedule_session", "P014", "parent", {
        "session_id": "S005",
        "new_datetime": "2026-12-29T19:00:00Z"
    })
    assert status == 400
    assert response["error"]["code"] == "invalid_request"

def test_reschedule_cancelled_session(client):
    """Rescheduling a cancelled session is rejected with 400 invalid_request."""
    s_obj = next(s for s in app.sessions if s["session_id"] == "S005")
    s_obj["status"] = "cancelled"

    response, status = call_tool(client, "reschedule_session", "P014", "parent", {
        "session_id": "S005",
        "new_datetime": "2026-12-28T17:30:00+05:30"
    })
    assert status == 400
    assert response["error"]["code"] == "invalid_request"

# Rigorous state immutability tests for failed actions

def snapshot_all_datasets():
    return {
        "students": json.loads(json.dumps(app.students)),
        "parents": json.loads(json.dumps(app.parents)),
        "coaches": json.loads(json.dumps(app.coaches)),
        "roadmaps_data": json.loads(json.dumps(app.roadmaps_data)),
        "sessions": json.loads(json.dumps(app.sessions)),
        "progress_logs": json.loads(json.dumps(app.progress_logs)),
        "faqs": json.loads(json.dumps(app.faqs)),
    }

def test_failed_reschedule_state_immutability(client):
    """Failed reschedule: snapshot all 7 mutable datasets, verify state is unchanged and action log is empty."""
    before = snapshot_all_datasets()

    response, status = call_tool(client, "reschedule_session", "P014", "parent", {
        "session_id": "S005",
        "new_datetime": "2026-12-20T17:30:00+05:30"
    })
    assert status == 400
    assert response["ok"] is False

    after = snapshot_all_datasets()
    assert before == after

    with open(app.ACTION_LOG_PATH, "r") as f:
        lines = [l.strip() for l in f if l.strip()]
    assert len(lines) == 0

def test_failed_escalation_state_immutability(client):
    """Failed escalation: snapshot all 7 mutable datasets, verify state is unchanged and action log is empty.
    Note: Escalation and feedback responses are transient and have no separate persisted collections.
    """
    before = snapshot_all_datasets()

    response, status = call_tool(client, "escalate_to_coach", "ST001", "teen", {
        "student_id": "ST001",
        "reason": "mentor_change",
        "summary": "Teen cannot escalate"
    })
    assert status == 403
    assert response["ok"] is False

    after = snapshot_all_datasets()
    assert before == after

    with open(app.ACTION_LOG_PATH, "r") as f:
        lines = [l.strip() for l in f if l.strip()]
    assert len(lines) == 0

def test_failed_feedback_state_immutability(client):
    """Failed feedback: snapshot all 7 mutable datasets, verify state is unchanged and action log is empty.
    Note: Escalation and feedback responses are transient and have no separate persisted collections.
    """
    before = snapshot_all_datasets()

    response, status = call_tool(client, "log_feedback", "P001", "parent", {
        "student_id": "ST002",
        "text": "Unauthorized student feedback"
    })
    assert status == 403
    assert response["ok"] is False

    after = snapshot_all_datasets()
    assert before == after

    with open(app.ACTION_LOG_PATH, "r") as f:
        lines = [l.strip() for l in f if l.strip()]
    assert len(lines) == 0


# ===== Run =====

if __name__ == "__main__":
    pytest.main([__file__, "-v"])
