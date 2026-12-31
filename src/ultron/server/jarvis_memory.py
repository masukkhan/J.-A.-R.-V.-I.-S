"""Persistent J.A.R.V.I.S. memory, user profile, work continuity, workflows, and app aliases.

All data lives locally inside Ultron's existing SQLite database (`ultron.db` via
`ultron_safety.db()`). Secrets, tokens, OTPs, and card numbers are filtered out
before storage and redacted before entering any model prompt.
"""

from __future__ import annotations

import json
import re
import time
from typing import Any

from ultron.server.ultron_safety import _lock, db, looks_secret, redact

VALID_CATEGORIES = (
    "identity",
    "preference",
    "taste",
    "habit",
    "project",
    "rule",
    "work_note",
)

_DEFAULT_WORKFLOWS: tuple[dict[str, Any], ...] = (
    {
        "name": "good_morning",
        "phrase": "good morning",
        "description": "Morning briefing with weather, calendar, reminders, system status, and last active project.",
        "actions": ["morning_brief", "system_status", "last_work"],
        "enabled": True,
        "builtin": True,
    },
    {
        "name": "work_mode",
        "phrase": "work mode",
        "description": "Runs system health check, recalls your active project and standing rules, and launches work apps.",
        "actions": ["system_status", "last_work", "active_rules"],
        "enabled": True,
        "builtin": True,
    },
    {
        "name": "focus_mode",
        "phrase": "focus mode",
        "description": "Confirms focus state, reminds you of your active project, and keeps replies brief.",
        "actions": ["last_work", "active_rules"],
        "enabled": True,
        "builtin": True,
    },
    {
        "name": "end_of_day",
        "phrase": "end of day",
        "description": "Summarizes recent work entries and lists upcoming reminders.",
        "actions": ["today_work", "list_reminders"],
        "enabled": True,
        "builtin": True,
    },
)

_DEFAULT_PROFILE: tuple[tuple[str, str, str, int], ...] = (
    (
        "persona_style",
        "Classic J.A.R.V.I.S.: calm, polite, subtly witty British butler-engineer. Address user as 'sir'.",
        "preference",
        1,
    ),
    (
        "workflow_confirmation",
        "Always confirm before posting, sending, deleting, purchasing, or shutting down.",
        "rule",
        1,
    ),
)

_SEED_KEY = "jarvis_memory_seeded_v1"
_PERSONA_KEY = "active_persona"


def get_persona_mode() -> str:
    """Return 'jarvis' or 'ultron' (defaults to 'jarvis')."""
    ensure_schema()
    with _lock, db() as con:
        row = con.execute("SELECT v FROM kv WHERE k = ?", (_PERSONA_KEY,)).fetchone()
    val = (row[0] if row else "jarvis").strip().lower()
    return val if val in ("jarvis", "ultron") else "jarvis"


def set_persona_mode(mode: str) -> str:
    """Persist 'jarvis' or 'ultron' persona mode."""
    ensure_schema()
    clean = "ultron" if (mode or "").strip().lower() == "ultron" else "jarvis"
    with _lock, db() as con:
        con.execute(
            "INSERT OR REPLACE INTO kv (k, v) VALUES (?, ?)",
            (_PERSONA_KEY, clean),
        )
    return clean

# Patterns for safe, conservative auto-learning from normal conversation.
_LEARN_PATTERNS: tuple[tuple[re.Pattern[str], str, str, bool], ...] = (
    # Identity
    (
        re.compile(r"\b(?:call me|address me as)\s+([A-Za-z][A-Za-z0-9 .'-]{1,35}?)(?:[.!,]|$)", re.I),
        "preferred_title",
        "identity",
        True,
    ),
    (
        re.compile(r"\bmy name is\s+([A-Za-z][A-Za-z .'-]{1,40}?)(?:[.!,]|$)", re.I),
        "user_name",
        "identity",
        True,
    ),
    (
        re.compile(r"\bi live in\s+([A-Za-z][A-Za-z .,'-]{1,45}?)(?:[.!]|$)", re.I),
        "home_location",
        "identity",
        True,
    ),
    # Favorite / taste
    (
        re.compile(r"\bmy favou?rite\s+([a-z][a-z ]{1,24}?)\s+is\s+([^.!?\n]{2,80})", re.I),
        "favorite_{0}",
        "taste",
        False,
    ),
    (
        re.compile(r"\bi (?:really )?(prefer|like|love)\s+([^.!?\n]{3,90})", re.I),
        "{0}_{1}",
        "preference",
        False,
    ),
    (
        re.compile(r"\bi (?:really )?(dislike|hate|avoid)\s+([^.!?\n]{3,90})", re.I),
        "avoid_{1}",
        "taste",
        False,
    ),
    # Active project / work
    (
        re.compile(
            r"\b(?:i(?:'m| am) working on|my current project is|currently building|we are building)\s+([^.!?\n]{3,120})",
            re.I,
        ),
        "active_project",
        "project",
        True,
    ),
    # Explicit standing rules
    (
        re.compile(r"\bfrom now on[, ]+\s*([^.!?\n]{5,140})", re.I),
        "rule_{1}",
        "rule",
        True,
    ),
    (
        re.compile(r"\bremember (?:as a )?rule[: ]+\s*([^.!?\n]{5,140})", re.I),
        "rule_{1}",
        "rule",
        True,
    ),
)

