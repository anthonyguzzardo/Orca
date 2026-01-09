#!/usr/bin/env python3
"""
Claude Code wrapper for Orca - sends iMessage notifications on status changes.

This wrapper:
1. Spawns Claude Code in a PTY (pseudo-terminal)
2. Monitors output for STATUS= lines
3. Sends clean iMessage notifications based on status
"""

import fcntl
import json
import os
import pty
import re
import select
import signal
import struct
import subprocess
import sys
import termios
import time
import tty
from pathlib import Path
from threading import Event

# Add parent to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent))

from orca.notifier.imessage import send_imessage

# Status pattern
STATUS_PATTERN = re.compile(r"STATUS=(RUNNING|WAITING_FOR_INPUT|COMPLETE|ERROR)", re.MULTILINE)

# ANSI escape code pattern
ANSI_PATTERN = re.compile(r'\x1B(?:[@-Z\\-_]|\[[0-?]*[ -/]*[@-~])')

# Focus event patterns (sent by terminal when window gains/loses focus)
# ^[[I = focus in, ^[[O = focus out
FOCUS_EVENT_PATTERN = re.compile(rb'\x1B\[[IO]')


def set_winsize(fd, rows, cols):
    """Set terminal window size."""
    winsize = struct.pack("HHHH", rows, cols, 0, 0)
    fcntl.ioctl(fd, termios.TIOCSWINSZ, winsize)


def get_winsize():
    """Get current terminal window size."""
    try:
        winsize = fcntl.ioctl(sys.stdout.fileno(), termios.TIOCGWINSZ, b'\x00' * 8)
        rows, cols = struct.unpack("HHHH", winsize)[:2]
        return rows, cols
    except Exception:
        return 24, 80


def clean_text(text: str) -> str:
    """Extract only meaningful text content, strip all UI garbage."""
    # Remove ANSI escape codes
    text = ANSI_PATTERN.sub('', text)

    # Words that indicate UI garbage
    garbage_words = [
        'connected', 'disconnected', 'shortcuts', 'interrupt', 'thinking',
        'gusting', 'status=', 'esc to', 'ctrl+', 'idle'
    ]

    # Characters that are UI elements (not text)
    ui_chars = set('─━═│┃|⏺✢◯●○◉❯►▶▷◀◁▼▽▲△■□▪▫•·…→←↑↓')

    lines = text.split('\n')
    clean_lines = []

    for line in lines:
        # Strip whitespace
        line = line.strip()
        if not line:
            continue

        # Skip if contains garbage words
        lower = line.lower()
        if any(w in lower for w in garbage_words):
            continue

        # Skip if line is mostly UI characters (>50%)
        ui_count = sum(1 for c in line if c in ui_chars)
        if len(line) > 0 and ui_count / len(line) > 0.3:
            continue

        # Skip if line has no letters
        if not any(c.isalpha() for c in line):
            continue

        # Remove leading UI chars
        cleaned = line.lstrip('─━═│┃|⏺✢◯●○◉❯►▶▷◀◁▼▽▲△■□▪▫•·…→←↑↓ ')
        if cleaned and any(c.isalpha() for c in cleaned):
            clean_lines.append(cleaned)

    return '\n'.join(clean_lines)


def format_message(status: str) -> str:
    """Format a simple notification message."""
    if status == "WAITING_FOR_INPUT":
        return "Orca: Need you"
    elif status == "COMPLETE":
        return "Orca: Done"
    elif status == "ERROR":
        return "Orca: Error"
    return ""


