#!/usr/bin/env python3
"""Alcovia SDE Intern Take-Home: AI Assistant Tool Layer"""

import json
import os
import re
import uuid
from datetime import datetime
from flask import Flask, request, jsonify

app = Flask(__name__)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(BASE_DIR, "data")

# Load meta "now"
with open(os.path.join(DATA_DIR, "meta.json")) as f:
    META = json.load(f)

NOW_STR = META["now"]  # e.g. "2026-12-21T10:00:00+05:30"


# --- Data loading ---
def load_json(path):
    with open(path) as f:
        return json.load(f)


students = load_json(os.path.join(DATA_DIR, "students.json"))
parents = load_json(os.path.join(DATA_DIR, "parents.json"))
coaches = load_json(os.path.join(DATA_DIR, "coaches.json"))
roadmaps_data = load_json(os.path.join(DATA_DIR, "roadmaps.json"))
sessions = load_json(os.path.join(DATA_DIR, "sessions.json"))
progress_logs = load_json(os.path.join(DATA_DIR, "progress_logs.json"))
faqs = load_json(os.path.join(DATA_DIR, "faqs.json"))

# Action log
ACTION_LOG_PATH = os.path.join(BASE_DIR, "actions_log.jsonl")


# --- Serializers (Privacy enforcement) ---

def serialize_session(s):
    """Serialize session record without internal_note or mentor_id."""
    return {
        "session_id": s.get("session_id"),
        "student_id": s.get("student_id"),
        "type": s.get("type"),
        "mentor_name": s.get("mentor_name"),
        "start": s.get("start"),
        "duration_min": s.get("duration_min", 45),
        "status": s.get("status"),
        "summary": s.get("summary_for_family") if s.get("summary_for_family") else None
    }


def serialize_progress(p):
    """Serialize progress log without logged_by."""
    return {
        "log_id": p.get("log_id"),
        "student_id": p.get("student_id"),
        "date": normalize_date(p.get("date", "")),
        "text": p.get("text")
    }


# --- Authorization helpers ---

def get_current_time():
    """Parse meta.now as aware datetime."""
    return datetime.fromisoformat(NOW_STR)


def get_student_by_id(sid):
    for s in students:
        if s["student_id"] == sid:
            return s
    return None


def get_parent_by_id(pid):
    for p in parents:
        if p["parent_id"] == pid:
            return p
    return None


def get_coach_by_id(cid):
    for c in coaches:
        if c["coach_id"] == cid:
            return c
    return None


def get_coach_for_student(student_id):
    """Find the coach assigned to a student."""
    for c in coaches:
        if student_id in c["student_ids"]:
            return c
    return None


def get_roadmap_by_id(sid):
    for r in roadmaps_data:
        if r["student_id"] == sid:
            return r
    return None


def get_sessions_by_student(sid, status_filter=None):
    """Get sessions for student, optionally filtered by status (upcoming, past) using timezone-aware datetime comparisons."""
    if status_filter and status_filter not in ("upcoming", "past"):
        raise ValueError(f"Invalid status filter: {status_filter}")

    now_dt = datetime.fromisoformat(NOW_STR)
    result = []
    for s in sessions:
        if s["student_id"] == sid:
            start_str = s.get("start")
            if not start_str:
                raise ValueError(f"Missing start timestamp for session {s.get('session_id')}")
            session_dt = datetime.fromisoformat(start_str)
            if session_dt.tzinfo is None:
                raise ValueError(f"Naive session timestamp not allowed: {start_str}")
            include = True
            if status_filter == "upcoming":
                include = session_dt > now_dt
            elif status_filter == "past":
                include = session_dt <= now_dt
            if include:
                result.append(s)
    # Sort chronologically using parsed timezone-aware datetime objects, not timestamp strings
    result.sort(key=lambda x: datetime.fromisoformat(x.get("start")))
    return result


