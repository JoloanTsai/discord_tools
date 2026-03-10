'''
時區固定為 UTC+8, 之後從使用者資訊拿
'''
import discord
import asyncio
from discord.ext import commands
import re, json, logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
from datetime import datetime, timezone, timedelta
from functools import wraps
from env_settings import *
from ai_manager import llm_pool, embedding_pool, SmartMechinePool
from llm_response import get_today_messages_outputs_ch, get_today_messages_outputs_guild, add_web_title
from save_chat import save_chat, get_channels_info_and_save, save_a_message
from rag.rag_new_message import rag_new_message_by_guild, rag_a_new_message
from llm_response import ChromaClient
from db import sql_get_msgs, add_msg_to_sql, get_channel_info
from llm_str import get_mention_msg_url

from type_hint import LlmOutputWithRagid, query_rag_with_rag_id_response_format, RagId, Message
from dashboard.server import start_dashboard
from dashboard.config import DASHBOARD_HOST


class ModalInputer(discord.ui.Modal, title = "text inputer"):
    def __init__(self, prompt: str, describtion: str):
        super().__init__()
        self.prompt = prompt
        self.describtion = describtion
        self.user_input = ""
        
        # 創建文字輸入欄位
        self.text_input = discord.ui.TextInput(
            label=self.prompt,
            placeholder=self.describtion,  # 預設提示文字
            required=True,  # 必須填寫
            max_length=1000  # 最大字數限制
        )
        
        # 將輸入欄位添加到 Modal
        self.add_item(self.text_input)

    # Modal 提交後接著要執行的程式碼
    async def on_submit(self, interaction: discord.Interaction):
        self.user_input = self.text_input.value
        await interaction.response.defer()

async def pool_ai_invoke(pool, message, keep_think = None, think_mode=None, json_format:bool|dict=False) -> str:
    try:
        machine = await pool.acquire()
        if not json_format:
            result = await machine.invoke(message, think_mode)
        else :
            result = await machine.invoke_json_response(message, response_format = json_format)

        # 像Qwen3 會將思考和輸出放在一起，只保留輸出移除思考內容
        if (not keep_think) and ("<think>" in result) and ("</think>" in result):
            # 使用正規表達式移除 <think> 和 </think> 標籤及其中的所有內容
            result = re.sub(r'<think>.*?</think>', '', result, flags=re.DOTALL)

        return result
    finally:
        await pool.release(machine)


with open(PROJECT_ROOT / 'prompts/summary.txt', 'r', encoding="utf-8") as f:
    summary_prompt = f.read()

with open(PROJECT_ROOT / 'prompts/rag_ans.txt', 'r', encoding="utf-8") as f:
    rag_ans_prompt = f.read()

with open(PROJECT_ROOT / 'prompts/rag_ans_json.txt', 'r', encoding="utf-8") as f:
    rag_ans_json_prompt = f.read()

try:
    with open(PROJECT_ROOT / 'target_channels.txt', 'r', encoding="utf-8") as file:
        content = file.read()
        target_channels:set = eval(content)
except FileNotFoundError:
    target_channels = set()
    with open(PROJECT_ROOT / 'target_channels.txt', 'w', encoding="utf-8") as file:
        file.write('{0,}')

no_think_prompt = '/no_think ' if not REASONING else ''

def save_target_channels(target_channels:set):
    content = str(target_channels)
    with open(PROJECT_ROOT / 'target_channels.txt', 'w', encoding="utf-8") as file:
        file.write(content)


if ROLE_PROMPT_PATH :
    with open(ROLE_PROMPT_PATH, 'r', encoding="utf-8") as f:
        role_prompt = f.read()
else: role_prompt = ''



async def text_predeal(text:str, web_info=True, utc:int|None=None)->str:
    '''
    web_info :text 中有網址就在文字中加入網站標題等訊息
    '''
    if web_info:
        output_text = await add_web_title(text)

    return output_text


