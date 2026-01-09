"""FastAPI application for Orca."""

import asyncio
from contextlib import asynccontextmanager
from typing import Optional

from fastapi import FastAPI, HTTPException, Query

from . import database as db
from .config import load_config
from .job_runner import JobRunner
from .models import (
    CreateJobRequest,
    HumanInputRequest,
    Job,
    JobDetailResponse,
    JobListResponse,
    JobStatus,
)

# Global runner instance
runner: Optional[JobRunner] = None
runner_task: Optional[asyncio.Task] = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan - start/stop the job runner."""
    global runner, runner_task

    # Load config and init database
    load_config()
    db.init_db()

    # Start the job runner in background
    runner = JobRunner()
    runner_task = asyncio.create_task(runner.start())

    print("[Orca] Server started")

    yield

    # Shutdown
    print("[Orca] Shutting down...")
    if runner:
        runner.running = False
    if runner_task:
        runner_task.cancel()
        try:
            await runner_task
        except asyncio.CancelledError:
            pass


app = FastAPI(
    title="Orca",
    description="Local-first orchestration for long-running Claude jobs",
    version="0.1.0",
    lifespan=lifespan,
)


@app.get("/health")
async def health_check():
    """Health check endpoint."""
    return {"status": "ok", "runner_active": runner is not None and runner.running}


@app.post("/jobs", response_model=Job)
async def create_job(request: CreateJobRequest):
    """
    Create a new job.

    The job will be picked up by the runner and executed asynchronously.
    """
    job = db.create_job(
        name=request.name,
        initial_task=request.task,
        system_prompt=request.system_prompt,
    )
    return job


@app.get("/jobs", response_model=JobListResponse)
async def list_jobs(
    status: Optional[JobStatus] = Query(None, description="Filter by status"),
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0),
):
    """List all jobs with optional status filter."""
    jobs, total = db.list_jobs(status=status, limit=limit, offset=offset)
    return JobListResponse(jobs=jobs, total=total)


@app.get("/jobs/{job_id}", response_model=JobDetailResponse)
async def get_job(job_id: str):
    """Get a job by ID with full conversation history."""
    job = db.get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")

    messages = db.get_messages(job_id)
    return JobDetailResponse(job=job, messages=messages)


@app.post("/jobs/{job_id}/input", response_model=Job)
async def provide_input(job_id: str, request: HumanInputRequest):
    """
    Provide human input for a job waiting for input.

    The job will resume processing with the provided input.
    """
    job = db.get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")

    if job.status != JobStatus.WAITING_FOR_INPUT:
        raise HTTPException(
            status_code=400,
            detail=f"Job is not waiting for input (status: {job.status.value})",
        )

    db.add_human_input(job_id, request.input_text)

    # Return updated job
    return db.get_job(job_id)


@app.delete("/jobs/{job_id}")
async def delete_job(job_id: str):
    """Cancel/delete a job."""
    job = db.get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")

    # For now, just mark as error with cancellation message
    if job.status not in (JobStatus.COMPLETE, JobStatus.ERROR):
        db.update_job_status(
            job_id,
            JobStatus.ERROR,
            error_message="Job cancelled by user",
        )

    return {"status": "cancelled", "job_id": job_id}


@app.get("/jobs/{job_id}/messages")
async def get_messages(job_id: str):
    """Get the conversation history for a job."""
    job = db.get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")

    messages = db.get_messages(job_id)
    return {"job_id": job_id, "messages": messages}


def run_server(host: str = "0.0.0.0", port: int = 8000):
    """Run the FastAPI server."""
    import uvicorn

    uvicorn.run(app, host=host, port=port)
