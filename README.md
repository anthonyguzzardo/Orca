<p align="center">
  <img src="./orcaLogo.png" alt="Orca Logo" width="220" />
</p>

<h1 align="center">Orca</h1>

<p align="center">
  iMessage notifications for Claude Code
</p>

<p align="center">
  <img src="https://img.shields.io/badge/python-3.11+-blue?logo=python&logoColor=white" />
  <img src="https://img.shields.io/badge/platform-macOS-lightgrey?logo=apple" />
  <img src="https://img.shields.io/badge/status-experimental-orange" />
</p>

---

## What is Orca?

A wrapper around Claude Code that sends you iMessage notifications when Claude needs your attention.

Run `orca` instead of `claude`. Get texted when Claude needs you.

## Install

```bash
git clone https://github.com/yourusername/orca.git
cd orca
python3 -m venv .venv
source .venv/bin/activate
pip install -e .
```

Create config:

```bash
cp config.example.toml config.toml
```

Edit `config.toml` with your phone number:

```toml
[imessage]
recipient = "+1234567890"
enabled = true
```

Add to PATH (optional, for global access):

```bash
sudo ln -sf /path/to/orca/bin/orca /usr/local/bin/orca
```

## Usage

```bash
orca              # Launch Claude Code with notifications
orca --help       # Pass args through to Claude
```

## Requirements

- **macOS** (iMessage requires macOS)
- **Python 3.11+**
- **Claude Code** installed (`claude` command available)
- **Messages.app** signed in

## The STATUS Protocol

For notifications to work, Claude must end responses with a status line. Add this to your project's `CLAUDE.md`:

```markdown
Every response MUST end with exactly one status line:

STATUS=RUNNING
STATUS=WAITING_FOR_INPUT
STATUS=COMPLETE
STATUS=ERROR

Use WAITING_FOR_INPUT when you need human decision/input.
```

See the included `CLAUDE.md` for a complete example.

## How It Works

```
You run: orca

┌─────────────────┐      ┌──────────────────────┐
│  Claude Code    │ ───▶ │  Orca PTY Wrapper    │
│  (runs normally)│      │  (monitors output)   │
└─────────────────┘      └──────────┬───────────┘
                                    │
                 Detects STATUS=WAITING_FOR_INPUT
                                    │
                                    ▼
                         ┌──────────────────┐
                         │  Send iMessage   │
                         └──────────────────┘
                                    │
                                    ▼
                         ┌──────────────────┐
                         │  Your iPhone     │
                         └──────────────────┘
```

## Troubleshooting

### iMessage not sending

1. Ensure **Messages.app** is open and signed in
2. Check recipient is reachable via iMessage (blue bubble)
3. Grant **Automation** permissions: System Preferences > Privacy & Security > Automation > Terminal > Messages

### "claude" command not found

Install Claude Code first: https://claude.ai/code

## License

MIT
