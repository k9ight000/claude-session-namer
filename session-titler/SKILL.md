---
name: session-titler
description: "Manage Claude Code session titles — /title to auto-generate, /title list to view, /title <id> <title> to set manually."
---

# Claude Session Titler (/title)

When the user invokes `/title` (with optional arguments), run the title management script.

## Command variants

### `/title` — Auto-generate title for current session
Run the script with the current session ID. The session ID is available in the conversation context (check the JSONL file in the conversation's system reminder, or derive from the project directory path).

```
python3 "$CLAUDE_SKILL_DIR/scripts/rename-session.py" "<session-id>" --project-dir "<project-dir>"
```

- `<session-id>`: the current session UUID from the conversation
- `<project-dir>`: e.g. `~/.claude/projects/C--Users-11817/`

Report the generated title back to the user clearly.

### `/title list` — List all titled sessions
```
python3 "$CLAUDE_SKILL_DIR/scripts/rename-session.py" --list --project-dir "<project-dir>"
```

### `/title <session-id> "<custom-title>"` — Set manual title
```
python3 "$CLAUDE_SKILL_DIR/scripts/rename-session.py" "<session-id>" "<custom-title>" --project-dir "<project-dir>"
```

### `/title delete <session-id>` — Remove title
```
python3 "$CLAUDE_SKILL_DIR/scripts/rename-session.py" --delete "<session-id>" --project-dir "<project-dir>"
```

## Important notes

- Always use `python3` (not `python`) on this machine.
- Always quote paths and arguments containing spaces.
- The project directory follows the pattern `~/.claude/projects/<slug>/` where slug is derived from the current working directory path (for example, `C--Users-alice` for `C:\Users\alice`).
- If the session ID isn't obvious from context, ask the user or list sessions with `--list --all`.
- The script reads API config from `~/.claude/settings.json` automatically — no need to pass credentials.
- Auto-generation sends the first few user messages from the selected local session to the configured LLM API. Do not use it on sensitive conversations unless the user is comfortable with that.
- Each auto-generation consumes ~1,500-2,000 tokens via the DeepSeek API.