async def query_rag(pool:SmartMechinePool, input_text, guild_id:str|int, utc:int, show_rag_id = False)->str:
    try:
        emb_client = await pool.acquire()
        cc = ChromaClient(emb_client)
        query_output = await cc.query_rag_with_width(input_text, QUERT_N_RESULTS, QUERT_MSG_WIDTH, 
                                                     collection_name=str(guild_id), 
                                                     ignore_ch=target_channels, show_rag_id=show_rag_id, 
                                                     converse_utc=utc)
        
        return query_output

    finally:
        await pool.release(emb_client)
        


async def get_day_summary_text_ch(channel_id:str, guild_id:int, utc:int):
    input_text = get_today_messages_outputs_ch(guild_id, channel_id, utc=utc)
    if input_text != "Today has no message.":
        messages = [
            {"role": "system", "content": f"{no_think_prompt}{role_prompt}{summary_prompt}"},
            {
                "role": "user",
                "content": f"{input_text}",
            },
        ]
        output_text = await pool_ai_invoke(llm_pool, messages)

    else : output_text = input_text

    return output_text


async def get_day_summary_text_guild(guild_id:int, utc:int):
    input_text = get_today_messages_outputs_guild(guild_id, utc=utc)
    if input_text != "Today has no message.":
        messages = [
            {"role": "system", "content": f"{no_think_prompt}{role_prompt}{summary_prompt}"},
            {
                "role": "user",
                "content": f"{input_text}",
            },
        ]
        output_text = await pool_ai_invoke(llm_pool, messages)

    else : output_text = input_text

    return output_text


async def get_rag_query_text(input_text:str, guild_id:int, user_name:str, utc:int, metion_message=False) -> list[str]:
    '''
    有 metion_message return [outputtext, rag_ids_str ...] 可能有 0 ~ 多個 rag_ids_str
    沒有的話 return [outputtext]
    '''

    # 拿到現在時間
    tz_offset = timezone(timedelta(hours=utc)) 
    iso_string = datetime.now(tz_offset).isoformat()
    
    
    query_output = await query_rag(embedding_pool, input_text, guild_id, utc, show_rag_id=metion_message)
    query_output = await text_predeal(query_output)
    web_search = 'None'


    if metion_message:
        messages = [
            {"role": "system", "content": f"{no_think_prompt}{role_prompt}{rag_ans_json_prompt}"},
            {
                "role": "user",
                "content": f"query_output:{ {query_output} }.\n\n web_search:{ {web_search} }. \n\n，使用者({user_name})問的問題：{ {input_text} }.\n 現在時間：{iso_string}",
            },
        ]
        output = await pool_ai_invoke(llm_pool, messages, json_format=query_rag_with_rag_id_response_format)
        output_json = json.loads(output)

        output_text:str = output_json["output"]
        rag_ids_str:list = output_json["mention_messages"]

        output_list = [output_text]
        if rag_ids_str:
            for rag_id_str in rag_ids_str:
                g_id, ch_id, id = rag_id_str.split('_')
                msg:list[Message] = sql_get_msgs(g_id, ch_id, id, id)
                message_id = int(msg[0]['message_id'])
                output_list.append(get_mention_msg_url(g_id, ch_id, message_id))

        return output_list
    
    else:
        messages = [
            {"role": "system", "content": f"{no_think_prompt}{role_prompt}{rag_ans_prompt}"},
            {
                "role": "user",
                "content": f"query_output:{ {query_output} }.\n\n web_search:{ {web_search} }. \n\n，使用者({user_name})問的問題：{ {input_text} }.\n 現在時間：{iso_string}",
            },
        ]
        output_text = await pool_ai_invoke(llm_pool, messages)
        return [output_text]



intents = discord.Intents.all()
intents.guilds = True  # 啟用伺服器 Intent
client = commands.Bot(command_prefix = "$", intents = intents)




