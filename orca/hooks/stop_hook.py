#!/usr/bin/env python3
"""
Stop hook for Claude Code - parses STATUS= lines and triggers notifications.

This hook runs when Claude finishes a response. It:
1. Reads the transcript to find the latest response
2. Parses for STATUS= lines
3. Triggers iMessage notification based on status
4. Writes state to a shared file for the watcher to pick up
"""

import json
import os
import re
import sys
from pathlib import Path

# Add parent to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from orca.notifier.imessage import send_imessage

# Shared state file for communication with watcher
STATE_FILE = Path.home() / ".orca" / "state.json"
STATUS_PATTERN = re.compile(r"STATUS=(RUNNING|WAITING_FOR_INPUT|COMPLETE|ERROR)\s*$", re.MULTILINE)


def ensure_state_dir():
    """Ensure the .orca directory exists."""
    STATE_FILE.parent.mkdir(parents=True, exist_ok=True)


def read_transcript(transcript_path: str) -> list[dict]:
    """Read the JSONL transcript file."""
    messages = []
    try:
        with open(transcript_path, "r") as f:
            for line in f:
                line = line.strip()
                if line:
                    messages.append(json.loads(line))
    except Exception as e:
        print(f"[stop_hook] Error reading transcript: {e}", file=sys.stderr)
    return messages


def extract_latest_assistant_response(messages: list[dict]) -> str | None:
    """Extract the latest assistant response text from transcript."""
    # Transcript format varies, look for assistant messages
    for msg in reversed(messages):
        if msg.get("type") == "assistant":
            # Content can be string or list of content blocks
            content = msg.get("message", {}).get("content", [])
            if isinstance(content, str):
                return content
            elif isinstance(content, list):
                text_parts = []
                for block in content:
                    if isinstance(block, dict) and block.get("type") == "text":
                        text_parts.append(block.get("text", ""))
                    elif isinstance(block, str):
                        text_parts.append(block)
                if text_parts:
                    return "\n".join(text_parts)
    return None


def parse_status(text: str) -> tuple[str | None, str]:
    """Parse STATUS= line from response, return (status, body_without_status)."""
    match = STATUS_PATTERN.search(text)
    if match:
        status = match.group(1)
        body = text[:match.start()].rstrip()
        return status, body
    return None, text


def write_state(status: str, body: str, waiting_for_input: bool):
    """Write current state to shared file."""
    ensure_state_dir()
    state = {
        "status": status,
        "body": body[-500:] if len(body) > 500 else body,  # Keep last 500 chars
        "waiting_for_input": waiting_for_input,
        "timestamp": __import__("time").time(),
    }
    with open(STATE_FILE, "w") as f:
        json.dump(state, f)


def format_notification(status: str, body: str) -> str:
    """Format the iMessage notification."""
    excerpt = body[-300:] if len(body) > 300 else body

    if status == "WAITING_FOR_INPUT":
        return f"[Claude] Needs input:\n\n{excerpt}\n\nReply to this message with your response."
    elif status == "ERROR":
        return f"[Claude] Error:\n\n{excerpt}"
    elif status == "COMPLETE":
        return f"[Claude] Task complete:\n\n{excerpt}"
    else:
        return f"[Claude] Status: {status}\n\n{excerpt}"


def main():
    """Main hook entry point."""
    # Read hook input from stdin
    try:
        hook_input = json.load(sys.stdin)
    except json.JSONDecodeError:
        print("[stop_hook] Invalid JSON input", file=sys.stderr)
        sys.exit(0)

    transcript_path = hook_input.get("transcript_path")
    if not transcript_path:
        print("[stop_hook] No transcript path provided", file=sys.stderr)
        sys.exit(0)

    # Read and parse transcript
    messages = read_transcript(transcript_path)
    if not messages:
        sys.exit(0)

    latest_response = extract_latest_assistant_response(messages)
    if not latest_response:
        sys.exit(0)

    # Parse for STATUS= line
    status, body = parse_status(latest_response)

    if not status:
        # No status line found - Claude isn't following the protocol
        # Default to RUNNING
        status = "RUNNING"
        body = latest_response

    # Write state for watcher
    waiting = status == "WAITING_FOR_INPUT"
    write_state(status, body, waiting)

    # Send notification based on status
    if status in ("WAITING_FOR_INPUT", "ERROR", "COMPLETE"):
        message = format_notification(status, body)
        send_imessage(message)
        print(f"[stop_hook] Sent notification for status: {status}", file=sys.stderr)

    # Output for Claude Code
    # Don't block - let Claude continue
    output = {"continue": True}

    # If waiting for input, we could block here, but we'll handle it via the watcher
    # injecting input on the next prompt

    print(json.dumps(output))
    sys.exit(0)


if __name__ == "__main__":
    main()