def normalize_date(d_str):
    """Normalize various date formats to YYYY-MM-DD, interpreting DD/MM/YYYY as day/month/year."""
    if not d_str:
        return None
    d_str = d_str.strip()
    # Already ISO date
    if re.match(r"^\d{4}-\d{2}-\d{2}$", d_str):
        return d_str
    # With time part
    m = re.match(r"^(\d{4})-(\d{2})-(\d{2})", d_str)
    if m:
        return m.group(1) + "-" + m.group(2) + "-" + m.group(3)
    # DD/MM/YYYY (Day/Month/Year)
    m = re.match(r"^(\d{2})/(\d{2})/(\d{4})$", d_str)
    if m:
        da, mo, yr = m.group(1), m.group(2), m.group(3)
        try:
            dt = datetime(int(yr), int(mo), int(da))
            return dt.strftime("%Y-%m-%d")
        except ValueError:
            try:
                dt = datetime(int(yr), int(da), int(mo))
                return dt.strftime("%Y-%m-%d")
            except ValueError:
                return None
    # DD-MM-YYYY
    m = re.match(r"^(\d{2})-(\d{2})-(\d{4})$", d_str)
    if m:
        da, mo, yr = m.group(1), m.group(2), m.group(3)
        try:
            dt = datetime(int(yr), int(mo), int(da))
            return dt.strftime("%Y-%m-%d")
        except ValueError:
            return None
    return None


def get_progress_by_student(sid, from_date=None, to_date=None):
    """Get progress entries for student in date range [from_date, to_date] inclusive."""
    norm_from = normalize_date(from_date) if from_date else None
    if from_date and norm_from is None:
        raise ValueError(f"Invalid from date: {from_date}")

    norm_to = normalize_date(to_date) if to_date else None
    if to_date and norm_to is None:
        raise ValueError(f"Invalid to date: {to_date}")

    result = []
    for p in progress_logs:
        if p["student_id"].lower() == sid.lower():
            d_norm = normalize_date(p.get("date", ""))
            if d_norm is None:
                continue
            if norm_from and d_norm < norm_from:
                continue
            if norm_to and d_norm > norm_to:
                continue
            result.append(p)
    result.sort(key=lambda x: normalize_date(x.get("date", "")))
    return result


def can_access_student(caller_id, role, target_student_id):
    """Check if caller with given role and caller_id can access target_student_id.
    Returns (allowed: bool, error_code: str|None).
    """
    student = get_student_by_id(target_student_id)
    if not student:
        return False, "not_found"

    if role == "teen":
        if student["student_id"] == caller_id:
            return True, None
        return False, "forbidden"

    elif role == "parent":
        parent = get_parent_by_id(caller_id)
        if parent and target_student_id in parent["student_ids"]:
            return True, None
        return False, "forbidden"

    elif role == "coach":
        coach = get_coach_by_id(caller_id)
        if coach and target_student_id in coach["student_ids"]:
            return True, None
        return False, "forbidden"

    return False, "forbidden"


# --- Tools implementations ---