async def _sync_tree_with_entry_points(guild_ids: list[int] | None = None):
    """
    discord.py 的 tree.sync() 預設執行全域同步，且不支援 Discord Activity 的 Entry Point 指令（type 4）。
    直接全域 sync 時 Discord API 會報錯 (50240)，因為更新 payload 缺少了 Entry Point。
    
    此函式：
    1. 若提供 guild_ids，則逐一對該伺服器進行同步（指令會立即生效，非常適合開發測試）。
    2. 若不提供 guild_ids，則進行全域同步，並包含保護 Entry Point 的邏輯。
    """
    if guild_ids:
        for g_id in guild_ids:
            guild = discord.Object(id=g_id)
            # 將指令複製到該 guild 的 tree 中
            client.tree.copy_global_to(guild=guild)
            data = await client.tree.sync(guild=guild)
            logging.info(f"Synced {len(data)} commands to Guild {g_id} (Immediate update).")
        return

    # 全域同步邏輯 (Global sync propagation 需約 1 小時)
    try:
        data = await client.tree.sync()
        logging.info(f"Global sync successful: {len(data)} commands.")
        return data
    except discord.HTTPException as e:
        if e.code != 50240:
            raise

        logging.warning("Activities Entry Point detected (code 50240). Retrying with Entry Point included...")

        existing = await client.http.get_global_commands(client.application_id)
        entry_points = [
            {k: cmd[k] for k in cmd if k not in ("id", "application_id", "version", "guild_id")}
            for cmd in existing if cmd.get("type") == 4
        ]

        tree_cmds = client.tree._get_all_commands(guild=None)
        payload = [cmd.to_dict(client.tree) for cmd in tree_cmds] + entry_points

        data = await client.http.bulk_upsert_global_commands(client.application_id, payload=payload)
        logging.info(f"Global sync finished: {len(data)} commands (Entry Point preserved).")
        return [discord.app_commands.AppCommand(data=d, state=client._connection) for d in data]

def tree_command_with_ch_info(**cmd_kwargs):
    '''
    可利用 interaction.extras 方便調用變數：
        ch_info, settings, utc
    '''
    def decorator(func):
        @wraps(func)
        async def wrapper(interaction: discord.Interaction, *args, **kwargs):
            g_id = interaction.guild.id
            ch_id = interaction.channel.id
            interaction.extras['ch_info'] = get_channel_info(g_id, ch_id)
            interaction.extras['settings'] = interaction.extras['ch_info'].get('settings', {})

            utc = interaction.extras['ch_info']['settings'].get('utc_offset')
            interaction.extras['utc'] = 8 if utc is None else utc
            return await func(interaction, *args, **kwargs)
        return client.tree.command(**cmd_kwargs)(wrapper)
    return decorator

@client.event
async def on_ready():
    print(f'登入身分: {client.user}')
 
    '''
    記得可以把guild_ids=GUILD_IDS改回全局
    '''
    await get_channels_info_and_save(client, select_guild_ids=GUILD_IDS, ignore_ch=None, print_output_info=True)
    await save_chat(client, guild_ids=GUILD_IDS, ignore_ch=target_channels, print_output_info=True, save_attachs_or_not=SAVE_ATTACH)
    await rag_new_message_by_guild(None, target_channels, text_predeal_func=text_predeal)

    await _sync_tree_with_entry_points(guild_ids=GUILD_IDS) # 同步指令到指定的伺服器 (立即生效)
    await _sync_tree_with_entry_points() # 同步指令到全域 (約一小時生效)
    start_dashboard()  # 啟動 Web Dashboard（背景執行緒）


@client.tree.command(name='start', description='開始在該頻道使用自動 AI 功能')
async def start_ai(interaction:discord.Interaction):
    guild_id:int = interaction.guild.id
    channel_id:int = interaction.channel.id
    target_channels.add(channel_id)
    save_target_channels(target_channels)

    # try:
    #     emb_client = await embedding_pool.acquire()
    #     cc = ChromaClient(emb_client)
    #     cc.delete_rag_data_by_ch_id(guild_id, channel_id)
    # finally:
    #     embedding_pool.release(emb_client)

    await interaction.response.send_message('start!')

