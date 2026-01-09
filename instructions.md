# Orca Runtime Instructions

## Job State Machine

```
PENDING
  ↓ (runner picks up job)
RUNNING
  ↓
  ├─→ WAITING_FOR_INPUT ←─ human response ─→ RUNNING
  ├─→ COMPLETE
  └─→ ERROR
```

## Status Protocol

Claude responses MUST end with exactly one status line:
- `STATUS=RUNNING` - Making progress, will continue
- `STATUS=WAITING_FOR_INPUT` - Blocked, needs human decision
- `STATUS=COMPLETE` - Task finished successfully
- `STATUS=ERROR` - Unrecoverable problem

## Notification Rules

| Status | iMessage | Gmail | Priority |
|--------|----------|-------|----------|
| WAITING_FOR_INPUT | Yes | Yes | Urgent |
| ERROR | Yes | Yes | Urgent |
| COMPLETE | No | Yes | Normal |
| RUNNING | No | No | - |

## Job Runner Behavior

1. **Polling**: Checks for work every 5 seconds (configurable)
2. **Pending Jobs**: Starts execution immediately
3. **Running Jobs**: Sends continuation prompt to Claude
4. **Waiting Jobs**: Checks for human input, resumes if available

## Safety Rules

- No destructive operations without explicit human approval
- Jobs with missing STATUS line are marked as ERROR
- All conversation history is persisted
- Human input is always authoritative

## Watchdog (Future Enhancement)

- If no output in 10 minutes: log heartbeat
- If no output in 30 minutes: notify human
- Jobs never auto-complete without Claude signaling COMPLETE

## File Structure

```
orca/
├── orca/
│   ├── main.py           # FastAPI server
│   ├── config.py         # Configuration
│   ├── database.py       # SQLite operations
│   ├── models.py         # Data models
│   ├── job_runner.py     # Core orchestration
│   ├── claude_client.py  # Claude API wrapper
│   ├── status_parser.py  # Parse STATUS= lines
│   ├── cli.py            # Command-line interface
│   └── notifier/
│       ├── dispatcher.py # Notification routing
│       ├── gmail.py      # Gmail SMTP
│       └── imessage.py   # macOS AppleScript
├── schema.sql            # Database schema
├── config.toml           # Your configuration
├── config.example.toml   # Example config
└── run.sh                # Startup script
```
