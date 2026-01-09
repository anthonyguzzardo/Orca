"""Claude API client wrapper."""

from typing import Optional

import anthropic

from .config import get_config
from .models import Message

# Default system prompt that instructs Claude about the status protocol
DEFAULT_SYSTEM_PROMPT = """You are operating as a long-running background agent in the Orca orchestration system.

The human is NOT watching you while you work. Your job is to:
- Make progress autonomously
- Detect when you are blocked or need a decision
- Signal your state explicitly via a status line

CRITICAL REQUIREMENT:
Every response you produce MUST end with exactly one status line:
- STATUS=RUNNING - You are making progress and will continue
- STATUS=WAITING_FOR_INPUT - You need human input to proceed
- STATUS=COMPLETE - The task is finished
- STATUS=ERROR - You encountered an unrecoverable problem

Rules:
1. No text after the status line
2. Only interrupt the human (WAITING_FOR_INPUT) when you truly cannot proceed
3. When waiting for input, ask specific questions with numbered options when possible
4. Work autonomously as much as possible
5. Make reasonable assumptions and document them

You are a system component, not a conversational assistant. Be concise and explicit."""


def build_messages(conversation: list[Message]) -> list[dict]:
    """Convert our Message models to Anthropic API format."""
    return [{"role": msg.role, "content": msg.content} for msg in conversation]


async def call_claude(
    messages: list[Message],
    system_prompt: Optional[str] = None,
) -> str:
    """
    Call the Claude API with the given conversation.

    Args:
        messages: List of conversation messages
        system_prompt: Optional system prompt override

    Returns:
        Claude's response text
    """
    config = get_config()

    client = anthropic.Anthropic(api_key=config.anthropic.api_key)

    system = system_prompt or DEFAULT_SYSTEM_PROMPT

    response = client.messages.create(
        model=config.anthropic.model,
        max_tokens=8192,
        system=system,
        messages=build_messages(messages),
    )

    # Extract text content from response
    text_content = ""
    for block in response.content:
        if block.type == "text":
            text_content += block.text

    return text_content


async def call_claude_streaming(
    messages: list[Message],
    system_prompt: Optional[str] = None,
) -> str:
    """
    Call Claude API with streaming (useful for long responses).

    Args:
        messages: List of conversation messages
        system_prompt: Optional system prompt override

    Returns:
        Complete response text
    """
    config = get_config()

    client = anthropic.Anthropic(api_key=config.anthropic.api_key)

    system = system_prompt or DEFAULT_SYSTEM_PROMPT

    full_response = ""

    with client.messages.stream(
        model=config.anthropic.model,
        max_tokens=8192,
        system=system,
        messages=build_messages(messages),
    ) as stream:
        for text in stream.text_stream:
            full_response += text

    return full_response