@app.route("/tools/<tool_name>", methods=["POST"])
def tool_endpoint(tool_name):
    # Safely handle syntactically invalid JSON sent with Content-Type: application/json
    if not request.is_json:
        return jsonify({"ok": False, "error": {"code": "invalid_request", "message": "Request must be JSON"}}), 400

    req_json = request.get_json(silent=True)
    if req_json is None:
        return jsonify({"ok": False, "error": {"code": "invalid_request", "message": "Malformed JSON request"}}), 400

    if not isinstance(req_json, dict):
        return jsonify({"ok": False, "error": {"code": "invalid_request", "message": "Request body must be a JSON object"}}), 400

    caller_id = req_json.get("caller_id", "")
    role = req_json.get("role", "")
    if not caller_id or not role:
        return jsonify({"ok": False, "error": {"code": "invalid_request", "message": "Missing caller_id or role"}}), 400

    valid_roles = ("teen", "parent", "coach")
    if role not in valid_roles:
        return jsonify({"ok": False, "error": {"code": "invalid_request", "message": f"Invalid role: {role}. Must be one of: {', '.join(valid_roles)}"}}), 400

    # Reject args: null with structured 400 invalid_request instead of converting to {}
    if "args" in req_json and req_json["args"] is None:
        return jsonify({"ok": False, "error": {"code": "invalid_request", "message": "args cannot be null"}}), 400

    args = req_json.get("args", {})
    if args is not None and not isinstance(args, dict):
        return jsonify({"ok": False, "error": {"code": "invalid_request", "message": "args must be a JSON object"}}), 400
    if args is None:
        args = {}

    # Input validation - check for truly missing required args
    required_checks = {
        "get_roadmap": lambda a: not a.get("student_id"),
        "list_sessions": lambda a: not a.get("student_id"),
        "get_progress": lambda a: not a.get("student_id"),
        "search_faqs": lambda a: "query" not in a,
        "reschedule_session": lambda a: not a.get("session_id") or not a.get("new_datetime"),
        "escalate_to_coach": lambda a: not a.get("student_id") or not a.get("reason") or not a.get("summary"),
        "log_feedback": lambda a: not a.get("student_id") or not a.get("text"),
    }
    if tool_name in required_checks:
        if required_checks[tool_name](args):
            default_msg = {
                "get_roadmap": "Missing required field: student_id",
                "list_sessions": "Missing required field: student_id",
                "get_progress": "Missing required field: student_id",
                "search_faqs": "Missing required field: query",
                "reschedule_session": "Missing required field(s): session_id, new_datetime",
                "escalate_to_coach": "Missing required field(s): student_id, reason, summary",
                "log_feedback": "Missing required field(s): student_id, text",
            }
            return jsonify({"ok": False, "error": {"code": "invalid_request", "message": default_msg[tool_name]}}), 400

    # For tools requiring student_id authorization
    if tool_name in ("get_roadmap", "list_sessions", "get_progress", "reschedule_session", "escalate_to_coach", "log_feedback"):
        target_student_id = args.get("student_id", "")
        if tool_name == "reschedule_session":
            session_id = args.get("session_id", "")
            session = next((s for s in sessions if s["session_id"] == session_id), None)
            if session:
                target_student_id = session.get("student_id", "")
        allowed, error_msg = can_access_student(caller_id, role, target_student_id)
        if not allowed:
            code = "not_found" if error_msg == "not_found" else "forbidden"
            return jsonify({"ok": False, "error": {"code": code, "message": error_msg}}), 404 if code == "not_found" else 403

    try:
        if tool_name == "list_students":
            result = handle_list_students(args.get("name", ""), caller_id, role)
        elif tool_name == "get_roadmap":
            result = handle_get_roadmap(args.get("student_id", ""))
        elif tool_name == "list_sessions":
            result = handle_list_sessions(args.get("student_id", ""), args.get("status", ""))
        elif tool_name == "get_progress":
            result = handle_get_progress(args.get("student_id", ""), args.get("from", ""), args.get("to", ""))
        elif tool_name == "search_faqs":
            result = handle_search_faqs(args.get("query", ""))
        elif tool_name == "reschedule_session":
            result = handle_reschedule_session(args.get("session_id", ""), args.get("new_datetime", ""))
        elif tool_name == "escalate_to_coach":
            result = handle_escalate_to_coach(args.get("student_id", ""), args.get("reason", ""), args.get("summary", ""))
        elif tool_name == "log_feedback":
            result = handle_log_feedback(args.get("student_id", ""), args.get("text", ""))
        else:
            return jsonify({"ok": False, "error": {"code": "not_found", "message": f"Unknown tool: {tool_name}"}}), 404

        # Append to action log for action tools ONLY when result.get("ok") is True
        if tool_name in ("reschedule_session", "escalate_to_coach", "log_feedback") and result.get("ok", False):
            append_to_action_log(tool_name, args, result)

        status_code = 200
        if not result.get("ok", True):
            error_code = result.get("error", {}).get("code", "invalid_request")
            status_map = {"invalid_request": 400, "not_found": 404, "forbidden": 403, "needs_clarification": 400}
            status_code = status_map.get(error_code, 400)

        return jsonify(result), status_code

    except ValueError as ve:
        return jsonify({"ok": False, "error": {"code": "invalid_request", "message": str(ve)}}), 400
    except Exception as e:
        return jsonify({"ok": False, "error": {"code": "invalid_request", "message": str(e)}}), 400


def append_to_action_log(tool_name, args, result):
    """Append action to the JSONL action log."""
    entry = {
        "tool": tool_name,
        "args": args,
        "result": result,
        "timestamp": NOW_STR
    }
    os.makedirs(os.path.dirname(ACTION_LOG_PATH), exist_ok=True)
    with open(ACTION_LOG_PATH, "a") as f:
        f.write(json.dumps(entry) + "\n")


