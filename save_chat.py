import discord
import json, os
import asyncio
from discord.ext import commands
from env_settings import *

from manage_data import get_server_info_json, get_tum_num, get_channel_ids, get_last_id_from_tem, get_last_message_id_from_tem, save_tem_num, update_tumnum, get_gids_from_chids_temnum
from type_hint import get_ch_info_dict, get_thread_info_dict, create_empty_channel, Message
from discord_stru import TextChannelInfo
from db import add_msg_to_sql, get_gids_from_chids_server_info
from discord_stru import dc_msg_to_type_msg




async def limited_get_messages_and_latest_id_message_id(worker:TextChannelInfo, sem):
    async with sem:  # 最多允許 50 個同時進入
        return await worker.get_messages_and_latest_id_message_id()


async def get_channels_info_and_save(client, select_guild_ids:list[int]|None = None, 
                                     server_info_file_path = SERVER_INFO_FILE_PATH,
                                     ignore_ch:set[int]|None=None, print_output_info=True):
    print('Collecting server data ...')
    server_info_json = get_server_info_json(server_info_file_path)
    if not select_guild_ids:
        guilds = client.guilds
    else :
        guilds = [client.get_guild(g_id) for g_id in select_guild_ids]
    # 遍歷機器人所在的每個伺服器
    ''' 舊程式碼
    for guild in guilds:
        guild_dict = {'guild_name': guild.name, 'guild_id': guild.id, 'channels' : {}}
        
        # 遍歷伺服器內的所有頻道
        for channel in guild.channels:
            if ignore_ch and (channel.id in ignore_ch):continue #跳過 ignore_ch
            perms = channel.permissions_for(guild.me)
            has_permission = perms.read_messages

            ch_dict = get_ch_info_dict(channel, has_permission)
            guild_dict['channels'][str(channel.id)]=ch_dict

            if isinstance(channel, discord.TextChannel):
                threads = channel.threads
                for thread in threads:
                    if ignore_ch and (thread.id in ignore_ch):continue #跳過 ignore_ch

                    thread_dict = get_thread_info_dict(thread, has_permission, channel)
                    guild_dict['channels'][str(thread.id)]=thread_dict 

        server_info_json[str(guild.id)] = guild_dict'''

    for guild in guilds:
        g_id_str = str(guild.id)
        
        # 1. 判斷 Guild 是否存在，不存在則建立，存在則更新基本資料
        if g_id_str not in server_info_json:
            server_info_json[g_id_str] = {'guild_name': guild.name, 'guild_id': guild.id, 'channels': {}}
        else:
            server_info_json[g_id_str]['guild_name'] = guild.name  # 更新可能的改名
            
        guild_channels = server_info_json[g_id_str]['channels']

        # 2. 遍歷伺服器內的所有頻道
        for channel in guild.channels:
            if ignore_ch and (channel.id in ignore_ch): continue
            
            perms = channel.permissions_for(guild.me)
            has_permission = perms.read_messages

            ch_id_str = str(channel.id)
            ch_dict = get_ch_info_dict(channel, has_permission)
            # 判斷 Channel 是否存在
            if ch_id_str not in guild_channels:
                # 新頻道：套用空模板與預設值
                guild_channels[ch_id_str] = create_empty_channel(**ch_dict)
            else:
                # 舊頻道：僅更新 get_ch_info_dict 抓到的最新狀態，保留 settings 與 usage_stats
                guild_channels[ch_id_str].update(ch_dict)

        # 處理 Threads
        if isinstance(channel, discord.TextChannel):
            for thread in channel.threads:
                if ignore_ch and (thread.id in ignore_ch): continue
                
                th_id_str = str(thread.id)
                thread_dict = get_thread_info_dict(thread, has_permission, channel)
                
                if th_id_str not in guild_channels:
                    guild_channels[th_id_str] = create_empty_channel(**thread_dict)
                else:
                    guild_channels[th_id_str].update(thread_dict)

    if print_output_info:
        for guild in server_info_json.values():
            print(f"--- 伺服器: {guild['guild_name']} (ID: {guild['guild_id']}) ---")
            for channel in guild['channels'].values():
                if channel['channel_type'] in {'news_thread', 'public_thread', 'private_thread'}:
                    print(f"    thread: {channel['channel_name']} (ID: {channel['channel_id']} | 類型: {channel['channel_type']})")
                else :
                    print(f"頻道名稱: {channel['channel_name']} | ID: {channel['channel_id']} | 類型: {channel['channel_type']}")

    
    j_data = json.dumps(server_info_json, indent=2, ensure_ascii=False)
    with open(server_info_file_path, "w", encoding="utf-8") as json_file:
        json_file.write(j_data)
    
    print('Complete collecting!')

