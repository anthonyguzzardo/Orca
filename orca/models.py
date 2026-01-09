"""Pydantic models for Orca."""

from datetime import datetime
from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field


class JobStatus(str, Enum):
    """Job status values."""

    PENDING = "pending"
    RUNNING = "running"
    WAITING_FOR_INPUT = "waiting_for_input"
    COMPLETE = "complete"
    ERROR = "error"


class ClaudeStatus(str, Enum):
    """Claude response status values (parsed from STATUS= line)."""

    RUNNING = "RUNNING"
    WAITING_FOR_INPUT = "WAITING_FOR_INPUT"
    COMPLETE = "COMPLETE"
    ERROR = "ERROR"


class CreateJobRequest(BaseModel):
    """Request to create a new job."""

    name: str = Field(..., description="Human-readable job name")
    task: str = Field(..., description="The task for Claude to execute")
    system_prompt: Optional[str] = Field(
        None, description="Optional system prompt override"
    )


class HumanInputRequest(BaseModel):
    """Request to provide human input for a waiting job."""

    input_text: str = Field(..., description="Human response to Claude's question")


class Job(BaseModel):
    """Job representation."""

    id: str
    name: str
    status: JobStatus
    system_prompt: Optional[str] = None
    initial_task: str
    last_response: Optional[str] = None
    parsed_status: Optional[str] = None
    error_message: Optional[str] = None
    created_at: datetime
    updated_at: datetime
    completed_at: Optional[datetime] = None
    notification_count: int = 0


class Message(BaseModel):
    """Conversation message."""

    id: int
    job_id: str
    role: str  # 'user' or 'assistant'
    content: str
    created_at: datetime


class JobListResponse(BaseModel):
    """Response for job listing."""

    jobs: list[Job]
    total: int


class JobDetailResponse(BaseModel):
    """Detailed job response with messages."""

    job: Job
    messages: list[Message]