# --- Tool handlers ---

def handle_list_students(name_filter="", caller_id="", role=""):
    """List students this caller can act for, optionally filtered by name."""
    result = {"ok": True, "data": {"students": []}}

    accessible_ids = set()
    if role == "parent":
        parent = get_parent_by_id(caller_id)
        if parent:
            accessible_ids = set(parent["student_ids"])
    elif role == "coach":
        coach = get_coach_by_id(caller_id)
        if coach:
            accessible_ids = set(coach["student_ids"])

    for s in students:
        if s["student_id"] not in accessible_ids and role != "teen":
            continue

        if name_filter and name_filter.lower() not in s["name"].lower():
            continue

        if role == "teen" and caller_id and s["student_id"] != caller_id:
            continue

        result["data"]["students"].append({
            "student_id": s["student_id"],
            "name": s["name"],
            "grade": s["grade"],
            "status": s["status"],
            "coach_id": s["coach_id"]
        })

    return result


def handle_get_roadmap(student_id):
    """Get roadmap for a student."""
    student = get_student_by_id(student_id)
    if not student:
        return {"ok": False, "error": {"code": "not_found", "message": f"Student {student_id} not found"}}

    roadmap = get_roadmap_by_id(student_id)
    if not roadmap:
        return {"ok": False, "error": {"code": "not_found", "message": f"Roadmap not found for {student_id}"}}

    data = {
        "student_id": student_id,
        "updated_at": roadmap.get("updated_at", ""),
        "goals": roadmap.get("goals", [])
    }
    return {"ok": True, "data": data}


def handle_list_sessions(student_id, status_filter):
    """List sessions for a student, optionally filtered by status."""
    student = get_student_by_id(student_id)
    if not student:
        return {"ok": False, "error": {"code": "not_found", "message": f"Student {student_id} not found"}}

    sessions_list = get_sessions_by_student(student_id, status_filter if status_filter else None)

    data = {"sessions": []}
    for s in sessions_list:
        data["sessions"].append(serialize_session(s))

    return {"ok": True, "data": data}


def handle_get_progress(student_id, from_date, to_date):
    """Get progress entries for a student in date range."""
    student = get_student_by_id(student_id)
    if not student:
        return {"ok": False, "error": {"code": "not_found", "message": f"Student {student_id} not found"}}

    entries = get_progress_by_student(student_id, from_date, to_date)
    serialized_entries = [serialize_progress(e) for e in entries]
    return {"ok": True, "data": {"entries": serialized_entries}}


def handle_search_faqs(query):
    """Search FAQs by query, excluding internal FAQs for all external roles."""
    if not query:
        return {"ok": True, "data": {"results": []}}

    query_lower = query.lower()
    results = []
    for faq in faqs:
        if query_lower in faq["question"].lower() or query_lower in faq["answer"].lower():
            if faq.get("audience") == "internal":
                continue
            results.append({
                "faq_id": faq["faq_id"],
                "question": faq["question"],
                "answer": faq["answer"],
                "updated_at": faq.get("updated_at", "")
            })

    results.sort(key=lambda x: x.get("updated_at", ""), reverse=True)
    return {"ok": True, "data": {"results": results}}


def handle_reschedule_session(session_id, new_datetime):
    """Reschedule a session requiring timezone-aware ISO datetime and secure handling."""
    session = None
    for s in sessions:
        if s["session_id"] == session_id:
            session = s
            break

    if not session:
        return {"ok": False, "error": {"code": "not_found", "message": f"Session {session_id} not found"}}

    student_id = session.get("student_id", "")
    student = get_student_by_id(student_id)
    if not student:
        return {"ok": False, "error": {"code": "not_found", "message": f"Student {student_id} not found"}}

    caller_id = request.json.get("caller_id", "")
    role = request.json.get("role", "")
    allowed, error_msg = can_access_student(caller_id, role, student_id)
    if not allowed:
        code = "not_found" if error_msg == "not_found" else "forbidden"
        return {"ok": False, "error": {"code": code, "message": error_msg}}

    if role not in ("parent", "coach"):
        return {"ok": False, "error": {"code": "forbidden", "message": "Only parents and coaches can reschedule sessions"}}

    if not new_datetime or not isinstance(new_datetime, str):
        return {"ok": False, "error": {"code": "invalid_request", "message": "new_datetime is required and must be a string"}}

    try:
        dt = datetime.fromisoformat(new_datetime)
        if dt.tzinfo is None:
            return {"ok": False, "error": {"code": "invalid_request", "message": f"Naive datetime not allowed: {new_datetime}"}}
    except ValueError:
        return {"ok": False, "error": {"code": "invalid_request", "message": f"Invalid datetime format: {new_datetime}"}}

    session["start"] = new_datetime
    session["status"] = "scheduled"

    result = {"ok": True, "data": {"session": serialize_session(session)}}
    return result


