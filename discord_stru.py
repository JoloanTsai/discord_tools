import discord
import json, os
from os import makedirs
from env_settings import *
from type_hint import Message
from collections.abc import Iterable
from datetime import datetime
from itertools import islice

from type_hint import dc_msg_to_message_data, Message


class TextChannelInfo():
    '''
    
    '''
    def __init__(self, text_channel, last_id, last_message_id,
                 client_user, 
                 attachment_fold = ATTACHMENT_FOLD, 
                 chat_history_save_path = CHAT_FOLD, 
                 save_attachs_or_not = False):
        '''
        channel : 使用discord.Client.get_channel()的到的channel資訊
        last_id : 之前對話紀錄JSONL的最後一筆id
        last_message_id : 對話紀錄JSONL的最後一筆對話的 message_id
        client_user : 輸入client.user 避免存入機器人自己的訊息
        attachment_save_path : 附件的儲存路徑
        save_attachs_or_not : 要不要儲存附件
        '''
        if not isinstance(text_channel, (discord.TextChannel, discord.Thread)):
            raise NotTextChannelError("Channel 的輸入必須是TextChannel!!!")

        self.channel = text_channel
        self.last_id = last_id
        self.last_message_id = last_message_id
        self.guild_id = text_channel.guild.id
        self.channel_id = text_channel.id
        self.attachment_save_path = os.path.join(attachment_fold, str(self.guild_id), str(self.channel_id))
        self.chat_save_fold = os.path.join(chat_history_save_path, str(self.guild_id))
        self.client_user = client_user
        self.save_attachs_or_not = save_attachs_or_not


    async def get_messages_and_latest_id_message_id(self) -> tuple[tuple[int, int], list[Message], int, int]:
        '''
        輸出：(guild_id, channel_id), messages, latest_id, lastest_message_id
        '''

        self.messages, self.latest_id, self.lastest_message_id = await self.get_messages_and_latest_message_id(
            self.channel, last_id = self.last_id, last_message_id = self.last_message_id, 
            atacchment_save_path = self.attachment_save_path, save_attachs_or_not=self.save_attachs_or_not)
        return (self.guild_id, self.channel_id), self.messages, self.latest_id, self.lastest_message_id

    
    async def get_messages_and_latest_message_id(self, channel, last_id, last_message_id, 
                                                 atacchment_save_path, save_attachs_or_not:bool) -> tuple[list[dict], int, int]:
        extract_method_map = {
            True: self.extract_message_data_save_attach,
            False: self.extract_message_data_nosave_attach
        }

        

        extract_message_data = extract_method_map[save_attachs_or_not]

        messages = []
        id = last_id
        if last_message_id:
            async for msg in channel.history(limit= MESSAGES_LIMIT, after = discord.Object(id=last_message_id), oldest_first=True):
                if msg.author == self.client_user: continue # Avoid save BOT self message
                id += 1
                message_data = await extract_message_data(msg, id, atacchment_save_path)
                messages.append(message_data)

        else:
            async for msg in channel.history(limit= MESSAGES_LIMIT, oldest_first=True):
                if msg.author == self.client_user: continue
                id+=1
                message_data = await extract_message_data(msg, id, atacchment_save_path)
                messages.append(message_data)

        latest_id = id
        if messages:
            latest_message_id = messages[-1]['message_id']
        else : latest_message_id = last_message_id

        return messages, latest_id, latest_message_id

    @staticmethod
    async def extract_message_data_save_attach(message:discord.Message, id, atacchment_save_path) -> Message:
        attachment_urls = []
        for att in message.attachments:
            save_path = f"{atacchment_save_path}/{att.filename}"
            attachment_urls.append(save_path)

            # await att.save(save_path)
            try : await att.save(save_path)
            except FileNotFoundError:
                makedirs(atacchment_save_path, exist_ok=True)
                await att.save(save_path)

        message_data = dc_msg_to_message_data(message, attachment_urls, id)

        return message_data
    
    @staticmethod
    async def extract_message_data_nosave_attach(message:discord.Message, id, atacchment_save_path) -> Message:
        if message.attachments : attachment_urls = ['no_save']
        else : attachment_urls = []
        message_data = dc_msg_to_message_data(message, attachment_urls, id)

        return message_data
    
    

async def dc_msg_to_type_msg(message:discord.Message, id:int, 
                             save_attach_or_not:bool = SAVE_ATTACH, 
                             attachment_fold = ATTACHMENT_FOLD) -> Message:
    if save_attach_or_not :
        msg = await TextChannelInfo.extract_message_data_save_attach(message, id, attachment_fold)
    else :
        msg = await TextChannelInfo.extract_message_data_nosave_attach(message, id, attachment_fold)
    return msg


class NotTextChannelError(Exception):
    pass


