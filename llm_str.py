from type_hint import Message
from datetime import datetime, timezone, timedelta
import re

def get_contents_str_by_messages(messages:list[Message], g_id:int, ch_id:int):

    ch_id_save = str(g_id) + '_' + str(ch_id) + '_'

    return [(f"{ch_id_save}{m['id']}", (
                    (f"message:{m['message']}," if m['message'] else "message: send a attachment,") 
                    + f" send from:{m['author_name']}, time:{m['date']}."
                    + (f"\nThis message is in reply to:{m['replied_message']}" if m['replied_message'] else "")
                ))
                        for m in messages]


def extract_url(text:str) -> list[str]:
    '''
    return url
    '''
    pattern = r"https?://[^\s\u4e00-\u9fff，。！？；：\"'()<>]+"
    urls:list = re.findall(pattern, text)

    return urls


def content_utc_conversion(content:str, utc:int) -> str:
    try:
        result = content.split("time:")[1].split(".")[0]
        d = datetime.fromisoformat(result)
        utc_d = d+timedelta(hours=utc)
        iso_string = utc_d.isoformat()
        new_content = content.replace(result, iso_string)

        return new_content

    except:
        print('UTC conversion failed, please check your content!')
        return content
    

def get_datetime_from_content(content:str) -> datetime:
    '''
    字串中沒有 "time:"和"." 、格式不是 isoformat 會報錯
    '''
    result = content.split("time:")[1].split(".")[0]
    d = datetime.fromisoformat(result)

    return d


def get_mention_msg_url(g_id:str|int, ch_id:str|int, message_id:str|int):
    '''
    輸出跑到 g_id, ch_id, message_id 的連結
    '''
    return f'https://discord.com/channels/{str(g_id)}/{str(ch_id)}/{str(message_id)}'