def handle_escalate_to_coach(student_id, reason, summary):
    """Escalate to a student's coach. Only parents can escalate."""
    student = get_student_by_id(student_id)
    if not student:
        return {"ok": False, "error": {"code": "not_found", "message": f"Student {student_id} not found"}}

    caller_id = request.json.get("caller_id", "")
    role = request.json.get("role", "")

    if role != "parent":
        return {"ok": False, "error": {"code": "forbidden", "message": "Only parents can escalate to coaches"}}

    allowed, error_msg = can_access_student(caller_id, role, student_id)
    if not allowed:
        return {"ok": False, "error": {"code": "forbidden", "message": "You are not authorized to escalate for this student"}}

    coach = get_coach_for_student(student_id)
    if not coach:
        return {"ok": False, "error": {"code": "not_found", "message": "No coach assigned to this student"}}

    task_id = f"T-{uuid.uuid4().hex[:4].upper()}"

    result = {
        "ok": True,
        "data": {
            "task": {
                "task_id": task_id,
                "student_id": student_id,
                "coach_id": coach["coach_id"],
                "reason": reason
            }
        }
    }

    return result


def handle_log_feedback(student_id, text):
    """Record feedback or a complaint matching exact sample contract."""
    student = get_student_by_id(student_id)
    if not student:
        return {"ok": False, "error": {"code": "not_found", "message": f"Student {student_id} not found"}}

    caller_id = request.json.get("caller_id", "")
    role = request.json.get("role", "")

    if role == "teen":
        if student_id != caller_id:
            return {"ok": False, "error": {"code": "forbidden", "message": "You can only log feedback for yourself"}}
    elif role == "parent":
        allowed, _ = can_access_student(caller_id, role, student_id)
        if not allowed:
            return {"ok": False, "error": {"code": "forbidden", "message": "You are not authorized to log feedback for this student"}}
    elif role == "coach":
        allowed, _ = can_access_student(caller_id, role, student_id)
        if not allowed:
            return {"ok": False, "error": {"code": "forbidden", "message": "You are not authorized to log feedback for this student"}}
    else:
        return {"ok": False, "error": {"code": "forbidden", "message": "Invalid role"}}

    feedback_id = f"FB-{uuid.uuid4().hex[:4].upper()}"

    result = {
        "ok": True,
        "data": {
            "feedback": {
                "feedback_id": feedback_id,
                "student_id": student_id
            }
        }
    }

    return result


# --- GET /tools endpoint ---

