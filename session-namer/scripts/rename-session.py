#!/usr/bin/env python3
"""Claude Code session title manager.

Generates Chinese titles (≤15 chars) from conversation content via LLM API,
stores them in session-titles.json alongside the JSONL files.

Usage:
  python3 rename-session.py                          # auto-pick latest session
  python3 rename-session.py <session-id>             # generate title for session
  python3 rename-session.py <session-id> "title"     # set manual title
  python3 rename-session.py --list                   # list all titled sessions
  python3 rename-session.py --list --all             # list all sessions (titled or not)
  python3 rename-session.py --project-dir <dir> ...  # override project directory
"""

import json
import os
import sys
import urllib.request
import urllib.error
from pathlib import Path


def load_settings():
    """Load Claude Code settings.json to get API config."""
    settings_path = Path.home() / ".claude" / "settings.json"
    if not settings_path.exists():
        return {}
    with open(settings_path, "r", encoding="utf-8-sig") as f:
        return json.load(f)


def get_api_config():
    """Extract API configuration from settings."""
    settings = load_settings()
    env = settings.get("env", {})
    return {
        "base_url": env.get("ANTHROPIC_BASE_URL", "https://api.anthropic.com"),
        "api_key": env.get("ANTHROPIC_AUTH_TOKEN", ""),
        "model": env.get("ANTHROPIC_MODEL", "claude-sonnet-4-6"),
    }


def get_project_dir(override=None):
    """Determine the project directory containing JSONL files."""
    if override:
        return Path(override)
    # Default: derive from current working directory
    cwd = os.getcwd()
    # Create slug from path: C:\Users\alice -> C--Users-alice
    drive, _, rest = cwd.partition(":")
    if drive and len(drive) == 1:
        slug = f"{drive}-{rest}" if rest else f"{drive}-"
    else:
        slug = cwd
    slug = slug.strip("/").strip("\\").replace("\\", "-").replace("/", "-")
    return Path.home() / ".claude" / "projects" / slug


def find_session_file(project_dir, session_id=None):
    """Find the JSONL file for a session. If session_id is None, pick the latest."""
    if not project_dir.exists():
        print(f"Error: project directory not found: {project_dir}", file=sys.stderr)
        sys.exit(1)

    jsonl_files = sorted(project_dir.glob("*.jsonl"), key=lambda p: p.stat().st_mtime, reverse=True)

    if session_id:
        target = project_dir / f"{session_id}.jsonl"
        if target.exists():
            return target
        # Try partial match
        for f in jsonl_files:
            if session_id in f.stem:
                return f
        print(f"Error: session not found: {session_id}", file=sys.stderr)
        sys.exit(1)

    if not jsonl_files:
        print("Error: no session files found", file=sys.stderr)
        sys.exit(1)

    return jsonl_files[0]


def extract_user_messages(jsonl_path, max_rounds=3):
    """Extract first N user messages from a JSONL file."""
    messages = []
    with open(jsonl_path, "r", encoding="utf-8") as f:
        for line in f:
            if len(messages) >= max_rounds:
                break
            try:
                entry = json.loads(line.strip())
            except json.JSONDecodeError:
                continue
            if entry.get("type") == "user" and "message" in entry:
                content = entry["message"].get("content", "")
                if content and isinstance(content, str):
                    messages.append(content.strip())
    return messages


def generate_title(messages, api_config, debug=False):
    """Call the LLM API to generate a Chinese title (≤15 chars)."""
    if not messages:
        return "空对话"

    # Build a concise prompt from user messages
    conversation_text = "\n".join(f"用户: {m[:200]}" for m in messages)

    system_prompt = (
        "你是一个标题生成助手。根据对话内容，生成一个15字以内的中文标题，"
        "概括对话的核心主题。只输出标题本身，不要加引号、标点或任何解释。"
    )

    # Strip [1m] suffix from model name for API calls
    model = api_config["model"]
    if "[1m]" in model:
        model = model.replace("[1m]", "")

    body = {
        "model": model,
        "max_tokens": 50,
        "temperature": 0.3,
        "system": system_prompt,
        "messages": [
            {"role": "user", "content": f"请为以下对话生成标题：\n\n{conversation_text}"}
        ],
    }

    url = api_config["base_url"].rstrip("/") + "/v1/messages"
    data = json.dumps(body).encode("utf-8")

    req = urllib.request.Request(url, data=data)
    req.add_header("x-api-key", api_config["api_key"])
    req.add_header("anthropic-version", "2023-06-01")
    req.add_header("content-type", "application/json")

    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            raw = resp.read().decode("utf-8")
            if debug:
                print(f"DEBUG raw response: {raw[:500]}", file=sys.stderr)
            result = json.loads(raw)
    except urllib.error.HTTPError as e:
        error_body = e.read().decode("utf-8", errors="replace")
        print(f"API error ({e.code}): {error_body}", file=sys.stderr)
        sys.exit(1)
    except urllib.error.URLError as e:
        print(f"Network error: {e.reason}", file=sys.stderr)
        sys.exit(1)

    # Extract text from response
    content_list = result.get("content", [])
    title = ""
    for block in content_list:
        if block.get("type") == "text":
            title += block.get("text", "")
    title = title.strip().replace('"', '').replace('《', '').replace('》', '')

    # Truncate to 15 chars (Chinese chars ≈ 1 char each)
    if len(title) > 15:
        title = title[:15]

    return title or "未命名对话"


