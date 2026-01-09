#!/usr/bin/env python3
"""
iMessage watcher daemon - monitors for incoming messages and queues them for Claude.

This daemon:
1. Polls the macOS Messages SQLite database for new incoming messages
2. Filters for messages from the configured recipient
3. Writes new messages to a queue file for the UserPromptSubmit hook to pick up

Requires Full Disk Access permission for the terminal/process to read chat.db.
"""

import json
import os
import sqlite3
import sys
import time
from pathlib import Path

# Add parent to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

try:
    from orca.config import get_config
except ImportError:
    # Fallback for standalone execution
    get_config = None

# Paths
MESSAGES_DB = Path.home() / "Library" / "Messages" / "chat.db"
ORCA_DIR = Path.home() / ".orca"
QUEUE_FILE = ORCA_DIR / "input_queue.json"
STATE_FILE = ORCA_DIR / "state.json"
WATCHER_PID_FILE = ORCA_DIR / "watcher.pid"
LAST_MSG_FILE = ORCA_DIR / "last_message_id.txt"

# Default poll interval in seconds
POLL_INTERVAL = 2


def ensure_dirs():
    """Ensure required directories exist."""
    ORCA_DIR.mkdir(parents=True, exist_ok=True)


def get_recipient() -> str:
    """Get the configured recipient phone/email."""
    if get_config:
        try:
            config = get_config()
            return config.imessage.recipient
        except Exception:
            pass

    # Fallback: read from config.toml directly
    config_paths = [
        Path.cwd() / "config.toml",
        Path.home() / ".config" / "orca" / "config.toml",
    ]

    for path in config_paths:
        if path.exists():
            try:
                import tomllib
                with open(path, "rb") as f:
                    data = tomllib.load(f)
                    return data.get("imessage", {}).get("recipient", "")
            except Exception:
                continue

    return ""


def normalize_phone(phone: str) -> str:
    """Normalize phone number for comparison (remove spaces, dashes, +1)."""
    # Remove common formatting
    cleaned = phone.replace(" ", "").replace("-", "").replace("(", "").replace(")", "")
    # Remove country code if present
    if cleaned.startswith("+1"):
        cleaned = cleaned[2:]
    elif cleaned.startswith("1") and len(cleaned) == 11:
        cleaned = cleaned[1:]
    return cleaned


def get_last_processed_id() -> int:
    """Get the last processed message ID."""
    try:
        if LAST_MSG_FILE.exists():
            return int(LAST_MSG_FILE.read_text().strip())
    except Exception:
        pass
    return 0


def save_last_processed_id(msg_id: int):
    """Save the last processed message ID."""
    ensure_dirs()
    LAST_MSG_FILE.write_text(str(msg_id))


def get_current_state() -> dict:
    """Read the current Orca state."""
    try:
        if STATE_FILE.exists():
            with open(STATE_FILE) as f:
                return json.load(f)
    except Exception:
        pass
    return {}


def queue_input(text: str):
    """Add input to the queue for Claude."""
    ensure_dirs()

    queue = []
    try:
        if QUEUE_FILE.exists():
            with open(QUEUE_FILE) as f:
                queue = json.load(f)
    except Exception:
        queue = []

    queue.append({
        "text": text,
        "timestamp": time.time(),
        "source": "imessage",
    })

    with open(QUEUE_FILE, "w") as f:
        json.dump(queue, f)

    print(f"[watcher] Queued input: {text[:50]}...")


