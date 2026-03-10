import chromadb
import json, asyncio
from collections import defaultdict
from env_settings import *
from chromadb.utils.embedding_functions import EmbeddingFunction, DefaultEmbeddingFunction
from itertools import islice
from datetime import datetime, timezone, timedelta
from ai_manager import embedding_pool, EmbeddingClient
from type_hint import Message, RagId

from manage_data import get_server_info_json, get_tum_num
from llm_str import get_contents_str_by_messages, content_utc_conversion, extract_url
from manage_data import get_channel_ids
from db import sql_get_time_msgs, sql_get_msgs, get_channel_name
from web_some import web_preview



class ChromaEmbeddingFunction(EmbeddingFunction):
    def __init__(self, client, model_name, dimensions):
        self.client = client
        self.model_name = model_name
        self.dimensions = dimensions
    

    def __call__(self, texts):
        response = self.client.embeddings.create(
            model=self.model_name,
            input=texts,
            dimensions=self.dimensions
        )
        return [d.embedding for d in response.data]
    



class ChromaClient():
    def __init__(self, emb_client:EmbeddingClient, embedding_dim= EMBEDDING_DIMENSION,
                 chroma_client_path=CHROMA_CLIENT_PATH):
        
        self.emb_client = emb_client
        self.ef = ChromaEmbeddingFunction(self.emb_client.no_async_client, emb_client.model, embedding_dim)
        self.chroma_client = chromadb.PersistentClient(path=chroma_client_path)


    def query_rag(self, query_texts:str, n_results:int, collection_name:str = DEFAULT_COLLECTION_NAME) -> chromadb.QueryResult:
        collection = self._get_collection(collection_name)

        results = collection.query(
            query_texts=query_texts,
            n_results=n_results
        )
        
        return results
    
    async def query_rag_with_width(self, query_texts:str, n_results:int, msg_width=10, 
                             collection_name:str = DEFAULT_COLLECTION_NAME, 
                             ignore_ch:set[int]|None=None, show_rag_id=False, 
                             converse_utc:int|None = None) -> str:
        
        collection = self._get_collection(collection_name)
        # await self.emb_client.add_request(1)
        ignore_ch_list = list(ignore_ch)

        results = collection.query(
            query_texts=query_texts,
            n_results=n_results,
            where={
                "channel_id": {
                    "$nin": ignore_ch_list
                }
            } #where={'channel_id' not in ignore_ch}

        )


        rag_ids_str = results['ids'][0]
        rag_ids:list[RagId] = [tuple(map(int, rag_id_str.split('_'))) for rag_id_str in rag_ids_str]
        
        return get_width_message_str(rag_ids, msg_width, None, show_rag_id, converse_utc)
    
    def delete_rag_data_by_ch_id(self, guild_id:int|str , channel_id:int|str):
        
        collection = self._get_collection(str(guild_id))

        ids = collection.get()["ids"]
        delete_ids = []
        for rag_id in ids:
            g_id, ch_id, id = rag_id.split('_')
            if ch_id == str(channel_id): delete_ids.append(rag_id)

        collection.delete(ids=delete_ids)

    
    def _get_collection(self, collection_name:str) -> chromadb.Collection:
        try:
            collection = self.chroma_client.get_collection(name=collection_name, embedding_function=self.ef)

        except chromadb.errors.NotFoundError:
            collection = self.chroma_client.create_collection(name=collection_name, embedding_function=self.ef)

        return collection






def get_width_message_str(rag_ids:list[RagId], msg_width=10, 
                        ignore_ch:set[int]|None=None, show_rag_id = False, 
                        converse_utc:int|None = None
                        ) -> str:
    obj = [get_range_message_by_msg_width(rag_id, msg_width=msg_width, ignore_ch=ignore_ch) for rag_id in rag_ids]
    
    if not obj: 
        return "Got no one message."
    
    contents = []
    for o, rag_id in zip(obj, rag_ids):
        if o is None :continue 
        g_id, ch_id, id = rag_id

        conts = get_contents_str_by_messages(o, g_id, ch_id)
        contents += conts

    if contents:
        contents = list(set(contents)) # 去除list中重複的元素
        ids, docs = zip(*contents)
        output_text = reults_to_llm_input(ids, docs, show_rag_id=show_rag_id, 
                                            converse_utc=converse_utc)
        
        return output_text
    
    else : return "Got no one message."