def load_titles(project_dir):
    """Load session-titles.json, return empty dict if not found."""
    titles_file = project_dir / "session-titles.json"
    if titles_file.exists():
        with open(titles_file, "r", encoding="utf-8") as f:
            return json.load(f)
    return {}


def save_titles(project_dir, titles):
    """Write session-titles.json."""
    titles_file = project_dir / "session-titles.json"
    with open(titles_file, "w", encoding="utf-8") as f:
        json.dump(titles, f, ensure_ascii=False, indent=2)
    print(f"Saved: {titles_file}")


def list_titles(project_dir, show_all=False):
    """List all sessions with their titles."""
    titles = load_titles(project_dir)
    jsonl_files = sorted(project_dir.glob("*.jsonl"), key=lambda p: p.stat().st_mtime, reverse=True)

    if not jsonl_files:
        print("No sessions found.")
        return

    print(f"{'Session ID':<38} {'Title':<20} {'Modified'}")
    print("-" * 85)

    for f in jsonl_files:
        sid = f.stem
        title = titles.get(sid, "")
        if not show_all and not title:
            continue
        mtime = f.stat().st_mtime
        from datetime import datetime
        ts = datetime.fromtimestamp(mtime).strftime("%Y-%m-%d %H:%M")
        display_title = title or "(untitled)"
        print(f"{sid:<38} {display_title:<20} {ts}")


def main():
    import argparse

    parser = argparse.ArgumentParser(description="Claude Code session title manager")
    parser.add_argument("session_id", nargs="?", default=None, help="Session UUID")
    parser.add_argument("manual_title", nargs="?", default=None, help="Manually set title")
    parser.add_argument("--list", action="store_true", help="List titled sessions")
    parser.add_argument("--all", action="store_true", help="Show all sessions (with --list)")
    parser.add_argument("--project-dir", default=None, help="Project directory path")
    parser.add_argument("--delete", default=None, metavar="SESSION_ID", help="Remove title for a session")
    parser.add_argument("--debug", action="store_true", help="Print debug info")

    args = parser.parse_args()

    project_dir = get_project_dir(args.project_dir)

    # --delete
    if args.delete:
        titles = load_titles(project_dir)
        if args.delete in titles:
            del titles[args.delete]
            save_titles(project_dir, titles)
            print(f"Removed title for session: {args.delete}")
        else:
            print(f"No title found for session: {args.delete}")
        return

    # --list
    if args.list:
        list_titles(project_dir, show_all=args.all)
        return

    # Determine session
    session_id = args.session_id
    manual_title = args.manual_title

    if session_id and manual_title:
        # Manual title mode
        titles = load_titles(project_dir)
        titles[session_id] = manual_title
        save_titles(project_dir, titles)
        print(f"Title set: [{session_id}] -> {manual_title}")
        return

    # Auto-generate title
    jsonl_path = find_session_file(project_dir, session_id)
    actual_session_id = jsonl_path.stem
    print(f"Session: {actual_session_id}")
    print(f"File: {jsonl_path}")

    messages = extract_user_messages(jsonl_path)
    if not messages:
        print("Error: no user messages found in session", file=sys.stderr)
        sys.exit(1)

    print(f"Extracted {len(messages)} user message(s) for context")

    api_config = get_api_config()
    if not api_config["api_key"]:
        print("Error: API key not found in settings.json", file=sys.stderr)
        sys.exit(1)

    print(f"API: {api_config['base_url']} (model: {api_config['model']})")
    print("Generating title...")

    title = generate_title(messages, api_config, debug=args.debug)
    print(f"Generated title: {title}")

    titles = load_titles(project_dir)
    titles[actual_session_id] = title
    save_titles(project_dir, titles)


if __name__ == "__main__":
    main()
