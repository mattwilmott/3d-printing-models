"""Sanitiser for case-study exports.

Strips credentials, identifiers and local absolute paths from any string,
mapping or nested structure before it is written into a shareable ZIP.
Tested in ``renders/tests/test_film.py``.
"""

from __future__ import annotations

import re
from typing import Any

REDACTED = "[redacted]"
PATH_PLACEHOLDER = "<path>"

# Ordered patterns: longest/most-specific first.
_CREDENTIAL_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    # URLs with embedded credentials: scheme://user:pass@host -> scheme://[redacted]@host
    (re.compile(r"(?P<scheme>[a-zA-Z][a-zA-Z0-9+.-]*://)(?P<user>[^/\s:@]+)(?::(?P<pw>[^/\s@]*))?@"), r"\g<scheme>[redacted]@"),
    # Key/value style secrets (env files, query strings, headers)
    (
        re.compile(
            r"(?i)\b(?:api[_-]?key|secret[_-]?key|access[_-]?token|auth[_-]?token|password|passwd|pwd|client[_-]?secret|llm[_-]?api[_-]?key|openai[_-]?api[_-]?key|anthropic[_-]?api[_-]?key|gemini[_-]?api[_-]?key|hf[_-]?token|github[_-]?token)"
            r"\s*[:=]\s*(?P<val>\"[^\"]*\"|'[^']*'|[^\s,;]+)"
        ),
        lambda m: f"{m.group(0).split(':', 1)[0].split('=', 1)[0]}={REDACTED}",
    ),
    # Bearer / token authorization headers
    (re.compile(r"(?i)\bBearer\s+[A-Za-z0-9._~+/=-]{8,}"), f"Bearer {REDACTED}"),
    # JWTs
    (re.compile(r"\beyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\b"), REDACTED),
    # Common provider token prefixes
    (re.compile(r"\bsk-(?:proj-|ant-|or-)?[A-Za-z0-9_-]{16,}\b"), REDACTED),
    (re.compile(r"\bAIza[0-9A-Za-z_-]{20,}\b"), REDACTED),
    (re.compile(r"\bgh[pousr]_[A-Za-z0-9]{20,}\b"), REDACTED),
    (re.compile(r"\bgithub_pat_[A-Za-z0-9_]{20,}\b"), REDACTED),
    (re.compile(r"\bAKIA[0-9A-Z]{16}\b"), REDACTED),
    (re.compile(r"\bxox[abprs]-[A-Za-z0-9-]{10,}\b"), REDACTED),
    (re.compile(r"\bhf_[A-Za-z0-9]{20,}\b"), REDACTED),
]

_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
_UUID_RE = re.compile(r"\b[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}\b")
_HOME_PATH_RE = re.compile(r"(?:/home|/Users)/[^/\s\"']+(?:/[^\s\"',;:]*)?")
_TMP_PATH_RE = re.compile(r"/tmp/[^\s\"',;:]+")
_VAR_FOLDERS_RE = re.compile(r"/var/folders/[^\s\"',;:]+")
_WIN_PATH_RE = re.compile(r"[A-Za-z]:\\Users\\[^\s\"',;:]+")
_WIN_TEMP_RE = re.compile(r"[A-Za-z]:\\(?:Windows\\Temp|Temp)\\[^\s\"',;:]+")
# Sensitive key names whose values should never be exported.
_SENSITIVE_KEYS = {
    "api_key",
    "apikey",
    "llm_api_key",
    "openai_api_key",
    "anthropic_api_key",
    "gemini_api_key",
    "hf_token",
    "github_token",
    "token",
    "access_token",
    "refresh_token",
    "secret",
    "client_secret",
    "password",
    "passwd",
    "authorization",
    "cookie",
    "user",
    "username",
    "account_id",
    "account",
    "customer_id",
    "organisation_id",
    "organization_id",
    "workspace_id",
    "project_uid",
    "session_id",
    "request_id",
    "trace_id",
    "user_id",
    "email",
    "upload_id",
}

_PATH_KEYS = {
    "path",
    "file",
    "files",
    "file_path",
    "filepath",
    "dir",
    "directory",
    "root",
    "output_dir",
    "scene_path",
    "source_path",
    "sidecar",
    "blend",
    "worktree",
    "cwd",
    "frames_dir",
    "video",
    "out",
    "destination",
    "dest",
    "output",
}


