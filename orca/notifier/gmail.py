"""Gmail SMTP notification sender."""

import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

from ..config import get_config


def send_gmail(subject: str, body: str, is_urgent: bool = False) -> bool:
    """
    Send an email via Gmail SMTP.

    Args:
        subject: Email subject
        body: Email body (plain text)
        is_urgent: If True, add [URGENT] prefix

    Returns:
        True if sent successfully, False otherwise
    """
    config = get_config()
    gmail = config.gmail

    if not gmail.enabled:
        print("[Gmail] Gmail notifications disabled")
        return True

    if is_urgent:
        subject = f"[URGENT] {subject}"

    try:
        msg = MIMEMultipart()
        msg["From"] = gmail.sender_email
        msg["To"] = gmail.recipient_email
        msg["Subject"] = subject

        msg.attach(MIMEText(body, "plain"))

        with smtplib.SMTP(gmail.smtp_server, gmail.smtp_port) as server:
            server.starttls()
            server.login(gmail.sender_email, gmail.app_password)
            server.send_message(msg)

        return True

    except Exception as e:
        print(f"[Gmail] Failed to send email: {e}")
        return False


def format_job_email(
    job_name: str,
    job_id: str,
    status: str,
    response_excerpt: str,
    api_url: str = "http://localhost:8000",
) -> tuple[str, str]:
    """
    Format a job notification email.

    Returns:
        Tuple of (subject, body)
    """
    if status == "WAITING_FOR_INPUT":
        subject = f"Orca: {job_name} needs your input"
        body = f"""Job "{job_name}" is waiting for your input.

Job ID: {job_id}

Claude's message:
---
{response_excerpt}
---

To respond, send a POST request:
curl -X POST {api_url}/jobs/{job_id}/input \\
  -H "Content-Type: application/json" \\
  -d '{{"input_text": "your response here"}}'

Or use the CLI:
orca respond {job_id} "your response here"
"""

    elif status == "ERROR":
        subject = f"Orca: {job_name} encountered an error"
        body = f"""Job "{job_name}" encountered an error.

Job ID: {job_id}

Error details:
---
{response_excerpt}
---

To view full details:
curl {api_url}/jobs/{job_id}
"""

    elif status == "COMPLETE":
        subject = f"Orca: {job_name} completed"
        body = f"""Job "{job_name}" has completed successfully.

Job ID: {job_id}

Final response:
---
{response_excerpt}
---

To view full conversation:
curl {api_url}/jobs/{job_id}
"""

    else:
        subject = f"Orca: {job_name} status update"
        body = f"""Job "{job_name}" status: {status}

Job ID: {job_id}

Latest response:
---
{response_excerpt}
---
"""

    return subject, body
