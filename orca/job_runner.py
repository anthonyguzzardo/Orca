"""Job runner - the core orchestration loop for Orca."""

import asyncio
import signal
import sys
from datetime import datetime

from . import database as db
from .claude_client import call_claude
from .config import get_config
from .models import ClaudeStatus, Job, JobStatus
from .notifier import notify_job_status
from .status_parser import parse_status


class JobRunner:
    """
    The main job runner that orchestrates Claude jobs.

    Responsibilities:
    - Poll for pending jobs
    - Execute jobs by calling Claude
    - Parse status from responses
    - Dispatch notifications
    - Handle human input resumption
    """

    def __init__(self):
        self.running = False
        self.current_job: Job | None = None

    async def start(self):
        """Start the job runner loop."""
        self.running = True
        config = get_config()

        print(f"[Runner] Starting job runner (poll interval: {config.worker.poll_interval}s)")

        # Set up signal handlers for graceful shutdown
        signal.signal(signal.SIGINT, self._handle_shutdown)
        signal.signal(signal.SIGTERM, self._handle_shutdown)

        while self.running:
            try:
                await self._tick()
            except Exception as e:
                print(f"[Runner] Error in tick: {e}")

            await asyncio.sleep(config.worker.poll_interval)

        print("[Runner] Job runner stopped")

    def _handle_shutdown(self, signum, frame):
        """Handle shutdown signal."""
        print("\n[Runner] Shutdown signal received")
        self.running = False

    async def _tick(self):
        """Single tick of the job runner loop."""
        # Check for jobs waiting for input that now have input
        await self._check_waiting_jobs()

        # Check for pending jobs to start
        await self._check_pending_jobs()

        # Check for running jobs to continue
        await self._check_running_jobs()

    async def _check_waiting_jobs(self):
        """Check if any waiting jobs have received human input."""
        jobs, _ = db.list_jobs(status=JobStatus.WAITING_FOR_INPUT)

        for job in jobs:
            human_input = db.get_unprocessed_input(job.id)
            if human_input:
                print(f"[Runner] Job {job.id[:8]} received human input, resuming")
                await self._resume_with_input(job, human_input)

    async def _check_pending_jobs(self):
        """Start pending jobs."""
        jobs = db.get_pending_jobs()

        for job in jobs:
            print(f"[Runner] Starting job: {job.name} ({job.id[:8]})")
            await self._execute_job(job)

    async def _check_running_jobs(self):
        """Continue running jobs (if Claude indicated RUNNING)."""
        jobs = db.get_running_jobs()

        for job in jobs:
            # For RUNNING status, we continue the conversation
            # by sending a continuation prompt
            print(f"[Runner] Continuing job: {job.name} ({job.id[:8]})")
            await self._continue_job(job)

    async def _execute_job(self, job: Job):
        """Execute a job by calling Claude."""
        self.current_job = job

        # Update status to running
        db.update_job_status(job.id, JobStatus.RUNNING)

        # Get conversation history
        messages = db.get_messages(job.id)

        try:
            # Call Claude
            response = await call_claude(messages, job.system_prompt)

            # Process the response
            await self._process_response(job, response)

        except Exception as e:
            print(f"[Runner] Error executing job {job.id[:8]}: {e}")
            db.update_job_status(
                job.id,
                JobStatus.ERROR,
                error_message=str(e),
            )
            # Notify about error
            notify_job_status(job, ClaudeStatus.ERROR, f"Execution error: {e}")

        self.current_job = None

    async def _continue_job(self, job: Job):
        """Continue a running job with a continuation prompt."""
        self.current_job = job

        # Add continuation message
        continuation = "Continue. If you are done, end with STATUS=COMPLETE."
        db.add_message(job.id, "user", continuation)

        messages = db.get_messages(job.id)

        try:
            response = await call_claude(messages, job.system_prompt)
            await self._process_response(job, response)

        except Exception as e:
            print(f"[Runner] Error continuing job {job.id[:8]}: {e}")
            db.update_job_status(
                job.id,
                JobStatus.ERROR,
                error_message=str(e),
            )

        self.current_job = None

    async def _resume_with_input(self, job: Job, human_input: str):
        """Resume a waiting job with human input."""
        self.current_job = job

        # Add human input as a user message
        db.add_message(job.id, "user", human_input)

        # Update status to running
        db.update_job_status(job.id, JobStatus.RUNNING)

        messages = db.get_messages(job.id)

        try:
            response = await call_claude(messages, job.system_prompt)
            await self._process_response(job, response)

        except Exception as e:
            print(f"[Runner] Error resuming job {job.id[:8]}: {e}")
            db.update_job_status(
                job.id,
                JobStatus.ERROR,
                error_message=str(e),
            )

        self.current_job = None

    async def _process_response(self, job: Job, response: str):
        """Process Claude's response - parse status and take action."""
        # Store the response as an assistant message
        db.add_message(job.id, "assistant", response)

        # Parse status
        status, response_body = parse_status(response)

        if status is None:
            # No valid status line - treat as error
            print(f"[Runner] Job {job.id[:8]} response missing STATUS line")
            db.update_job_status(
                job.id,
                JobStatus.ERROR,
                last_response=response,
                error_message="Response missing required STATUS= line",
            )
            notify_job_status(
                job,
                ClaudeStatus.ERROR,
                "Claude response missing required STATUS= line. Last response:\n\n" + response[-500:],
            )
            return

        print(f"[Runner] Job {job.id[:8]} status: {status.value}")

        # Map Claude status to job status
        status_map = {
            ClaudeStatus.RUNNING: JobStatus.RUNNING,
            ClaudeStatus.WAITING_FOR_INPUT: JobStatus.WAITING_FOR_INPUT,
            ClaudeStatus.COMPLETE: JobStatus.COMPLETE,
            ClaudeStatus.ERROR: JobStatus.ERROR,
        }

        new_status = status_map[status]

        # Update job
        db.update_job_status(
            job.id,
            new_status,
            last_response=response,
            parsed_status=status.value,
        )

        # Refresh job object for notifications
        updated_job = db.get_job(job.id)

        # Send notifications based on status
        if status != ClaudeStatus.RUNNING:
            notify_job_status(updated_job, status, response_body)
            db.mark_notified(job.id)


async def run_single_job(job_id: str):
    """Run a single job to completion (for testing/CLI)."""
    job = db.get_job(job_id)
    if not job:
        print(f"Job {job_id} not found")
        return

    runner = JobRunner()
    await runner._execute_job(job)


def start_runner():
    """Entry point to start the job runner."""
    runner = JobRunner()
    asyncio.run(runner.start())
