"""Command-line interface for Orca."""

import argparse
import json
import sys
from pathlib import Path

import httpx

from . import database as db
from .config import load_config

DEFAULT_API_URL = "http://localhost:8000"


def cmd_start(args):
    """Start the Orca server."""
    from .main import run_server

    load_config(Path(args.config) if args.config else None)
    db.init_db()

    print(f"Starting Orca server on {args.host}:{args.port}")
    run_server(host=args.host, port=args.port)


def cmd_init_db(args):
    """Initialize the database."""
    load_config(Path(args.config) if args.config else None)
    db.init_db()
    print(f"Database initialized at {db.get_db_path()}")


def cmd_submit(args):
    """Submit a new job."""
    url = f"{args.api}/jobs"

    payload = {
        "name": args.name,
        "task": args.task,
    }

    if args.system_prompt:
        payload["system_prompt"] = args.system_prompt

    try:
        response = httpx.post(url, json=payload, timeout=30)
        response.raise_for_status()
        job = response.json()
        print(f"Job created: {job['id']}")
        print(f"Name: {job['name']}")
        print(f"Status: {job['status']}")
    except httpx.RequestError as e:
        print(f"Error connecting to Orca: {e}", file=sys.stderr)
        sys.exit(1)
    except httpx.HTTPStatusError as e:
        print(f"Error: {e.response.text}", file=sys.stderr)
        sys.exit(1)


def cmd_list(args):
    """List jobs."""
    url = f"{args.api}/jobs"
    params = {}

    if args.status:
        params["status"] = args.status

    try:
        response = httpx.get(url, params=params, timeout=30)
        response.raise_for_status()
        data = response.json()

        if not data["jobs"]:
            print("No jobs found")
            return

        print(f"{'ID':<12} {'Name':<25} {'Status':<20} {'Updated':<20}")
        print("-" * 80)

        for job in data["jobs"]:
            job_id = job["id"][:8] + "..."
            name = job["name"][:23] + ".." if len(job["name"]) > 25 else job["name"]
            status = job["status"]
            updated = job["updated_at"][:19]
            print(f"{job_id:<12} {name:<25} {status:<20} {updated:<20}")

    except httpx.RequestError as e:
        print(f"Error connecting to Orca: {e}", file=sys.stderr)
        sys.exit(1)


def cmd_status(args):
    """Get job status and details."""
    url = f"{args.api}/jobs/{args.job_id}"

    try:
        response = httpx.get(url, timeout=30)
        response.raise_for_status()
        data = response.json()

        job = data["job"]
        print(f"Job: {job['name']}")
        print(f"ID: {job['id']}")
        print(f"Status: {job['status']}")
        print(f"Created: {job['created_at']}")
        print(f"Updated: {job['updated_at']}")

        if job.get("error_message"):
            print(f"Error: {job['error_message']}")

        print("\n--- Conversation ---")
        for msg in data["messages"]:
            role = msg["role"].upper()
            content = msg["content"]
            print(f"\n[{role}]")
            print(content)

    except httpx.HTTPStatusError as e:
        if e.response.status_code == 404:
            print(f"Job not found: {args.job_id}", file=sys.stderr)
        else:
            print(f"Error: {e.response.text}", file=sys.stderr)
        sys.exit(1)
    except httpx.RequestError as e:
        print(f"Error connecting to Orca: {e}", file=sys.stderr)
        sys.exit(1)


def cmd_respond(args):
    """Provide input to a waiting job."""
    url = f"{args.api}/jobs/{args.job_id}/input"

    # Join all input parts if provided as multiple args
    input_text = " ".join(args.input) if args.input else None

    # If no input provided, read from stdin
    if not input_text:
        print("Enter your response (Ctrl+D to finish):")
        input_text = sys.stdin.read().strip()

    if not input_text:
        print("No input provided", file=sys.stderr)
        sys.exit(1)

    try:
        response = httpx.post(
            url,
            json={"input_text": input_text},
            timeout=30,
        )
        response.raise_for_status()
        job = response.json()
        print(f"Input submitted to job {job['id'][:8]}")
        print(f"Status: {job['status']}")

    except httpx.HTTPStatusError as e:
        if e.response.status_code == 404:
            print(f"Job not found: {args.job_id}", file=sys.stderr)
        else:
            print(f"Error: {e.response.text}", file=sys.stderr)
        sys.exit(1)
    except httpx.RequestError as e:
        print(f"Error connecting to Orca: {e}", file=sys.stderr)
        sys.exit(1)


def cmd_cancel(args):
    """Cancel a job."""
    url = f"{args.api}/jobs/{args.job_id}"

    try:
        response = httpx.delete(url, timeout=30)
        response.raise_for_status()
        print(f"Job {args.job_id[:8]} cancelled")

    except httpx.HTTPStatusError as e:
        if e.response.status_code == 404:
            print(f"Job not found: {args.job_id}", file=sys.stderr)
        else:
            print(f"Error: {e.response.text}", file=sys.stderr)
        sys.exit(1)
    except httpx.RequestError as e:
        print(f"Error connecting to Orca: {e}", file=sys.stderr)
        sys.exit(1)


def cmd_run(args):
    """Run Claude Code with Orca iMessage integration."""
    from .launcher import main as launcher_main

    # Pass remaining args to the launcher
    sys.argv = ["orca"] + args.claude_args
    sys.exit(launcher_main())