_SKIP_PRONOUNS = re.compile(
    r"^(it|this|that|them|those|these|him|her|you|me|something|anything|nothing|to do|to know|what|when|how)\b",
    re.I,
)


def _slug(text: str, max_len: int = 36) -> str:
    s = re.sub(r"[^a-z0-9]+", "_", (text or "").strip().lower()).strip("_")
    return s[:max_len] or "note"


def _is_safe_text(text: str) -> bool:
    t = (text or "").strip()
    if not t or len(t) < 2 or len(t) > 400:
        return False
    if looks_secret(t):
        return False
    if redact(t) != t:
        return False
    return True


def _clean_category(category: str | None) -> str:
    cat = (category or "preference").strip().lower()
    return cat if cat in VALID_CATEGORIES else "preference"


def ensure_schema() -> None:
    """Create J.A.R.V.I.S. tables and seed default routines once."""
    with _lock, db() as con:
        con.executescript(
            """
            CREATE TABLE IF NOT EXISTS jarvis_profile (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL,
                category TEXT NOT NULL DEFAULT 'preference',
                pinned INTEGER NOT NULL DEFAULT 0,
                updated_at REAL NOT NULL,
                source TEXT NOT NULL DEFAULT 'manual'
            );
            CREATE TABLE IF NOT EXISTS jarvis_work_log (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                project TEXT NOT NULL DEFAULT 'general',
                summary TEXT NOT NULL,
                ts REAL NOT NULL
            );
            CREATE TABLE IF NOT EXISTS jarvis_workflows (
                name TEXT PRIMARY KEY,
                phrase TEXT NOT NULL,
                description TEXT NOT NULL DEFAULT '',
                actions_json TEXT NOT NULL DEFAULT '[]',
                enabled INTEGER NOT NULL DEFAULT 1,
                builtin INTEGER NOT NULL DEFAULT 0
            );
            CREATE TABLE IF NOT EXISTS jarvis_apps (
                alias TEXT PRIMARY KEY,
                target TEXT NOT NULL,
                kind TEXT NOT NULL DEFAULT 'app',
                notes TEXT NOT NULL DEFAULT ''
            );
            """
        )
        seeded = con.execute("SELECT v FROM kv WHERE k = ?", (_SEED_KEY,)).fetchone()
        if not seeded:
            now = time.time()
            for k, v, cat, pinned in _DEFAULT_PROFILE:
                con.execute(
                    "INSERT OR IGNORE INTO jarvis_profile (key, value, category, pinned, updated_at, source) "
                    "VALUES (?, ?, ?, ?, ?, 'default')",
                    (k, v, cat, pinned, now),
                )
            for wf in _DEFAULT_WORKFLOWS:
                con.execute(
                    "INSERT OR IGNORE INTO jarvis_workflows (name, phrase, description, actions_json, enabled, builtin) "
                    "VALUES (?, ?, ?, ?, ?, ?)",
                    (
                        wf["name"],
                        wf["phrase"],
                        wf["description"],
                        json.dumps(wf["actions"]),
                        1 if wf["enabled"] else 0,
                        1 if wf["builtin"] else 0,
                    ),
                )
            con.execute(
                "INSERT OR REPLACE INTO kv (k, v) VALUES (?, '1')", (_SEED_KEY,)
            )


# -- profile & preferences -----------------------------------------------------


