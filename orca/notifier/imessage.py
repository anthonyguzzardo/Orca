"""macOS iMessage notification sender via AppleScript."""

import subprocess
import sys
from pathlib import Path


def _get_config_recipient() -> tuple[str, bool]:
    """Get recipient and enabled status from config, with fallbacks."""
    try:
        from ..config import get_config
        config = get_config()
        return config.imessage.recipient, config.imessage.enabled
    except Exception:
        pass

    # Fallback: read config.toml directly
    install_dir = Path(__file__).parent.parent.parent
    config_paths = [
        Path.cwd() / "config.toml",
        install_dir / "config.toml",  # Installation directory
        Path.home() / ".config" / "orca" / "config.toml",
    ]

    for path in config_paths:
        if path.exists():
            try:
                import tomli
                with open(path, "rb") as f:
                    data = tomli.load(f)
                imsg = data.get("imessage", {})
                return imsg.get("recipient", ""), imsg.get("enabled", True)
            except Exception:
                continue

    return "", True


def send_imessage(message: str, recipient: str | None = None) -> bool:
    """
    Send an iMessage using macOS AppleScript.

    Args:
        message: The message text to send
        recipient: Phone number or email (uses config default if not specified)

    Returns:
        True if sent successfully, False otherwise

    Note:
        This only works on macOS with Messages.app configured.
        The recipient must be reachable via iMessage.
    """
    if sys.platform != "darwin":
        print("[iMessage] Not on macOS, skipping iMessage notification")
        return False

    config_recipient, enabled = _get_config_recipient()

    if not enabled:
        print("[iMessage] iMessage notifications disabled in config")
        return False

    target = recipient or config_recipient

    if not target:
        print("[iMessage] No recipient configured")
        return False

    # Escape special characters for AppleScript
    escaped_message = message.replace("\\", "\\\\").replace('"', '\\"')
    escaped_target = target.replace("\\", "\\\\").replace('"', '\\"')

    # AppleScript to send iMessage
    applescript = f'''
tell application "Messages"
    set targetService to 1st account whose service type = iMessage
    set targetBuddy to participant "{escaped_target}" of targetService
    send "{escaped_message}" to targetBuddy
end tell
'''

    try:
        result = subprocess.run(
            ["osascript", "-e", applescript],
            capture_output=True,
            text=True,
            timeout=30,
        )

        if result.returncode != 0:
            print(f"[iMessage] AppleScript error: {result.stderr}")
            return False

        return True

    except subprocess.TimeoutExpired:
        print("[iMessage] AppleScript timed out")
        return False
    except Exception as e:
        print(f"[iMessage] Failed to send iMessage: {e}")
        return False


def format_imessage(
    job_name: str,
    job_id: str,
    status: str,
    brief_excerpt: str | None = None,
) -> str:
    """
    Format a job notification for iMessage (brief format).

    Args:
        job_name: Name of the job
        job_id: Job ID (truncated for readability)
        status: Current status
        brief_excerpt: Optional brief excerpt from response

    Returns:
        Formatted message string
    """
    short_id = job_id[:8]

    if status == "WAITING_FOR_INPUT":
        msg = f"[Orca] {job_name} needs input\nID: {short_id}"
        if brief_excerpt:
            # Keep iMessage brief
            excerpt = brief_excerpt[:200] + "..." if len(brief_excerpt) > 200 else brief_excerpt
            msg += f"\n\n{excerpt}"
        msg += "\n\nReply via CLI: orca respond"

    elif status == "ERROR":
        msg = f"[Orca] {job_name} ERROR\nID: {short_id}"
        if brief_excerpt:
            excerpt = brief_excerpt[:150] + "..." if len(brief_excerpt) > 150 else brief_excerpt
            msg += f"\n\n{excerpt}"

    else:
        msg = f"[Orca] {job_name}: {status}\nID: {short_id}"

    return msg
