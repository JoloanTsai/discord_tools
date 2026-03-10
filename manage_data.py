import discord
import json, os
from env_settings import *
from type_hint import Message
from collections.abc import Iterable
from datetime import datetime
from itertools import islice
from db import get_server_info_json



def get_tum_num(tem_num_save_fold = CHAT_FOLD) -> dict:
    save_fold = tem_num_save_fold
    try :
        with open(os.path.join(save_fold, 'tem_num.json'), 'r', encoding="utf-8") as json_file:
            tem_num = json.load(json_file)
    except FileNotFoundError:
        os.makedirs(save_fold, exist_ok=True)
        with open(os.path.join(save_fold, 'tem_num.json'), 'w', encoding="utf-8") as json_file:
            json_file.write("{}")
        tem_num = {}

    return tem_num

def save_tem_num(tem_num:dict, tem_num_save_fold):
    with open(os.path.join(tem_num_save_fold, 'tem_num.json'), "w", encoding="utf-8") as json_file:
        j_data = json.dumps(tem_num, indent=2, ensure_ascii=False)
        json_file.write(j_data)

def get_last_id_from_tem(tem_num:dict, guild_id, channel_id):
    channel_data = tem_num.get(str(guild_id), {}).get(str(channel_id), {})
    last_id = channel_data.get('last_id', 0)
    
    return last_id

def get_last_message_id_from_tem(tem_num:dict, guild_id, channel_id):
    try:
        last_message_id = tem_num[str(guild_id)][str(channel_id)]['last_message_id']
    except KeyError:
        last_message_id = None
    
    return last_message_id

def update_tumnum(tem_num:dict, g_id:int, ch_id:int|str, last_id:int, 
                  last_message_id:int, tem_num_save_fold=CHAT_FOLD):
    '''
    last_id, last_message_id : 為欲更新後的值

    更新 tumnum 單一 channel 中的資訊並儲存
    '''
    d = tem_num.setdefault(str(g_id), {}).setdefault(str(ch_id), {})
    d['last_id'] = last_id
    d['last_message_id'] = last_message_id

    save_tem_num(tem_num, tem_num_save_fold)


def get_channel_ids(server_info_json:dict, select_guilds:Iterable|int|str|None = None,
                         select_ch_type:Iterable|str|None = None, 
                         just_permission = True) -> list[int]:
    '''
    從 server_info_json 拿取 Channel ids
    select_guilds : input guild(s) which you want get Channel ids
    select_ch_type : 指定想要頻道類型
    '''
    if select_guilds is not None :
        # 如果 select_guilds 本身是 iterable，但不是 str 就 -> set
        if isinstance(select_guilds, Iterable) and not isinstance(select_guilds, (str, bytes)):
            guild_ids = set(select_guilds)
        else : guild_ids = {select_guilds}

    
    else: guild_ids = [guild for guild in server_info_json]
        

    channel_types = {type.name for type in discord.ChannelType} # 拿到頻道所有的channel_type
    if select_ch_type is not None: 
        if isinstance(select_ch_type, str): # turn select_ch_type to set
            select_ch_type = {select_ch_type}
        else :
            select_ch_type = set(select_ch_type)

        if not select_ch_type.issubset(channel_types) :
            raise ChannelTypeError(f"select_ch_type 的輸入必須是 discord 官方的 channel type ： \n {channel_types}")
        
        
        channel_ids = [ch_info['channel_id'] for guild in guild_ids
                                            for ch_info in server_info_json[str(guild)]['channels'].values()
                                            if (ch_info['channel_type'] in select_ch_type) and (ch_info['has_permission'] or not just_permission) # Check Channel Permission
                        ]
    else :
        channel_ids = [int(ch) for guild in guild_ids
                                for ch in server_info_json[str(guild)]['channels']
                                if server_info_json[str(guild)]['channels'][ch]['has_permission'] or not just_permission # Check Channel Permission
                                ]
        
    return channel_ids

def get_gids_from_chids_temnum(tem_num:dict, ch_ids:list[int])->list[str]:
    '''
    return g_ids_str
    '''
    # 建立反向索引
    state_to_country = {ch_id_str: guild_id_str for guild_id_str, ch_ids_str in tem_num.items() for ch_id_str in ch_ids_str}
    g_ids_str = [state_to_country.get(str(ch_id), None) for ch_id in ch_ids]
    return g_ids_str

def get_chs_names(server_info_json:dict, channel_ids:list[int|str]) -> dict:
    '''
    return {
        channel_id : ch_name, 
    }
    '''

    chs_names = {}
    channels = {}
    for guild_info in server_info_json.values():
        channels.update(guild_info['channels'])

    for ch_id in channel_ids:
        ch_id_str = str(ch_id)
        ch_name = channels[ch_id_str]['channel_name']
        chs_names[ch_id_str] = ch_name
    
    return chs_names




class ChannelTypeError(Exception):
    pass