@app.route("/tools", methods=["GET"])
def get_tools():
    """Return list of tools with descriptions and JSON schemas."""
    tools_info = [
        {
            "name": "list_students",
            "description": "List students this caller can act for, optionally filtered by name. Returns student_id, name, grade, status, and coach_id.",
            "parameters": {
                "type": "object",
                "properties": {
                    "name": {
                        "type": "string",
                        "description": "Optional name filter (case-insensitive partial match on student name)"
                    }
                },
                "additionalProperties": False
            }
        },
        {
            "name": "get_roadmap",
            "description": "Get goals and milestones for a student. Exposes roadmap status, updated date, and all goals with their milestones.",
            "parameters": {
                "type": "object",
                "properties": {
                    "student_id": {
                        "type": "string",
                        "description": "The student's ID (e.g., ST001)"
                    }
                },
                "additionalProperties": False,
                "required": ["student_id"]
            }
        },
        {
            "name": "list_sessions",
            "description": "List a student's sessions, optionally filtered by status (upcoming, past). Sessions are sorted by start time, earliest first.",
            "parameters": {
                "type": "object",
                "properties": {
                    "student_id": {
                        "type": "string",
                        "description": "The student's ID (e.g., ST001)"
                    },
                    "status": {
                        "type": "string",
                        "enum": ["upcoming", "past"],
                        "description": "Filter by session status: 'upcoming' for future sessions, 'past' for completed ones, or omit for all"
                    }
                },
                "additionalProperties": False,
                "required": ["student_id"]
            }
        },
        {
            "name": "get_progress",
            "description": "Get progress entries for a student within a date range. Both from and to are inclusive. Dates should be in YYYY-MM-DD format or compatible formats.",
            "parameters": {
                "type": "object",
                "properties": {
                    "student_id": {
                        "type": "string",
                        "description": "The student's ID (e.g., ST012)"
                    },
                    "from": {
                        "type": "string",
                        "description": "Start date (inclusive) in YYYY-MM-DD format"
                    },
                    "to": {
                        "type": "string",
                        "description": "End date (inclusive) in YYYY-MM-DD format"
                    }
                },
                "additionalProperties": False
            }
        },
        {
            "name": "search_faqs",
            "description": "Search program FAQs by query string. Matches against question and answer text. Returns FAQ entries the caller is authorized to see (audience=all or appropriate role).",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "Search query string to match against FAQ questions and answers"
                    }
                },
                "additionalProperties": False,
                "required": ["query"]
            }
        },
        {
            "name": "reschedule_session",
            "description": "Move a session to a new datetime. Requires parent or coach role. The session must exist and caller must have authorization for the student.",
            "parameters": {
                "type": "object",
                "properties": {
                    "session_id": {
                        "type": "string",
                        "description": "The session ID to reschedule (e.g., S005)"
                    },
                    "new_datetime": {
                        "type": "string",
                        "description": "New start datetime in ISO format with timezone (e.g., 2026-12-28T17:30:00+05:30)"
                    }
                },
                "additionalProperties": False,
                "required": ["session_id", "new_datetime"]
            }
        },
        {
            "name": "escalate_to_coach",
            "description": "Create a task for a student's coach. Only parents can escalate. The coach will be notified to review the reason and summary.",
            "parameters": {
                "type": "object",
                "properties": {
                    "student_id": {
                        "type": "string",
                        "description": "The student's ID (e.g., ST009)"
                    },
                    "reason": {
                        "type": "string",
                        "description": "Reason for escalation (e.g., mentor_change, scheduling_conflict)"
                    },
                    "summary": {
                        "type": "string",
                        "description": "Free-text summary of the issue"
                    }
                },
                "additionalProperties": False,
                "required": ["student_id", "reason", "summary"]
            }
        },
        {
            "name": "log_feedback",
            "description": "Record feedback or a complaint about a student. Teens can log for themselves; parents can log for their students; coaches can log for their assigned students.",
            "parameters": {
                "type": "object",
                "properties": {
                    "student_id": {
                        "type": "string",
                        "description": "The student's ID (e.g., ST010)"
                    },
                    "text": {
                        "type": "string",
                        "description": "The feedback text"
                    }
                },
                "additionalProperties": False,
                "required": ["student_id", "text"]
            }
        }
    ]

    return {"ok": True, "data": {"tools": tools_info}}


# --- POST /reset endpoint ---

@app.route("/reset", methods=["POST"])
def reset_endpoint():
    """Restore original dataset and clear action log."""
    global students, parents, coaches, roadmaps_data, sessions, progress_logs, faqs

    students = load_json(os.path.join(DATA_DIR, "students.json"))
    parents = load_json(os.path.join(DATA_DIR, "parents.json"))
    coaches = load_json(os.path.join(DATA_DIR, "coaches.json"))
    roadmaps_data = load_json(os.path.join(DATA_DIR, "roadmaps.json"))
    sessions = load_json(os.path.join(DATA_DIR, "sessions.json"))
    progress_logs = load_json(os.path.join(DATA_DIR, "progress_logs.json"))
    faqs = load_json(os.path.join(DATA_DIR, "faqs.json"))

    os.makedirs(os.path.dirname(ACTION_LOG_PATH), exist_ok=True)
    with open(ACTION_LOG_PATH, "w") as f:
        f.write("")

    return {"ok": True, "data": {"message": "Data reset to original state, action log cleared"}}


# --- Main ---

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port, debug=False)
