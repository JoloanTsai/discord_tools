"""
FastAPI application — all routes for the Discord Activity dashboard.
Uses Bearer token auth (from the Discord Embedded App SDK flow) instead of cookies.
"""
from pathlib import Path
from typing import Optional

import httpx
from fastapi import FastAPI, Request, Header, HTTPException, Body
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware

from dashboard.config import (
    SUPPORTED_LANGUAGES, UTC_MIN, UTC_MAX,
    DISCORD_CLIENT_ID, DISCORD_CLIENT_SECRET,
    DISCORD_TOKEN_URL, DISCORD_API_BASE,
)
from dashboard import db
from dashboard.models import ChannelSettings

from type_hint import *

app = FastAPI(title="Discord Bot Dashboard")

# CORS — Discord iframes need this
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
    allow_credentials=True,
)


# ── Auth helpers ──────────────────────────────────────────────────────────────

async def _get_discord_user(access_token: str) -> dict:
    """Fetch Discord user info using an access_token."""
    async with httpx.AsyncClient() as client:
        resp = await client.get(
            f"{DISCORD_API_BASE}/users/@me",
            headers={"Authorization": f"Bearer {access_token}"},
        )
    if resp.status_code != 200:
        raise HTTPException(401, "Invalid or expired token")
    return resp.json()


def _extract_token(authorization: Optional[str]) -> str:
    """Extract Bearer token from Authorization header."""
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(401, "Missing or invalid Authorization header")
    return authorization[7:]


# ── OAuth2 token exchange (for Discord Embedded App SDK) ──────────────────────

@app.post("/api/token")
async def api_token(request: Request):
    """
    The frontend (inside Discord iframe) calls discordSdk.commands.authorize()
    to get an OAuth2 code, then sends it here to exchange for an access_token.
    """
    body = await request.json()
    code = body.get("code")
    if not code:
        raise HTTPException(400, "Missing 'code' in request body")

    async with httpx.AsyncClient() as client:
        resp = await client.post(
            DISCORD_TOKEN_URL,
            data={
                "client_id":     DISCORD_CLIENT_ID,
                "client_secret": DISCORD_CLIENT_SECRET,
                "grant_type":    "authorization_code",
                "code":          code,
            },
            headers={"Content-Type": "application/x-www-form-urlencoded"},
        )

    if resp.status_code != 200:
        raise HTTPException(502, f"Discord token exchange failed: {resp.text}")

    data = resp.json()
    return {"access_token": data.get("access_token")}


# ── User info ─────────────────────────────────────────────────────────────────

@app.get("/api/me")
async def api_me(authorization: Optional[str] = Header(default=None)):
    token = _extract_token(authorization)
    user = await _get_discord_user(token)
    return {
        "user_id":  user["id"],
        "username": user.get("global_name") or user.get("username"),
        "avatar":   user.get("avatar"),
    }


# ── Config ────────────────────────────────────────────────────────────────────

@app.get("/api/config")
async def api_config():
    """Return static config: language list and UTC range (frontend reads this)."""
    return {
        "languages": SUPPORTED_LANGUAGES,
        "utc_range": {"min": UTC_MIN, "max": UTC_MAX},
    }


@app.get("/api/server-info")
async def api_server_info(authorization: Optional[str] = Header(default=None)):
    """Return the full server_info dict for previewing/debugging."""
    # Note: In production, you might want strict auth for this, 
    # but for preview/internal use, it's fine.
    _extract_token(authorization)
    return db.get_all_guilds()


# ── Guild channels ────────────────────────────────────────────────────────────

@app.get("/api/guilds/{guild_id}")
async def api_guild_info(
    guild_id: str,
    authorization: Optional[str] = Header(default=None),
):
    _extract_token(authorization)
    return db.get_guild_info(guild_id)


@app.get("/api/guilds/{guild_id}/channels")
async def api_channels(
    guild_id: str,
    authorization: Optional[str] = Header(default=None),
):
    '''
    has_permission == True 的頻道才會回傳
    '''
    _extract_token(authorization)

    channels = db.get_channels(guild_id)
    if channels is None:
        raise HTTPException(404, "Guild not found")
    
    result = [
        ch for ch in channels.values()
        if ch.get("has_permission") and ch.get("channel_type") not in ("category", "voice")
    ]
    return result


@app.put("/api/guilds/{guild_id}")
async def update_guild_info(
    guild_id: str,
    guild_info: GuildInfo = Body(...),
    authorization: Optional[str] = Header(default=None),
):
    """Update guild information with provided data."""
    _extract_token(authorization)
    
    # 修正 Javascript 丟失精準度的問題 (Discord ID超過安全整數)
    guild_info["guild_id"] = int(guild_id)
    if "channels" in guild_info:
        for ch_key, ch_data in guild_info["channels"].items():
            ch_data["channel_id"] = int(ch_key)
            
    db.save_guild_settings(guild_info)
    return {"ok": True}





# ── Channel settings ──────────────────────────────────────────────────────────

@app.get("/api/guilds/{guild_id}/channels/{channel_id}/settings")
async def api_get_settings(
    guild_id: str,
    channel_id: str,
    authorization: Optional[str] = Header(default=None),
):
    _extract_token(authorization)
    return db.get_channel_settings(guild_id, channel_id)


@app.post("/api/guilds/{guild_id}/channels/{channel_id}/settings")
async def api_save_settings(
    guild_id: str,
    channel_id: str,
    body: ChannelSettings,
    authorization: Optional[str] = Header(default=None),
):
    _extract_token(authorization)
    ok = db.save_channel_settings(guild_id, channel_id, body)
    if not ok:
        raise HTTPException(404, "Guild or channel not found in server_info.json")
    return {"ok": True}


# ── Usage stats ───────────────────────────────────────────────────────────────

@app.get("/api/guilds/{guild_id}/channels/{channel_id}/usage")
async def api_usage(
    guild_id: str,
    channel_id: str,
    authorization: Optional[str] = Header(default=None),
):
    _extract_token(authorization)
    return db.get_usage(guild_id, channel_id)