def get_range_message_by_msg_width(rag_id:RagId, msg_width:int = 10, ignore_ch:set[int]|None=None) -> list[Message]:
    '''
    拿到指定 message，並回傳前後 msg_width 個的訊息 
    '''
    g_id, ch_id, id = rag_id
    target = id
    if ignore_ch and (int(ch_id) in ignore_ch):
        return None
        
    else: 
        start = target-msg_width if target > msg_width else 1
        end = target+msg_width

        return sql_get_msgs(g_id, ch_id, start, end)

def reults_to_llm_input(ids:list[str], docs:list[str], 
                        server_info_json = get_server_info_json(),
                        show_ch_id=False, show_rag_id=False,
                        converse_utc:int|None = None) -> str:
    '''
    ids : [gid_chid_id,]
    docs : [messages,]
    '''
    if converse_utc:
        def msg_utc_converse_or_not(msg):
            return content_utc_conversion(msg, converse_utc)
    else :
        def msg_utc_converse_or_not(msg): return msg

    bucket = defaultdict(list)
    for id, d in zip(ids, docs):
        g, ch, i = id.split('_')
        bucket[ch].append((g, ch, int(i), d))

    for ch in bucket:
        bucket[ch].sort(key=lambda x: x[2])          # 依 id 排序

    output_text = ''
    for ch in bucket:
        g_id = bucket[ch][0][0]
        # print(server_info_json[g_id]['channels'].keys())
        ch_name = get_channel_name(g_id, ch)

        ch_id_str = f" channel_id : {ch} " if show_ch_id  else ""

        output_text += f"\n\n頻道:{ch_name}{ch_id_str} 對話:[ \n"
        for g_id, ch_id, id, msg in bucket[ch]:
            rag_id_str = f" rag_id : {g_id}_{ch_id}_{str(id)}, " if show_rag_id  else ""
            output_text += f"({rag_id_str}{msg_utc_converse_or_not(msg)})\n"

        output_text+=']'
    return output_text


def get_today_messages_outputs(g_id:int, ch_id:int, utc:int, 
                               max_outputs:int=100) -> list[Message]:
    tz_offset = timezone(timedelta(hours=utc)) 
    current_datetime_with_tz = datetime.now(tz_offset)
    today = current_datetime_with_tz.date()

    start = datetime.combine(today, datetime.min.time(), tzinfo=tz_offset)
    end = start + timedelta(days=1)
    start = start.astimezone(timezone.utc)
    end = end.astimezone(timezone.utc)

    return sql_get_time_msgs(g_id, ch_id, start, end)

def get_today_messages_outputs_ch(g_id:int, ch_id:int, utc:int, 
                                  max_outputs:int=100) -> str:
    '''
    utc : 時區 ex. 8, -3, 0
    '''
    obj = get_today_messages_outputs(g_id, ch_id, utc, max_outputs)
    if obj:
        contents = get_contents_str_by_messages(obj, g_id, ch_id)
        ids, docs = zip(*contents)
        output_text = reults_to_llm_input(ids, docs, converse_utc=utc)
    
        return output_text
    
    else:
        return "Today has no message."

def get_today_messages_outputs_guild(g_id:int, utc:int, max_outputs:int=100, 
                                     show_ch_id=True) -> str:
    output_text = ""

    server_info_json = get_server_info_json()
    contents = []
    chs = get_channel_ids(server_info_json, g_id, CHANNEL_TYPE)
    for ch_id in chs:
        obj = get_today_messages_outputs(g_id, ch_id, utc, max_outputs)
        if obj:
            conts = get_contents_str_by_messages(obj, g_id, ch_id)
            contents += conts

    if contents:
        contents = list(set(contents)) # 去除list中重複的元素
        ids, docs = zip(*contents)
        output_text = reults_to_llm_input(ids, docs, show_ch_id=show_ch_id, converse_utc=utc)
        
        return output_text
    else:
        return "Today has no message."


async def get_web_title(text:str, max_desc_length=100, timeout: int = 10)->str:
    output_str = ''

    urls = extract_url(text)
    tasks = [web_preview(url, max_desc_length, timeout) for url in urls]
    results = await asyncio.gather(*tasks)

    for data in results:
        if data is not None:
            output_str += str(f"{{title: {data['title']}, Abstract: {data['summary']}}}")

    return output_str

async def add_web_title(text:str, max_desc_length=100, timeout: int = 10)->str:
    output_text = text

    urls = extract_url(text)
    tasks = [web_preview(url, max_desc_length, timeout) for url in urls]
    results = await asyncio.gather(*tasks)

    for url, data in zip(urls, results):
        if data is not None:
            web_info = f"{{title: {data['title']}, Abstract: {data['summary']}}}"
        else :
            web_info = '{Failed to browse website.}'

        output_text = output_text.replace(url, url + f':{web_info}. ')


    return output_text

