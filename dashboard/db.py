"""
Database layer: reads/writes channel settings directly into server_info.json.
Uses a threading.Lock to prevent race conditions between the bot and web server.
"""
import sys
import os
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from env_settings import *

import json
import threading
from pathlib import Path
from typing import Optional

from dashboard.config import DEFAULT_CHANNEL_SETTINGS
from dashboard.models import ChannelSettings, UsageStats

from db import get_server_info_json, save_json, get_server_channels, get_server_guild_info, update_server_info_by_g_id_json
from type_hint import GuildInfo

_lock = threading.Lock()


def _load() -> dict:
    server_info_json = get_server_info_json()
    return server_info_json


def _save_json(data: dict, json_save_path = SERVER_INFO_FILE_PATH) -> None:
    save_json(data, json_save_path)


# ── Public API ────────────────────────────────────────────────────────────────

def get_all_guilds() -> dict:
    """Return the full server_info dict (guild_id → GuildInfo)."""
    with _lock:
        return _load()

def get_channels(guild_id: int|str) -> dict:
    """Return the channels dict for a specific guild."""
    with _lock:
        return get_server_channels(guild_id)

def get_guild_info(guild_id: int|str) -> GuildInfo:
    """Return the guild info dict for a specific guild."""
    with _lock:
        return get_server_guild_info(guild_id)

def get_channel_settings(guild_id: str, channel_id: str) -> ChannelSettings:
    """
    Return settings for a specific channel.
    Falls back to DEFAULT_CHANNEL_SETTINGS if the key doesn't exist yet
    (backward-compatible with old server_info.json entries).
    """
    with _lock:
        data = get_channels(guild_id)
        raw: dict = (
            data
            .get(str(channel_id), {})
            .get("settings", {})
        )
    merged = {**DEFAULT_CHANNEL_SETTINGS, **raw}
    return ChannelSettings(**merged)


def save_guild_settings(guild_info: GuildInfo) -> bool:
    """
    Persist channel settings into server_info.json.
    Returns False if the guild/channel doesn't exist in the JSON.
    """
    with _lock:
        update_server_info_by_g_id_json(guild_info)
    return True


def get_usage(guild_id: str, channel_id: str) -> UsageStats:
    """
    Return usage stats for a channel.
    Currently returns stub zeros — replace with real queries as needed.
    """
    # TODO: query real data from SQLite / chroma
    return UsageStats()


if __name__ == "__main__":
    print(ATTACHMENT_FOLD)