def fetch_new_messages(recipient: str, last_id: int) -> list[tuple[int, str, float]]:
    """
    Fetch new messages from the recipient since last_id.

    Returns list of (rowid, text, timestamp) tuples.
    """
    if not MESSAGES_DB.exists():
        print(f"[watcher] Messages database not found at {MESSAGES_DB}", file=sys.stderr)
        return []

    normalized_recipient = normalize_phone(recipient)

    try:
        # Connect read-only
        conn = sqlite3.connect(f"file:{MESSAGES_DB}?mode=ro", uri=True)
        cursor = conn.cursor()

        # Query for messages from the recipient
        # is_from_me = 0 means incoming message
        # Join with handle to filter by recipient
        query = """
            SELECT m.ROWID, m.text, m.date / 1000000000 + 978307200
            FROM message m
            JOIN handle h ON m.handle_id = h.ROWID
            WHERE m.ROWID > ?
              AND m.is_from_me = 0
              AND m.text IS NOT NULL
              AND m.text != ''
            ORDER BY m.ROWID ASC
        """

        cursor.execute(query, (last_id,))
        rows = cursor.fetchall()
        conn.close()

        # Filter to messages from our recipient
        results = []
        for rowid, text, timestamp in rows:
            # Re-query to get the handle_id for this message
            conn = sqlite3.connect(f"file:{MESSAGES_DB}?mode=ro", uri=True)
            cursor = conn.cursor()
            cursor.execute(
                "SELECT h.id FROM message m JOIN handle h ON m.handle_id = h.ROWID WHERE m.ROWID = ?",
                (rowid,)
            )
            handle_row = cursor.fetchone()
            conn.close()

            if handle_row:
                sender = handle_row[0]
                # Check if this is from our recipient
                sender_normalized = normalize_phone(sender)
                if sender_normalized == normalized_recipient or recipient in sender:
                    results.append((rowid, text, timestamp))

        return results

    except sqlite3.Error as e:
        print(f"[watcher] Database error: {e}", file=sys.stderr)
        print("[watcher] You may need to grant Full Disk Access to Terminal", file=sys.stderr)
        return []


def write_pid():
    """Write the watcher PID file."""
    ensure_dirs()
    WATCHER_PID_FILE.write_text(str(os.getpid()))


def cleanup_pid():
    """Remove the PID file."""
    try:
        WATCHER_PID_FILE.unlink()
    except Exception:
        pass


def is_already_running() -> bool:
    """Check if another watcher is already running."""
    if not WATCHER_PID_FILE.exists():
        return False

    try:
        pid = int(WATCHER_PID_FILE.read_text().strip())
        # Check if process exists
        os.kill(pid, 0)
        return True
    except (ProcessLookupError, ValueError):
        # Process doesn't exist, clean up stale PID file
        cleanup_pid()
        return False


def run_watcher(recipient: str | None = None, poll_interval: float = POLL_INTERVAL):
    """Main watcher loop."""
    if is_already_running():
        print("[watcher] Another watcher is already running", file=sys.stderr)
        sys.exit(1)

    recipient = recipient or get_recipient()
    if not recipient:
        print("[watcher] No recipient configured", file=sys.stderr)
        sys.exit(1)

    print(f"[watcher] Starting iMessage watcher for {recipient}")
    print(f"[watcher] Poll interval: {poll_interval}s")
    print(f"[watcher] Queue file: {QUEUE_FILE}")

    ensure_dirs()
    write_pid()

    # Initialize last_id to current max to avoid processing old messages
    last_id = get_last_processed_id()
    if last_id == 0:
        # Get current max ROWID so we only process new messages
        try:
            conn = sqlite3.connect(f"file:{MESSAGES_DB}?mode=ro", uri=True)
            cursor = conn.cursor()
            cursor.execute("SELECT MAX(ROWID) FROM message")
            row = cursor.fetchone()
            conn.close()
            if row and row[0]:
                last_id = row[0]
                save_last_processed_id(last_id)
                print(f"[watcher] Initialized last_id to {last_id}")
        except Exception as e:
            print(f"[watcher] Could not get max message ID: {e}", file=sys.stderr)

    try:
        while True:
            # Check if we're waiting for input
            state = get_current_state()

            # Fetch new messages
            new_messages = fetch_new_messages(recipient, last_id)

            for rowid, text, timestamp in new_messages:
                print(f"[watcher] New message (ID {rowid}): {text[:50]}...")

                # Queue the input
                queue_input(text)

                # Update last processed ID
                last_id = rowid
                save_last_processed_id(last_id)

            time.sleep(poll_interval)

    except KeyboardInterrupt:
        print("\n[watcher] Shutting down...")
    finally:
        cleanup_pid()


def main():
    """CLI entry point."""
    import argparse

    parser = argparse.ArgumentParser(description="iMessage watcher for Orca")
    parser.add_argument("--recipient", "-r", help="Phone/email to watch for")
    parser.add_argument("--interval", "-i", type=float, default=POLL_INTERVAL,
                        help=f"Poll interval in seconds (default: {POLL_INTERVAL})")
    parser.add_argument("--daemon", "-d", action="store_true",
                        help="Run as daemon (background)")

    args = parser.parse_args()

    if args.daemon:
        # Fork to background
        pid = os.fork()
        if pid > 0:
            print(f"[watcher] Started background watcher with PID {pid}")
            sys.exit(0)
        # Child process continues
        os.setsid()

    run_watcher(args.recipient, args.interval)


if __name__ == "__main__":
    main()
