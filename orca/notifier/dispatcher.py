"""Notification dispatcher - routes notifications based on job status."""

from ..models import ClaudeStatus, Job
from .gmail import format_job_email, send_gmail
from .imessage import format_imessage, send_imessage


def notify_job_status(
    job: Job,
    status: ClaudeStatus,
    response_body: str,
) -> bool:
    """
    Dispatch notifications based on job status.

    Notification rules:
    - WAITING_FOR_INPUT: iMessage + Gmail (urgent)
    - ERROR: iMessage + Gmail (urgent)
    - COMPLETE: Gmail only (non-urgent)
    - RUNNING: No notifications

    Args:
        job: The job object
        status: Parsed Claude status
        response_body: The response text (without status line)

    Returns:
        True if all notifications sent successfully
    """
    if status == ClaudeStatus.RUNNING:
        # No notifications for running jobs
        return True

    success = True

    # Get a reasonable excerpt for notifications
    excerpt = _get_excerpt(response_body, max_length=1000)
    brief_excerpt = _get_excerpt(response_body, max_length=200)

    if status == ClaudeStatus.WAITING_FOR_INPUT:
        # Urgent: iMessage + Gmail
        imsg = format_imessage(job.name, job.id, "WAITING_FOR_INPUT", brief_excerpt)
        if not send_imessage(imsg):
            success = False

        subject, body = format_job_email(
            job.name, job.id, "WAITING_FOR_INPUT", excerpt
        )
        if not send_gmail(subject, body, is_urgent=True):
            success = False

    elif status == ClaudeStatus.ERROR:
        # Urgent: iMessage + Gmail
        imsg = format_imessage(job.name, job.id, "ERROR", brief_excerpt)
        if not send_imessage(imsg):
            success = False

        subject, body = format_job_email(job.name, job.id, "ERROR", excerpt)
        if not send_gmail(subject, body, is_urgent=True):
            success = False

    elif status == ClaudeStatus.COMPLETE:
        # Non-urgent: Gmail only
        subject, body = format_job_email(job.name, job.id, "COMPLETE", excerpt)
        if not send_gmail(subject, body, is_urgent=False):
            success = False

    return success


def _get_excerpt(text: str, max_length: int = 500) -> str:
    """Extract a reasonable excerpt from response text."""
    if not text:
        return "(no content)"

    text = text.strip()

    if len(text) <= max_length:
        return text

    # Try to break at a sentence or paragraph
    truncated = text[:max_length]

    # Look for last paragraph break
    last_para = truncated.rfind("\n\n")
    if last_para > max_length // 2:
        return truncated[:last_para] + "\n..."

    # Look for last sentence
    for end_char in [".", "!", "?"]:
        last_sentence = truncated.rfind(end_char)
        if last_sentence > max_length // 2:
            return truncated[: last_sentence + 1] + "..."

    # Just truncate at word boundary
    last_space = truncated.rfind(" ")
    if last_space > max_length // 2:
        return truncated[:last_space] + "..."

    return truncated + "..."