def _to_relative_path(value: str, root: str | None) -> str:
    if not root:
        return PATH_PLACEHOLDER
    normalized = value.replace("\\", "/")
    root_norm = root.replace("\\", "/").rstrip("/")
    if normalized == root_norm:
        return "."
    if normalized.startswith(root_norm + "/"):
        return normalized[len(root_norm) + 1 :]
    return PATH_PLACEHOLDER


def sanitize_string(text: str, *, project_root: str | None = None) -> str:
    """Remove credentials, IDs, emails and absolute paths from a single string."""
    if not isinstance(text, str) or not text:
        return text
    out = text
    # Preserve a relative path if the string is an absolute path under project_root.
    stripped = out.strip()
    if project_root and stripped.startswith("/") and " " not in stripped:
        rel = _to_relative_path(stripped, project_root)
        if rel != PATH_PLACEHOLDER:
            out = rel
    for pattern, replacement in _CREDENTIAL_PATTERNS:
        out = pattern.sub(replacement, out)
    # Absolute paths (do not leave local usernames or temp dirs behind).
    for regex in (_HOME_PATH_RE, _VAR_FOLDERS_RE, _WIN_PATH_RE, _WIN_TEMP_RE, _TMP_PATH_RE):
        out = regex.sub(PATH_PLACEHOLDER, out)
    out = _EMAIL_RE.sub(REDACTED, out)
    out = _UUID_RE.sub(REDACTED, out)
    return out


def _should_blank(key: str) -> bool:
    return str(key).strip().lower() in _SENSITIVE_KEYS


def _is_path_key(key: str) -> bool:
    k = str(key).strip().lower()
    return k in _PATH_KEYS or k.endswith("_path") or k.endswith("_dir") or k.endswith("_file")


def sanitize(obj: Any, *, project_root: str | None = None, _key: str | None = None) -> Any:
    """Recursively sanitise a JSON-like structure."""
    if _key is not None and _should_blank(_key):
        return REDACTED
    if isinstance(obj, dict):
        result: dict[str, Any] = {}
        for key, value in obj.items():
            if _should_blank(str(key)):
                result[str(key)] = REDACTED
                continue
            if _is_path_key(str(key)):
                if isinstance(value, str):
                    rel = _to_relative_path(value, project_root) if project_root else PATH_PLACEHOLDER
                    result[str(key)] = rel
                    continue
                if isinstance(value, list):
                    result[str(key)] = [
                        _to_relative_path(v, project_root) if isinstance(v, str) and project_root else (PATH_PLACEHOLDER if isinstance(v, str) else sanitize(v, project_root=project_root))
                        for v in value
                    ]
                    continue
            result[str(key)] = sanitize(value, project_root=project_root, _key=str(key))
        return result
    if isinstance(obj, (list, tuple)):
        return [sanitize(v, project_root=project_root) for v in obj]
    if isinstance(obj, str):
        if project_root and obj.startswith("/"):
            rel = _to_relative_path(obj, project_root)
            if rel != PATH_PLACEHOLDER and " " not in obj:
                return rel
        return sanitize_string(obj, project_root=project_root)
    return obj


def find_leaks(obj: Any, *, project_root: str | None = None) -> list[str]:
    """Return human-readable leak descriptions found in a JSON-like structure."""
    import json

    text = json.dumps(obj, sort_keys=True) if not isinstance(obj, str) else obj
    leaks: list[str] = []
    if _EMAIL_RE.search(text):
        leaks.append("email address")
    if _UUID_RE.search(text):
        leaks.append("UUID")
    for regex, label in (
        (_HOME_PATH_RE, "home path"),
        (_TMP_PATH_RE, "temp path"),
        (_WIN_PATH_RE, "windows path"),
    ):
        if regex.search(text):
            leaks.append(label)
    for pattern, _ in _CREDENTIAL_PATTERNS:
        if pattern.search(text):
            leaks.append("credential pattern")
            break
    if project_root and project_root in text:
        leaks.append("project root path")
    return leaks
