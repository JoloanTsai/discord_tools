from collections.abc import Iterable
import os
from pathlib import Path

current_file = Path(__file__).resolve()
PROJECT_ROOT = current_file.parent


# Save Path
ATTACHMENT_FOLD = PROJECT_ROOT / 'atacchments'
CHAT_FOLD = PROJECT_ROOT / 'chat_history'
SERVER_INFO_FILE_PATH = PROJECT_ROOT / 'server_info.json'
EMBEDDING_FOLD= PROJECT_ROOT / 'rag/embeddings'
CHROMA_CLIENT_PATH = EMBEDDING_FOLD / 'chroma'

DB_FILE = CHAT_FOLD / 'test.db'

DEFAULT_COLLECTION_NAME = 'dc_chat'
CHANNEL_TYPE : Iterable|str|None = {'text', 'news_thread', 'public_thread', 'private_thread'} # 篩選想要儲存的頻道類型


ROLE_PROMPT_PATH = None
REASONING = False

# 可調
GUILD_IDS : Iterable|int|str|None = None  # 輸入指定的伺服器 ID(s)，只會收集這些伺服器的頻道，None 為全部
MESSAGES_LIMIT = 10000


LLM_MODELS=[
    {'api_key' : 'your_key',
     'api_url' : "your_url", 
     'model_name' : "your_model"},

]

MLM_MODELS=[
    {'api_key' : 'your_key',
     'api_url' : "your_url", 
     'model_name' : "your_model"},

]

EMBEDDING_MODELS=[
    {'api_key' : 'your_key',
     'api_url' : "your_url", 
     'model_name' : "your_model"},

]

# Rag Settings
EMBEDDING_DIMENSION = 1536 # 選定後執行不可變動！
BATCH_SIZE = 100

QUERT_N_RESULTS:int = 6
QUERT_MSG_WIDTH:int = 5



def get_discord_token():
    t = os.environ.get('DISCORD_BOT_TOKEN')
    if t is not None: return t
    else : raise ValueError("DISCORD_BOT_TOKEN 環境變量未設置")

DISCORD_BOT_TOKEN = get_discord_token()



SAVE_ATTACH = False

# ── Web Dashboard (Discord OAuth2) ────────────────────────────────────────────
# 1. Go to https://discord.com/developers/applications → your app → OAuth2 → Redirects
#    Add: http://localhost:8080/callback
# 2. Fill in your Client ID and Client Secret below.
DISCORD_CLIENT_ID     = ""       # Application ID
DISCORD_CLIENT_SECRET = ""   # OAuth2 > Client Secret
DASHBOARD_SECRET_KEY  = "random code"
DASHBOARD_HOST        = "http://localhost:8080"
DASHBOARD_PORT        = 8080