class ClaudeWrapper:
    """Wrapper around Claude Code with iMessage notifications."""

    def __init__(self, claude_args: list[str]):
        self.claude_args = claude_args
        self.master_fd = None
        self.pid = None
        self.output_buffer = ""
        self.line_buffer = b""  # Buffer for incomplete lines
        self.should_exit = Event()
        self.old_settings = None
        self.last_status = None
        self.last_status_time = 0

    def handle_sigwinch(self, signum, frame):
        """Handle terminal resize."""
        if self.master_fd:
            rows, cols = get_winsize()
            set_winsize(self.master_fd, rows, cols)

    def handle_sigint(self, signum, frame):
        """Handle Ctrl+C - pass through to child."""
        if self.master_fd:
            os.write(self.master_fd, b'\x03')

    def process_output(self, data: bytes):
        """Process output from Claude with proper line buffering."""
        # Strip focus events (^[[I and ^[[O) - these leak through in raw mode
        data = FOCUS_EVENT_PATTERN.sub(b'', data)
        if not data:
            return

        # Add new data to line buffer
        self.line_buffer += data

        # Process complete lines, keep incomplete line in buffer
        while b'\n' in self.line_buffer:
            line, self.line_buffer = self.line_buffer.split(b'\n', 1)
            self.process_line(line + b'\n')

        # Handle data without newlines (partial lines, control sequences)
        # These are typically interactive UI elements (spinners, progress bars)
        # that need immediate display
        if self.line_buffer:
            buf_str = self.line_buffer.decode("utf-8", errors="replace")

            # Check for complete STATUS pattern (may not have trailing newline)
            match = STATUS_PATTERN.search(buf_str)
            if match:
                # Complete STATUS found - process it now
                self.handle_status(match.group(1))
                # Strip STATUS from display and flush remaining
                display = STATUS_PATTERN.sub('', buf_str)
                if display.strip():
                    display = display.replace('\r\n', '\n').replace('\n', '\r\n')
                    os.write(sys.stdout.fileno(), display.encode())
                self.line_buffer = b""
            elif buf_str.rstrip().endswith(("S", "ST", "STA", "STAT", "STATU", "STATUS", "STATUS=")):
                # Might be partial STATUS - wait briefly
                if len(self.line_buffer) > 50:
                    # Too long, probably not a STATUS line
                    self.flush_line_buffer_raw()
            else:
                # Regular partial line - flush immediately for responsive UI
                self.flush_line_buffer_raw()

    def flush_line_buffer_raw(self):
        """Flush the line buffer to output without transformation.

        Used for partial lines (UI elements, spinners) that need immediate display.
        """
        if self.line_buffer:
            os.write(sys.stdout.fileno(), self.line_buffer)
            self.line_buffer = b""

    def process_line(self, line_bytes: bytes):
        """Process a complete line."""
        text = line_bytes.decode("utf-8", errors="replace")

        # Check for STATUS line
        match = STATUS_PATTERN.search(text)
        if match:
            self.handle_status(match.group(1))
            # Strip the STATUS= portion from display
            display_text = STATUS_PATTERN.sub('', text)
            # If line was ONLY the status, skip output entirely
            if not display_text.strip():
                return
        else:
            display_text = text

        # Buffer for status detection across lines
        self.output_buffer += text
        if len(self.output_buffer) > 3000:
            self.output_buffer = self.output_buffer[-3000:]

        # Output to terminal with proper line endings for raw mode
        # Convert lone \n to \r\n (raw mode disables ONLCR translation)
        display_text = display_text.replace('\r\n', '\n').replace('\n', '\r\n')
        os.write(sys.stdout.fileno(), display_text.encode())

    def handle_status(self, status: str):
        """Handle detected status."""
        now = time.time()

        # Debounce - don't re-trigger same status within 10 seconds
        if status == self.last_status and (now - self.last_status_time) < 10:
            return

        self.last_status = status
        self.last_status_time = now

        # Only notify for actionable statuses
        if status in ("WAITING_FOR_INPUT", "COMPLETE", "ERROR"):
            msg = format_message(status)
            if msg:
                send_imessage(msg)

        # Clear buffer after handling
        self.output_buffer = ""

    def input_reader(self):
        """Read stdin and forward to Claude."""
        try:
            while not self.should_exit.is_set():
                try:
                    ready, _, _ = select.select([sys.stdin], [], [], 0.1)
                    if ready:
                        data = os.read(sys.stdin.fileno(), 1024)
                        if data and self.master_fd:
                            os.write(self.master_fd, data)
                except (OSError, ValueError):
                    break
        except Exception:
            pass

    def run(self):
        """Run the wrapper."""
        claude_cmd = ["claude"] + self.claude_args

        is_tty = sys.stdin.isatty()
        if is_tty:
            self.old_settings = termios.tcgetattr(sys.stdin)

        self.pid, self.master_fd = pty.fork()

        if self.pid == 0:
            os.execvp("claude", claude_cmd)
            sys.exit(1)

        try:
            signal.signal(signal.SIGWINCH, self.handle_sigwinch)
            signal.signal(signal.SIGINT, self.handle_sigint)

            rows, cols = get_winsize()
            set_winsize(self.master_fd, rows, cols)

            if is_tty:
                tty.setraw(sys.stdin.fileno())

            # Start input thread
            from threading import Thread
            input_thread = Thread(target=self.input_reader, daemon=True)
            input_thread.start()

            # Main loop
            while True:
                try:
                    ready, _, _ = select.select([self.master_fd], [], [], 0.1)
                    if ready:
                        try:
                            data = os.read(self.master_fd, 4096)
                            if not data:
                                break
                            self.process_output(data)
                        except OSError:
                            break
                except (InterruptedError, select.error):
                    continue
                except Exception:
                    break

        except Exception:
            pass
        finally:
            self.should_exit.set()
            # Flush any remaining output
            self.flush_line_buffer_raw()
            if self.old_settings and is_tty:
                try:
                    termios.tcsetattr(sys.stdin, termios.TCSADRAIN, self.old_settings)
                except Exception:
                    pass

        exit_code = 0
        if self.pid:
            try:
                _, status = os.waitpid(self.pid, 0)
                exit_code = os.WEXITSTATUS(status) if os.WIFEXITED(status) else 1
            except Exception:
                pass

        return exit_code


def main():
    claude_args = sys.argv[1:]

    try:
        subprocess.run(["which", "claude"], capture_output=True, check=True)
    except subprocess.CalledProcessError:
        print("Error: 'claude' command not found", file=sys.stderr)
        sys.exit(1)

    wrapper = ClaudeWrapper(claude_args)
    sys.exit(wrapper.run())


if __name__ == "__main__":
    main()