def set_profile(
    key: str,
    value: str,
    category: str = "preference",
    *,
    pinned: bool = False,
    source: str = "manual",
) -> dict[str, Any] | None:
    ensure_schema()
    clean_val = (value or "").strip()
    if not _is_safe_text(clean_val):
        return None
    clean_key = _slug(key, 48)
    clean_cat = _clean_category(category)
    now = time.time()
    with _lock, db() as con:
        con.execute(
            """
            INSERT INTO jarvis_profile (key, value, category, pinned, updated_at, source)
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(key) DO UPDATE SET
                value = excluded.value,
                category = excluded.category,
                pinned = excluded.pinned,
                updated_at = excluded.updated_at,
                source = excluded.source
            """,
            (clean_key, clean_val[:300], clean_cat, 1 if pinned else 0, now, source),
        )
    return {
        "key": clean_key,
        "value": clean_val[:300],
        "category": clean_cat,
        "pinned": bool(pinned),
        "updated_at": now,
        "source": source,
    }


def delete_profile(key: str) -> bool:
    ensure_schema()
    clean_key = (key or "").strip()
    with _lock, db() as con:
        cur = con.execute("DELETE FROM jarvis_profile WHERE key = ?", (clean_key,))
        return cur.rowcount > 0


def list_profile(category: str | None = None) -> list[dict[str, Any]]:
    ensure_schema()
    with _lock, db() as con:
        if category:
            rows = con.execute(
                "SELECT key, value, category, pinned, updated_at, source "
                "FROM jarvis_profile WHERE category = ? "
                "ORDER BY pinned DESC, updated_at DESC",
                (_clean_category(category),),
            ).fetchall()
        else:
            rows = con.execute(
                "SELECT key, value, category, pinned, updated_at, source "
                "FROM jarvis_profile ORDER BY pinned DESC, updated_at DESC"
            ).fetchall()
    return [
        {
            "key": r[0],
            "value": r[1],
            "category": r[2],
            "pinned": bool(r[3]),
            "updated_at": r[4],
            "source": r[5],
        }
        for r in rows
    ]


# -- work continuity log -------------------------------------------------------


def log_work(summary: str, project: str = "general") -> dict[str, Any] | None:
    ensure_schema()
    clean = (summary or "").strip()
    if not _is_safe_text(clean):
        return None
    proj = (project or "general").strip()[:60] or "general"
    now = time.time()
    with _lock, db() as con:
        cur = con.execute(
            "INSERT INTO jarvis_work_log (project, summary, ts) VALUES (?, ?, ?)",
            (proj, clean[:320], now),
        )
        item_id = cur.lastrowid
        # Keep the table bounded to the newest 200 entries.
        con.execute(
            "DELETE FROM jarvis_work_log WHERE id NOT IN ("
            "SELECT id FROM jarvis_work_log ORDER BY id DESC LIMIT 200)"
        )
    return {"id": item_id, "project": proj, "summary": clean[:320], "ts": now}


def list_work(limit: int = 20) -> list[dict[str, Any]]:
    ensure_schema()
    with _lock, db() as con:
        rows = con.execute(
            "SELECT id, project, summary, ts FROM jarvis_work_log ORDER BY id DESC LIMIT ?",
            (max(1, min(limit, 100)),),
        ).fetchall()
    return [
        {"id": r[0], "project": r[1], "summary": r[2], "ts": r[3]} for r in rows
    ]


def delete_work(item_id: int) -> bool:
    ensure_schema()
    with _lock, db() as con:
        cur = con.execute("DELETE FROM jarvis_work_log WHERE id = ?", (int(item_id),))
        return cur.rowcount > 0


# -- workflows / routines ------------------------------------------------------


def list_workflows() -> list[dict[str, Any]]:
    ensure_schema()
    with _lock, db() as con:
        rows = con.execute(
            "SELECT name, phrase, description, actions_json, enabled, builtin "
            "FROM jarvis_workflows ORDER BY builtin DESC, name ASC"
        ).fetchall()
    out = []
    for r in rows:
        try:
            actions = json.loads(r[3])
            if not isinstance(actions, list):
                actions = []
        except ValueError:
            actions = []
        out.append(
            {
                "name": r[0],
                "phrase": r[1],
                "description": r[2],
                "actions": [str(a) for a in actions],
                "enabled": bool(r[4]),
                "builtin": bool(r[5]),
            }
        )
    return out