def cmd_watcher(args):
    """Manage the iMessage watcher daemon."""
    from .hooks.imessage_watcher import (
        run_watcher,
        get_recipient,
        is_already_running,
        WATCHER_PID_FILE,
    )
    import os
    import signal

    if args.action == "start":
        if is_already_running():
            print("Watcher is already running")
            return

        recipient = args.recipient or get_recipient()
        if not recipient:
            print("No recipient configured. Set [imessage] recipient in config.toml", file=sys.stderr)
            sys.exit(1)

        if args.foreground:
            print(f"Starting watcher for {recipient} (foreground)...")
            run_watcher(recipient, args.interval)
        else:
            # Daemonize
            pid = os.fork()
            if pid > 0:
                print(f"Watcher started (PID {pid})")
                return
            os.setsid()
            run_watcher(recipient, args.interval)

    elif args.action == "stop":
        if not WATCHER_PID_FILE.exists():
            print("Watcher is not running")
            return

        try:
            pid = int(WATCHER_PID_FILE.read_text().strip())
            os.kill(pid, signal.SIGTERM)
            print(f"Stopped watcher (PID {pid})")
            WATCHER_PID_FILE.unlink()
        except (ProcessLookupError, ValueError):
            print("Watcher is not running (stale PID file removed)")
            try:
                WATCHER_PID_FILE.unlink()
            except Exception:
                pass

    elif args.action == "status":
        if is_already_running():
            pid = int(WATCHER_PID_FILE.read_text().strip())
            print(f"Watcher is running (PID {pid})")
        else:
            print("Watcher is not running")


def main():
    """Main CLI entry point."""
    parser = argparse.ArgumentParser(
        prog="orca",
        description="Orca - Local-first orchestration for long-running Claude jobs",
    )
    parser.add_argument(
        "--config",
        "-c",
        help="Path to config.toml",
    )
    parser.add_argument(
        "--api",
        default=DEFAULT_API_URL,
        help=f"API URL (default: {DEFAULT_API_URL})",
    )

    subparsers = parser.add_subparsers(dest="command", help="Commands")

    # start command
    start_parser = subparsers.add_parser("start", help="Start the Orca server")
    start_parser.add_argument("--host", default="0.0.0.0", help="Host to bind to")
    start_parser.add_argument("--port", "-p", type=int, default=8000, help="Port to bind to")
    start_parser.set_defaults(func=cmd_start)

    # init-db command
    init_parser = subparsers.add_parser("init-db", help="Initialize the database")
    init_parser.set_defaults(func=cmd_init_db)

    # submit command
    submit_parser = subparsers.add_parser("submit", help="Submit a new job")
    submit_parser.add_argument("name", help="Job name")
    submit_parser.add_argument("task", help="Task description for Claude")
    submit_parser.add_argument(
        "--system-prompt",
        "-s",
        help="Optional system prompt override",
    )
    submit_parser.set_defaults(func=cmd_submit)

    # list command
    list_parser = subparsers.add_parser("list", help="List jobs")
    list_parser.add_argument(
        "--status",
        choices=["pending", "running", "waiting_for_input", "complete", "error"],
        help="Filter by status",
    )
    list_parser.set_defaults(func=cmd_list)

    # status command
    status_parser = subparsers.add_parser("status", help="Get job status and details")
    status_parser.add_argument("job_id", help="Job ID")
    status_parser.set_defaults(func=cmd_status)

    # respond command
    respond_parser = subparsers.add_parser("respond", help="Provide input to a waiting job")
    respond_parser.add_argument("job_id", help="Job ID")
    respond_parser.add_argument("input", nargs="*", help="Response text (or pipe via stdin)")
    respond_parser.set_defaults(func=cmd_respond)

    # cancel command
    cancel_parser = subparsers.add_parser("cancel", help="Cancel a job")
    cancel_parser.add_argument("job_id", help="Job ID")
    cancel_parser.set_defaults(func=cmd_cancel)

    # run command - launches Claude Code with iMessage integration
    run_parser = subparsers.add_parser(
        "run",
        help="Run Claude Code with iMessage integration",
        description="Launch Claude Code with bi-directional iMessage notifications",
    )
    run_parser.add_argument(
        "claude_args",
        nargs="*",
        help="Arguments to pass to Claude Code",
    )
    run_parser.set_defaults(func=cmd_run)

    # watcher command - manage iMessage watcher daemon
    watcher_parser = subparsers.add_parser(
        "watcher",
        help="Manage the iMessage watcher daemon",
    )
    watcher_parser.add_argument(
        "action",
        choices=["start", "stop", "status"],
        help="Action to perform",
    )
    watcher_parser.add_argument(
        "--recipient", "-r",
        help="Phone/email to watch for messages from",
    )
    watcher_parser.add_argument(
        "--interval", "-i",
        type=float,
        default=2.0,
        help="Poll interval in seconds (default: 2)",
    )
    watcher_parser.add_argument(
        "--foreground", "-f",
        action="store_true",
        help="Run in foreground instead of daemonizing",
    )
    watcher_parser.set_defaults(func=cmd_watcher)

    args = parser.parse_args()

    if not args.command:
        parser.print_help()
        sys.exit(1)

    args.func(args)


if __name__ == "__main__":
    main()
