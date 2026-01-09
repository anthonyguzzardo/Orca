"""SQLite database operations for Orca."""

import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Generator, Optional

from .config import get_config
from .models import Job, JobStatus, Message


def get_db_path() -> Path:
    """Get the database path from config."""
    config = get_config()
    return Path(config.database.path)


def init_db() -> None:
    """Initialize the database with schema."""
    db_path = get_db_path()
    schema_path = Path(__file__).parent.parent / "schema.sql"

    with sqlite3.connect(db_path) as conn:
        with open(schema_path) as f:
            conn.executescript(f.read())
        conn.commit()


@contextmanager
def get_connection() -> Generator[sqlite3.Connection, None, None]:
    """Get a database connection."""
    conn = sqlite3.connect(get_db_path())
    conn.row_factory = sqlite3.Row
    try:
        yield conn
    finally:
        conn.close()


def create_job(
    name: str,
    initial_task: str,
    system_prompt: Optional[str] = None,
) -> Job:
    """Create a new job."""
    job_id = str(uuid.uuid4())
    now = datetime.utcnow().isoformat()

    with get_connection() as conn:
        conn.execute(
            """
            INSERT INTO jobs (id, name, status, system_prompt, initial_task, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (job_id, name, JobStatus.PENDING.value, system_prompt, initial_task, now, now),
        )

        # Store the initial task as the first user message
        conn.execute(
            """
            INSERT INTO messages (job_id, role, content, created_at)
            VALUES (?, 'user', ?, ?)
            """,
            (job_id, initial_task, now),
        )

        conn.commit()

    return get_job(job_id)


def get_job(job_id: str) -> Optional[Job]:
    """Get a job by ID."""
    with get_connection() as conn:
        row = conn.execute(
            "SELECT * FROM jobs WHERE id = ?", (job_id,)
        ).fetchone()

        if row is None:
            return None

        return _row_to_job(row)


def _row_to_job(row: sqlite3.Row) -> Job:
    """Convert a database row to a Job model."""
    return Job(
        id=row["id"],
        name=row["name"],
        status=JobStatus(row["status"]),
        system_prompt=row["system_prompt"],
        initial_task=row["initial_task"],
        last_response=row["last_response"],
        parsed_status=row["parsed_status"],
        error_message=row["error_message"],
        created_at=datetime.fromisoformat(row["created_at"]),
        updated_at=datetime.fromisoformat(row["updated_at"]),
        completed_at=datetime.fromisoformat(row["completed_at"]) if row["completed_at"] else None,
        notification_count=row["notification_count"] or 0,
    )


def list_jobs(
    status: Optional[JobStatus] = None,
    limit: int = 50,
    offset: int = 0,
) -> tuple[list[Job], int]:
    """List jobs with optional status filter."""
    with get_connection() as conn:
        if status:
            rows = conn.execute(
                """
                SELECT * FROM jobs WHERE status = ?
                ORDER BY updated_at DESC
                LIMIT ? OFFSET ?
                """,
                (status.value, limit, offset),
            ).fetchall()
            total = conn.execute(
                "SELECT COUNT(*) FROM jobs WHERE status = ?",
                (status.value,),
            ).fetchone()[0]
        else:
            rows = conn.execute(
                """
                SELECT * FROM jobs
                ORDER BY updated_at DESC
                LIMIT ? OFFSET ?
                """,
                (limit, offset),
            ).fetchall()
            total = conn.execute("SELECT COUNT(*) FROM jobs").fetchone()[0]

        return [_row_to_job(row) for row in rows], total


def get_pending_jobs() -> list[Job]:
    """Get all jobs that are pending execution."""
    jobs, _ = list_jobs(status=JobStatus.PENDING)
    return jobs


def get_running_jobs() -> list[Job]:
    """Get all jobs that are currently running."""
    jobs, _ = list_jobs(status=JobStatus.RUNNING)
    return jobs


def update_job_status(
    job_id: str,
    status: JobStatus,
    last_response: Optional[str] = None,
    parsed_status: Optional[str] = None,
    error_message: Optional[str] = None,
) -> None:
    """Update job status and related fields."""
    now = datetime.utcnow().isoformat()

    with get_connection() as conn:
        completed_at = now if status in (JobStatus.COMPLETE, JobStatus.ERROR) else None

        conn.execute(
            """
            UPDATE jobs SET
                status = ?,
                last_response = COALESCE(?, last_response),
                parsed_status = COALESCE(?, parsed_status),
                error_message = COALESCE(?, error_message),
                updated_at = ?,
                completed_at = COALESCE(?, completed_at)
            WHERE id = ?
            """,
            (status.value, last_response, parsed_status, error_message, now, completed_at, job_id),
        )
        conn.commit()


def add_message(job_id: str, role: str, content: str) -> None:
    """Add a message to a job's conversation history."""
    now = datetime.utcnow().isoformat()

    with get_connection() as conn:
        conn.execute(
            """
            INSERT INTO messages (job_id, role, content, created_at)
            VALUES (?, ?, ?, ?)
            """,
            (job_id, role, content, now),
        )
        conn.commit()


def get_messages(job_id: str) -> list[Message]:
    """Get all messages for a job."""
    with get_connection() as conn:
        rows = conn.execute(
            """
            SELECT * FROM messages
            WHERE job_id = ?
            ORDER BY created_at ASC
            """,
            (job_id,),
        ).fetchall()

        return [
            Message(
                id=row["id"],
                job_id=row["job_id"],
                role=row["role"],
                content=row["content"],
                created_at=datetime.fromisoformat(row["created_at"]),
            )
            for row in rows
        ]


def add_human_input(job_id: str, input_text: str) -> None:
    """Add human input for a waiting job."""
    now = datetime.utcnow().isoformat()

    with get_connection() as conn:
        conn.execute(
            """
            INSERT INTO human_inputs (job_id, input_text, created_at)
            VALUES (?, ?, ?)
            """,
            (job_id, input_text, now),
        )
        conn.commit()


def get_unprocessed_input(job_id: str) -> Optional[str]:
    """Get the next unprocessed human input for a job."""
    with get_connection() as conn:
        row = conn.execute(
            """
            SELECT id, input_text FROM human_inputs
            WHERE job_id = ? AND processed = 0
            ORDER BY created_at ASC
            LIMIT 1
            """,
            (job_id,),
        ).fetchone()

        if row is None:
            return None

        # Mark as processed
        conn.execute(
            "UPDATE human_inputs SET processed = 1 WHERE id = ?",
            (row["id"],),
        )
        conn.commit()

        return row["input_text"]


def mark_notified(job_id: str) -> None:
    """Mark a job as having been notified."""
    now = datetime.utcnow().isoformat()

    with get_connection() as conn:
        conn.execute(
            """
            UPDATE jobs SET
                last_notified_at = ?,
                notification_count = notification_count + 1
            WHERE id = ?
            """,
            (now, job_id),
        )
        conn.commit()
