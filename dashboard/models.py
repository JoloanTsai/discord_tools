"""
Pydantic models for the dashboard API.
Add new settings fields to ChannelSettings — the frontend will pick them up
automatically as long as you add corresponding UI in app.js.
"""
from pydantic import BaseModel, Field
from typing import Optional


class ChannelSettings(BaseModel):
    """Per-channel configurable settings."""
    utc_offset: int = Field(default=8, ge=-12, le=14)
    language: str   = Field(default="zh-TW")
    # ── extend here in the future ──────────────────────────────────────────
    # e.g. summary_enabled: bool = True
    # e.g. notification_level: str = "normal"


class UsageStats(BaseModel):
    """
    Per-channel usage statistics.
    All fields are optional stubs — hook real data sources as needed.
    """
    messages_stored: int        = 0
    rag_queries_today: int      = 0
    summaries_generated: int    = 0
    # ── extend here in the future ──────────────────────────────────────────
    # e.g. tokens_used: int = 0