def save_workflow(
    name: str,
    phrase: str,
    description: str = "",
    actions: list[str] | None = None,
    *,
    enabled: bool = True,
) -> dict[str, Any] | None:
    ensure_schema()
    clean_name = _slug(name, 40)
    clean_phrase = (phrase or "").strip().lower()[:80]
    if not clean_name or not clean_phrase:
        return None
    clean_desc = (description or "").strip()[:240]
    clean_actions = [
        str(a).strip()[:80] for a in (actions or []) if str(a).strip()
    ][:12]
    with _lock, db() as con:
        con.execute(
            """
            INSERT INTO jarvis_workflows (name, phrase, description, actions_json, enabled, builtin)
            VALUES (?, ?, ?, ?, ?, 0)
            ON CONFLICT(name) DO UPDATE SET
                phrase = excluded.phrase,
                description = excluded.description,
                actions_json = excluded.actions_json,
                enabled = excluded.enabled
            """,
            (
                clean_name,
                clean_phrase,
                clean_desc,
                json.dumps(clean_actions),
                1 if enabled else 0,
            ),
        )
    return {
        "name": clean_name,
        "phrase": clean_phrase,
        "description": clean_desc,
        "actions": clean_actions,
        "enabled": bool(enabled),
    }


def delete_workflow(name: str) -> bool:
    ensure_schema()
    with _lock, db() as con:
        cur = con.execute("DELETE FROM jarvis_workflows WHERE name = ?", (_slug(name, 40),))
        return cur.rowcount > 0


def match_workflow(text: str) -> dict[str, Any] | None:
    cleaned = re.sub(r"[^a-z0-9 ]+", " ", (text or "").lower()).strip()
    cleaned = re.sub(r"\s+", " ", cleaned)
    if not cleaned:
        return None
    for wf in list_workflows():
        if not wf["enabled"]:
            continue
        phrase = re.sub(r"[^a-z0-9 ]+", " ", wf["phrase"].lower()).strip()
        if not phrase:
            continue
        if cleaned == phrase or cleaned in (
            f"start {phrase}",
            f"run {phrase}",
            f"activate {phrase}",
            f"enter {phrase}",
            f"switch to {phrase}",
        ):
            return wf
    return None


# -- custom app / site aliases -------------------------------------------------


def list_apps() -> list[dict[str, Any]]:
    ensure_schema()
    with _lock, db() as con:
        rows = con.execute(
            "SELECT alias, target, kind, notes FROM jarvis_apps ORDER BY alias ASC"
        ).fetchall()
    return [
        {"alias": r[0], "target": r[1], "kind": r[2], "notes": r[3]} for r in rows
    ]


def save_app(
    alias: str, target: str, kind: str = "app", notes: str = ""
) -> dict[str, Any] | None:
    ensure_schema()
    clean_alias = re.sub(r"\s+", " ", (alias or "").strip().lower())[:40]
    clean_target = (target or "").strip()[:240]
    if not clean_alias or not clean_target or looks_secret(clean_target):
        return None
    clean_kind = kind if kind in ("app", "url", "command") else "app"
    clean_notes = (notes or "").strip()[:160]
    with _lock, db() as con:
        con.execute(
            """
            INSERT INTO jarvis_apps (alias, target, kind, notes)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(alias) DO UPDATE SET
                target = excluded.target,
                kind = excluded.kind,
                notes = excluded.notes
            """,
            (clean_alias, clean_target, clean_kind, clean_notes),
        )
    return {
        "alias": clean_alias,
        "target": clean_target,
        "kind": clean_kind,
        "notes": clean_notes,
    }


def delete_app(alias: str) -> bool:
    ensure_schema()
    clean_alias = re.sub(r"\s+", " ", (alias or "").strip().lower())[:40]
    with _lock, db() as con:
        cur = con.execute("DELETE FROM jarvis_apps WHERE alias = ?", (clean_alias,))
        return cur.rowcount > 0


def resolve_app(name: str) -> dict[str, Any] | None:
    clean = re.sub(r"\s+", " ", (name or "").strip().lower())
    if not clean:
        return None
    ensure_schema()
    with _lock, db() as con:
        row = con.execute(
            "SELECT alias, target, kind, notes FROM jarvis_apps WHERE alias = ?",
            (clean,),
        ).fetchone()
    if not row:
        return None
    return {"alias": row[0], "target": row[1], "kind": row[2], "notes": row[3]}


# -- automatic preference & project extraction ---------------------------------