@client.tree.command(name='stop', description='停止在該頻道使用自動 AI 功能')
async def stop_ai(interaction:discord.Interaction):
    channel_id = interaction.channel.id
    target_channels.discard(channel_id)
    save_target_channels(target_channels)
    await interaction.response.send_message('stop!')

@client.event
async def on_message(message):
    if message.author == client.user:
        return

    if message.channel.id in target_channels:
        guild_id:int = message.guild.id
        input_text = message.content
        ch_info = get_channel_info(guild_id, message.channel.id)
        utc = ch_info['settings'].get('utc_offset')
        utc = 8 if utc is None else utc

        output_list = await get_rag_query_text(input_text, guild_id, message.author, utc, metion_message=True)
        for output in output_list:
            await message.channel.send(output)

    else :
        a_msg = await save_a_message(message)
        a_msg['message'] = await text_predeal(a_msg['message'], web_info=True, utc=None)
        await rag_a_new_message(a_msg, message.guild.id, message.channel.id, message.id)



@tree_command_with_ch_info(name='day_summary_channel', description='彙整該頻道一天的訊息')
async def day_summary_channel(interaction:discord.Interaction):
    channel_id = str(interaction.channel.id)  # 獲取訊息所在頻道的ID
    guild_id:int = interaction.guild.id
    await get_channels_info_and_save(client, select_guild_ids=[guild_id], ignore_ch=target_channels, print_output_info=False)
    await interaction.response.defer()
    output_text = await get_day_summary_text_ch(channel_id, guild_id, interaction.extras['utc'])

    await interaction.followup.send(output_text)

@tree_command_with_ch_info(name='day_summary', description='彙整伺服器中所有頻道一天的訊息')
async def day_summary(interaction:discord.Interaction):
    guild_id:int = interaction.guild.id
    await get_channels_info_and_save(client, select_guild_ids=[guild_id], ignore_ch=target_channels, print_output_info=False)
    await interaction.response.defer()
    output_text = await get_day_summary_text_guild(guild_id, interaction.extras['utc'])

    await interaction.followup.send(output_text)

@tree_command_with_ch_info(name='rag_query', description='從rag中提取資訊給大模型回答')
async def rag_query(interaction:discord.Interaction):
    guild_id:int = interaction.guild.id
    input_modal = ModalInputer(f'輸入你想問關於這個伺服器的任何事情', '')
    await interaction.response.send_modal(input_modal)
    await input_modal.wait()
    input_text = input_modal.user_input
    
    output_list = await get_rag_query_text(input_text, guild_id, interaction.user, utc=interaction.extras['utc'])
    for output in output_list:
        await interaction.channel.send(output)


@client.tree.command(name='setting', description='開啟設定面板（頻道設定、UTC、語言）')
async def setting(interaction: discord.Interaction):
    # discord.py 2.x 不直接支援 LAUNCH_ACTIVITY (type 12)
    # 使用低階 HTTP 請求來回應 interaction
    try:
        await client.http.request(
            discord.http.Route(
                'POST',
                '/interactions/{interaction_id}/{interaction_token}/callback',
                interaction_id=interaction.id,
                interaction_token=interaction.token,
            ),
            json={"type": 12},  # 12 = LAUNCH_ACTIVITY
        )
    except Exception as e:
        # Fallback: 如果 LAUNCH_ACTIVITY 失敗，改送連結
        print(f"LAUNCH_ACTIVITY failed: {e}, falling back to URL")
        if not interaction.response.is_done():
            await interaction.response.send_message(
                f"🔧 點擊這裡開啟設定面板：{DASHBOARD_HOST}\n"
                f"（登入後選擇此伺服器 → 此頻道即可設定）",
                ephemeral=True
            )


if __name__ == '__main__':
    client.run(DISCORD_BOT_TOKEN)

