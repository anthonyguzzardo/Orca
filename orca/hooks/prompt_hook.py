#!/usr/bin/env python3
"""
UserPromptSubmit hook - injects queued iMessage responses into prompts.

This hook runs when the user submits a prompt. It checks for queued
iMessage inputs and adds them as additional context.
"""

import json
import os
import sys
from pathlib import Path

ORCA_DIR = Path.home() / ".orca"
QUEUE_FILE = ORCA_DIR / "input_queue.json"
STATE_FILE = ORCA_DIR / "state.json"


def get_queued_inputs() -> list[dict]:
    """Read and clear the input queue."""
    if not QUEUE_FILE.exists():
        return []

    try:
        with open(QUEUE_FILE) as f:
            queue = json.load(f)
        # Clear the queue
        QUEUE_FILE.unlink()
        return queue
    except Exception:
        return []


def get_state() -> dict:
    """Get current Orca state."""
    try:
        if STATE_FILE.exists():
            with open(STATE_FILE) as f:
                return json.load(f)
    except Exception:
        pass
    return {}


def main():
    """Main hook entry point."""
    try:
        hook_input = json.load(sys.stdin)
    except json.JSONDecodeError:
        sys.exit(0)

    user_prompt = hook_input.get("prompt", "")

    # Check for queued iMessage inputs
    queued = get_queued_inputs()

    if not queued:
        # No queued inputs, pass through normally
        sys.exit(0)

    # Build additional context from queued messages
    context_parts = []
    for item in queued:
        text = item.get("text", "")
        source = item.get("source", "unknown")
        if text:
            context_parts.append(f"[Input from {source}]: {text}")

    if not context_parts:
        sys.exit(0)

    additional_context = "\n".join(context_parts)

    # Output to inject the context
    output = {
        "hookSpecificOutput": {
            "hookEventName": "UserPromptSubmit",
            "additionalContext": f"The user has provided additional input via iMessage:\n\n{additional_context}"
        }
    }

    print(json.dumps(output))
    sys.exit(0)


if __name__ == "__main__":
    main()