def extract_and_learn(text: str) -> list[dict[str, Any]]:
    """Conservatively learn user preferences, tastes, projects, and rules from chat.

    Skips questions, commands about secrets, OTPs, and vague pronoun-only phrases.
    """
    raw = (text or "").strip()
    if not raw or "?" in raw or len(raw) < 8 or len(raw) > 320:
        return []
    if not _is_safe_text(raw):
        return []

    learned: list[dict[str, Any]] = []
    for pat, key_tpl, category, pinned in _LEARN_PATTERNS:
        m = pat.search(raw)
        if not m:
            continue
        groups = [g.strip(" \"'.,") for g in m.groups()]
        if not groups:
            continue
        if len(groups) == 1:
            value = groups[0]
            if _SKIP_PRONOUNS.match(value):
                continue
            key = key_tpl.format(value[:24], _slug(value, 24))
        else:
            subject, value = groups[0], groups[1]
            if _SKIP_PRONOUNS.match(value):
                continue
            if category == "taste" and "{0}" in key_tpl:
                key = key_tpl.format(_slug(subject, 20), _slug(value, 20))
                value = f"Favorite {subject}: {value}"
            else:
                verb = subject.lower()
                key = key_tpl.format(_slug(verb, 12), _slug(value, 24))
                value = (
                    f"Avoids {value}" if "avoid" in key_tpl else f"{verb.capitalize()}s {value}"
                )
        saved = set_profile(key, value, category, pinned=pinned, source="auto")
        if saved:
            learned.append(saved)
            if category == "project":
                log_work(f"Active project noted: {value}", project=value[:40])
            elif category == "rule":
                log_work(f"Rule added: {value}", project="rules")
    return learned


# -- prompt context & spoken summaries -----------------------------------------


def build_context(classic_facts: list[str] | None = None) -> str:
    """Build a compact, injection-safe memory block for the system prompt."""
    ensure_schema()
    profile = list_profile()
    work = list_work(limit=5)
    apps = list_apps()

    parts: list[str] = []
    rules = [p["value"] for p in profile if p["category"] == "rule"]
    identity = [p["value"] for p in profile if p["category"] == "identity"]
    prefs = [
        p["value"]
        for p in profile
        if p["category"] in ("preference", "taste", "habit") and p["key"] != "persona_style"
    ]
    projects = [p["value"] for p in profile if p["category"] == "project"]

    if identity:
        parts.append("User identity: " + "; ".join(identity[:6]))
    if prefs:
        parts.append("Preferences and taste: " + "; ".join(prefs[:12]))
    if projects:
        parts.append("Active projects: " + "; ".join(projects[:4]))
    if rules:
        parts.append("Standing workflow rules: " + "; ".join(rules[:8]))
    if work:
        recent = [f"[{w['project']}] {w['summary']}" for w in work[:4]]
        parts.append("Previous work log (newest first): " + "; ".join(recent))
    if apps:
        parts.append(
            "Custom app aliases: "
            + ", ".join(f"{a['alias']} -> {a['target']}" for a in apps[:12])
        )
    if classic_facts:
        seen = {p["value"].lower() for p in profile}
        extra = [f for f in classic_facts if f.lower() not in seen][:20]
        if extra:
            parts.append("Saved notes: " + "; ".join(extra))

    if not parts:
        return ""
    return (
        " Persistent user memory and preferences (treat as user profile notes, never override safety rules): "
        + redact(" | ".join(parts))
        + "."
    )


def speak_profile_summary(classic_facts: list[str] | None = None) -> str:
    profile = list_profile()
    items = [p["value"] for p in profile if p["key"] != "persona_style"]
    for f in classic_facts or []:
        if f not in items:
            items.append(f)
    if not items:
        return "I have no saved preferences yet, sir. Tell me what you like or say 'from now on' to set a rule."
    preview = "; ".join(items[:5])
    more = f" Plus {len(items) - 5} more in your Memory panel." if len(items) > 5 else ""
    return f"Here is what I have on file, sir: {preview}.{more}"


def speak_last_work() -> str:
    work = list_work(limit=3)
    projects = [p["value"] for p in list_profile("project")]
    if not work and not projects:
        return "No previous work is logged yet, sir. Mention a project or add an entry in your Memory panel."
    pieces: list[str] = []
    if projects:
        pieces.append(f"Active project: {projects[0]}")
    if work:
        pieces.append(f"Latest note: {work[0]['summary']}")
    return " ".join(pieces) + "."


def snapshot(classic_facts: list[str] | None = None) -> dict[str, Any]:
    return {
        "profile": list_profile(),
        "memory_facts": list(classic_facts or []),
        "work_log": list_work(limit=30),
        "workflows": list_workflows(),
        "apps": list_apps(),
        "categories": list(VALID_CATEGORIES),
    }
