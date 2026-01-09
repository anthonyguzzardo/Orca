"""Parse Claude response status lines."""

import re
from typing import Optional, Tuple

from .models import ClaudeStatus

# Pattern to match STATUS= line at the end of a response
STATUS_PATTERN = re.compile(
    r"STATUS=(RUNNING|WAITING_FOR_INPUT|COMPLETE|ERROR)\s*$",
    re.MULTILINE,
)


def parse_status(response: str) -> Tuple[Optional[ClaudeStatus], str]:
    """
    Parse the status from a Claude response.

    Returns:
        Tuple of (status, response_body)
        - status: The parsed ClaudeStatus, or None if not found
        - response_body: The response with the status line removed
    """
    if not response:
        return None, response

    # Look for status pattern
    match = STATUS_PATTERN.search(response)

    if match:
        status_str = match.group(1)
        status = ClaudeStatus(status_str)

        # Remove the status line from the response body
        response_body = response[: match.start()].rstrip()

        return status, response_body

    return None, response


def validate_status_format(response: str) -> bool:
    """
    Check if a response has a valid status line at the end.

    Returns True if the response ends with a properly formatted STATUS= line.
    """
    return STATUS_PATTERN.search(response) is not None


def extract_last_lines(response: str, n: int = 5) -> str:
    """
    Extract the last n lines of a response (useful for debugging).
    """
    lines = response.strip().split("\n")
    return "\n".join(lines[-n:])