async def save_chat(client, guild_ids = GUILD_IDS, print_output_info=True, 
                    ignore_ch:set[int]|None=None, save_attachs_or_not=False):
    tem_num = get_tum_num()

    server_info_json = get_server_info_json()
    chs = get_channel_ids(server_info_json, guild_ids, CHANNEL_TYPE)

    if ignore_ch:
        chs = set(chs) - ignore_ch

    g_ids_str = get_gids_from_chids_server_info(chs)
    assert isinstance(g_ids_str, list) and all(isinstance(x, str) for x in g_ids_str) and len(g_ids_str) == len(chs), "g_ids_str 必須是長度為 chs 的 list[str]"

    workers = [TextChannelInfo(client.get_channel(ch), 
                               get_last_id_from_tem(tem_num, g_id_str, ch), 
                               get_last_message_id_from_tem(tem_num, g_id_str, ch),
                               client.user, save_attachs_or_not=save_attachs_or_not) for ch, g_id_str in zip(chs, g_ids_str)]
    print('正在檢查更新並搜集', str(len(workers)), '個頻道的對話...')
    # tasks = [w.get_messages_and_latest_id_message_id() for w in workers]
    # 限制同時的下載量
    sem = asyncio.Semaphore(50)  # 限制最大並行數 50
    tasks = [limited_get_messages_and_latest_id_message_id(w, sem) for w in workers]
    
    results = await asyncio.gather(*tasks)

    log_dict = {}

    for ((g_id, ch_id), messages, latest_id, lastest_message_id) in results:
        add_msg_to_sql(messages, g_id, ch_id)


        # 處理終端輸出
        if print_output_info:
            channel_name = None
            channel_name = server_info_json[str(g_id)]['channels'][str(ch_id)]['channel_name']

            ld = log_dict.setdefault(g_id, {})
            ld[ch_id] = {
                'channel_name':channel_name,
                # 'guild_name':server_info_json[str(g_id)]['guild_name'],
                'how_many_new_message':latest_id - get_last_id_from_tem(tem_num, g_id, ch_id)
            }

        update_tumnum(tem_num, g_id, ch_id, latest_id, lastest_message_id, CHAT_FOLD)


    # for coro in asyncio.as_completed(tasks):
    #     ((g_id, ch_id), messages, latest_id, lastest_message_id) = await coro
    #     chat_save_fold = os.path.join(chat_history_save_path, str(g_id))
    #     TextChannelInfo.save_jsonl(messages, chat_save_fold, str(ch_id) + '.jsonl')

    #     d = tem_num.setdefault(str(ch_id), {})
    #     d['last_id'] = latest_id
    #     d['last_message_id'] = lastest_message_id


    # for guild_id in server_info_json:
    #     guild_name = server_info_json[str(guild_id)]['guild_name']

    #     channels = server_info_json[str(guild_id)]['channels']
    #     for channel in channels:
    #         channel_name = channel['channel_name']

    if print_output_info:
        terminal_output = ""
        for g_id in log_dict:
            terminal_output += f"\n{server_info_json[str(g_id)]['guild_name']}:\n------------------------------------------\n"
            for ch_id in log_dict[g_id]:
                terminal_output += f"   {str(log_dict[g_id][ch_id]['channel_name'])}: 頻道中有 {str(log_dict[g_id][ch_id]['how_many_new_message'])} 則新訊息 \n"

        print(terminal_output)

    # save_tem_num(tem_num, CHAT_FOLD)
    print("資料已儲存.")

async def save_a_message(message:discord.Message) -> Message:
    '''
    save a discord message to sql database, 
    then return our Message type message
    '''
    tem_num = get_tum_num(CHAT_FOLD)
    last_id = get_last_id_from_tem(tem_num, message.guild.id, message.channel.id)
    msg:Message = await dc_msg_to_type_msg(message, last_id+1)

    add_msg_to_sql([msg], message.guild.id, message.channel.id)
    update_tumnum(tem_num, message.guild.id, message.channel.id, last_id+1, message.id, CHAT_FOLD)

    return msg









if __name__ == '__main__':
    import time
    intents = discord.Intents.default()
    intents.guilds = True  # 啟用伺服器 Intent
    client = commands.Bot(command_prefix = "$", intents = intents)

    attachment_fold = ATTACHMENT_FOLD
    chat_history_save_path = CHAT_FOLD


    @client.event
    async def on_ready():
        print(f'登入身分: {client.user}')


        await get_channels_info_and_save(client, ignore_ch=target_channels)
        await save_chat(client, )
        
        await client.close()

    try:
        with open(PROJECT_ROOT / 'target_channels.txt', 'r', encoding="utf-8") as file:
            content = file.read()
            target_channels:set = eval(content)
    except FileNotFoundError:
        target_channels = set()
        with open(PROJECT_ROOT / 'target_channels.txt', 'w', encoding="utf-8") as file:
            file.write('{0,}')

    start = time.time()
    client.run(DISCORD_BOT_TOKEN)
    print(f"excute time : {str(time.time() - start)} s")

