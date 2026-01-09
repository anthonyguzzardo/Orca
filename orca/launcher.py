#!/usr/bin/env python3
"""
Orca launcher - Claude Code with iMessage notifications.

Usage:
    orca [claude args...]       # Just run claude with notifications
    orca run [claude args...]   # Same as above (for backwards compat)
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))


def main():
    from orca.wrapper import ClaudeWrapper

    claude_args = sys.argv[1:]

    # Strip "run" subcommand if present (backwards compatibility)
    if claude_args and claude_args[0] == "run":
        claude_args = claude_args[1:]

    try:
        wrapper = ClaudeWrapper(claude_args)
        return wrapper.run()
    except KeyboardInterrupt:
        return 130


if __name__ == "__main__":
    sys.exit(main())
