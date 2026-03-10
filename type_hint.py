from typing import TypedDict, NamedTuple
import discord

class LlmOutputWithRagid(TypedDict):
    output_text:str
    rag_ids:list

class Message(TypedDict):
    id:int
    message:str
    message_id:int
    attachment_urls:list[str]
    date:str # isoformat
    author_id:int
    author_name:str
    mentions:list[str] | None
    replied_message:str | None
    replied_message_id:int | None

from typing import Optional

class ChannelSettings(TypedDict, total=False):
    """Per-channel settings stored in server_info.json. Add new fields here freely."""
    utc_offset: Optional[int]    # -12 ~ +14, default 8
    language: Optional[str]      # e.g. "zh-TW"

class UsageStats(TypedDict):
    used_points: Optional[int]
    rag_queries_today: Optional[int]
    summaries_generated: Optional[int]

class ChannelInfo(TypedDict):
    channel_name:str
    channel_id:int
    channel_type:str
    category_name:str | None
    category_id:int | None
    has_permission:bool
    
    settings: ChannelSettings  # optional — absent in old JSON entries
    usage_stats: UsageStats

class GuildInfo(TypedDict):
    guild_name:str
    guild_id:int
    channels:dict[str, ChannelInfo]

DEFAULT_SETTINGS: ChannelSettings = {
    "utc_offset": 8,
    "language": "zh-TW"
}

DEFAULT_STATS: UsageStats = {
    "used_points": 0,
    "rag_queries_today": 0,
    "summaries_generated": 0
}

def create_empty_channel(**overrides) -> ChannelInfo:
    # 從 TypedDict 提取所有欄位名稱並設為 None
    base = {k: None for k in ChannelInfo.__annotations__}
    
    base.update({
        "settings": {**DEFAULT_SETTINGS},
        "usage_stats": {**DEFAULT_STATS},
        **overrides  # 允許呼叫時覆蓋特定欄位（如 ID, Name）
    })
    
    return base


class RagId(NamedTuple):
    guild_id:int
    channel_id:int
    id:int


if __name__ == '__main__':
    new_channel = create_empty_channel()
    print(new_channel)
    

    


    

query_rag_with_rag_id_response_format={
    "type": "json_schema",
    "json_schema": {
        "name": "API_Response_Schema",
        "schema": {
            "name": "math_response",
            "type": "object",
            "properties": {
                "output": {
                    "type": "string",
                    "description": "The main output by system prompt."
                },
                "mention_messages": {
                    "type": "array",
                    "items": {
                        "type": "string",
                        "description": "從 query_output 訊息中，和你剛剛決定的 output，如果你看到覺得讓使用者看到會很有幫助的對話，就將 rag_id 放在 'mention_message':list[str] 裡面，記住不要太多，最多輸出 2 個，然後不要沒事就輸出，覺得沒有非常有幫助的話就輸出空 list[] 就好，謹慎評估。"
                    }
                }
            },
            "required": ["output", "mention_messages"], # 這裡的鍵名要和上面對應
            "additionalProperties": False
        }
    }
}


def dc_msg_to_message_data(message:discord.Message, attachment_urls:list[str], id) -> Message:
    message_data = {
                    'id' : id,
                    'message' : message.content,
                    'message_id' : message.id,
                    'attachment_urls' : attachment_urls,
                    'date' : str(message.created_at),
                    'author_id' : message.author.id,
                    'author_name' : message.author.global_name or message.author.name,
                    'mentions' : [{
                                    "id": m.id,
                                    "name": m.name,
                                    "bot": m.bot,
                                    # "nick": m.nick,
                                    }
                                    for m in message.mentions]  if message.mentions else None,
                    'replied_message' : message.reference.resolved.content if message.reference and message.reference.resolved else None,
                    'replied_message_id' : message.reference.message_id if message.reference else None,
                }
    return message_data


def get_ch_info_dict(channel, has_permission:bool) -> ChannelInfo:
    '''
    channel : discord 的 Channel 類別
    '''

    category_name = channel.category.name if channel.category else None
    category_id = channel.category.id if channel.category else None

    ch_dict = {'channel_name' : channel.name, 
            'channel_id' : channel.id, 
            'channel_type' : str(channel.type), 
            'category_name': category_name,
            'category_id': category_id, 
            'has_permission' : has_permission}
    
    return ch_dict

def get_thread_info_dict(thread:discord.Thread, has_permission:bool, channel) -> ChannelInfo:
    '''
    channel : discord 的 Channel 類別
    '''
    thread_dict = {'channel_name' : thread.name, 
            'channel_id' : thread.id, 
            'channel_type' : str(thread.type), 
            'category_name': channel.name,
            'category_id': channel.id, 
            'has_permission' : has_permission}
    
    return thread_dict