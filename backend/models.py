"""Pydantic models for request/response validation."""

from __future__ import annotations

import uuid
from datetime import datetime
from enum import Enum
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field, HttpUrl


class OutputFormat(str, Enum):
    JSON = "json"
    MARKDOWN = "markdown"
    TEXT = "text"


class ScrapeRequest(BaseModel):
    """Incoming scrape request from the frontend."""

    url: str = Field(..., description="Target URL to scrape")
    query: str = Field(..., description="What information to extract")
    output_format: OutputFormat = Field(
        default=OutputFormat.JSON,
        description="Desired output format",
    )
    custom_headers: Optional[Dict[str, str]] = Field(
        default=None,
        description="Optional custom HTTP headers",
    )
    render_js: bool = Field(
        default=False,
        description="Use headless browser to render JavaScript (for SPAs)",
    )
    target_phone_number: Optional[str] = Field(
        default=None,
        description="Optional phone number to send the formatted result to via SMS",
    )
    delivery_method: str = Field(
        default="sms",
        description="Delivery method for phone alerts (sms or whatsapp)",
    )
    interval_minutes: Optional[int] = Field(
        default=None,
        description="Interval in minutes for automated scraping (5, 15, 30)",
    )


class ScrapeResult(BaseModel):
    """Structured result returned by the scraper."""

    title: Optional[str] = None
    meta_description: Optional[str] = None
    matched_content: List[str] = Field(default_factory=list)
    all_headings: List[str] = Field(default_factory=list)
    all_links: List[Dict[str, str]] = Field(default_factory=list)
    raw_text_snippet: Optional[str] = None
    word_count: int = 0


class ScrapeResponse(BaseModel):
    """Response sent back to the frontend."""

    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    url: str
    query: str
    output_format: OutputFormat
    result: Optional[Any] = None
    formatted_result: Optional[str] = None
    timestamp: str = Field(
        default_factory=lambda: datetime.utcnow().isoformat() + "Z"
    )
    status: str = "success"
    error: Optional[str] = None
    duration_ms: Optional[int] = None

class ScheduleRequest(BaseModel):
    url: str = Field(..., description="Target URL to scrape")
    query: str = Field(..., description="What information to extract")
    output_format: OutputFormat = Field(default=OutputFormat.JSON)
    custom_headers: Optional[Dict[str, str]] = None
    render_js: bool = False
    target_phone_number: Optional[str] = None
    delivery_method: str = "sms"
    use_llm: bool = False
    
    # Scheduling fields
    interval_minutes: int
    stop_condition: Optional[str] = "manual"  # "manual", "max_runs", "stop_time"
    max_runs: Optional[int] = None
    stop_time: Optional[datetime] = None

class ScheduleStatus(BaseModel):
    id: str
    url: str
    task: str
    interval: int
    status: str  # "active", "paused", "stopped", "completed"
    use_llm: bool = False
    next_run: datetime
    runs_completed: int
    max_runs: Optional[int]
    stop_time: Optional[datetime]
    created_at: datetime
    results: List[dict]  # Store last 100 results
    failed_runs: int
    last_run_status: str  # "success", "failed", "running"
    
    # SMS / Delivery Configs
    target_phone_number: Optional[str] = None
    delivery_method: str = "sms"
    output_format: OutputFormat = Field(default=OutputFormat.JSON)

class ScheduleSummary(BaseModel):
    id: str
    url: str
    query: str = ""
    interval: int
    next_run: datetime
    runs_completed: int
    status: str


# ── LLM / Ollama Models ────────────────────────────────────────────────────


class IntelligentScrapeRequest(BaseModel):
    """Request for LLM-enhanced scraping."""

    url: str = Field(..., description="Target URL to scrape")
    query: str = Field(..., description="What information to extract")
    output_format: OutputFormat = Field(default=OutputFormat.JSON)
    render_js: bool = Field(default=False)
    use_llm: bool = Field(default=True, description="Whether to use LLM for extraction")
    target_phone_number: Optional[str] = Field(default=None, description="Phone number for SMS/WhatsApp alerts")
    delivery_method: str = Field(default="sms", description="sms or whatsapp")


class ChatRequest(BaseModel):
    """Chat with the LLM about scraped data."""

    message: str = Field(..., description="User message")
    context: Optional[str] = Field(default=None, description="Scraped content for context")


class ChatResponse(BaseModel):
    """Response from the LLM chat."""

    reply: str
    model_used: str


# ── Nanobot Agentic Models ──────────────────────────────────────────────────


class AgenticGoalRequest(BaseModel):
    """Request for goal-based agentic search."""

    goal: str = Field(..., description="Natural language goal or question")
    context: Optional[str] = Field(default=None, description="Additional context for the agent")
    enable_search: bool = Field(default=True, description="Allow the agent to search the web")


class AgenticResponse(BaseModel):
    """Response from the agentic processing pipeline."""

    answer: str = Field(..., description="Final answer from the agent")
    steps: List[str] = Field(default_factory=list, description="Step-by-step actions the agent took")
    sources: List[str] = Field(default_factory=list, description="URLs visited by the agent")
    duration_ms: int = Field(default=0, description="Total processing time in milliseconds")
    model_used: Optional[str] = Field(default=None, description="LLM model used")
