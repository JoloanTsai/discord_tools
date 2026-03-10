from collections.abc import Callable
from collections import defaultdict
from typing import Awaitable
import sys
import os
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import asyncio
import json
import chromadb
from env_settings import *
from ai_manager import SmartMechinePool, embedding_pool
# from llm_response import get_contents_str_by_messages
from itertools import islice
from chromadb.utils.embedding_functions import EmbeddingFunction

from manage_data import get_tum_num, save_tem_num
from llm_str import get_contents_str_by_messages
from db import sql_get_msgs
from type_hint import Message



def get_last_id_from_tem(tem_num:dict, channel_id):
    channel_data = tem_num.get(str(channel_id), {})
    last_id = channel_data.get('last_id', 0)
    
    return last_id

def get_contents_from_chat(ignore_ch:set[int]|None=None) -> list[tuple[str, str]]:
    '''
    不分 guild，會全部拿出
    使用embedding 資料夾內的 tem_num.json 比較 chat_fold 內的 tem_num.json，
    查看哪些是還沒被加進向量資料庫的內容，輸出 contents，並更新 embedding/tem_num.json

    return list[(g_id, contents)]
    '''

    dc_tem = get_tum_num(CHAT_FOLD)
    emb_tem = get_tum_num(EMBEDDING_FOLD)

    contents :list[tuple[str, str]] = []
    message_ids: list = []
    for g_id_str in dc_tem:
        for ch_id_str in dc_tem[g_id_str]:
            if ignore_ch and int(ch_id_str) in ignore_ch : continue

            if ch_id_str not in emb_tem:
                d = emb_tem.setdefault(ch_id_str, {})
                d['last_id'] = 0
            
            ch_target = dc_tem[g_id_str][ch_id_str]


            new_message = ch_target['last_id'] - emb_tem[ch_id_str]['last_id']
            if new_message == 0 : continue

            obj = sql_get_msgs(int(g_id_str), ch_id_str, emb_tem[ch_id_str]['last_id'], ch_target['last_id'])
            conts = get_contents_str_by_messages(obj, g_id_str, int(ch_id_str))
                
            contents += conts

            message_ids += [msg['message_id'] for msg in obj]

            d = emb_tem.setdefault(ch_id_str, {})
            d['last_id'] = ch_target['last_id']

    def save_emb_tem_num():
        save_tem_num(emb_tem, EMBEDDING_FOLD)
    
    return contents, message_ids, save_emb_tem_num

def get_contents_from_guild(guild_id:int, ignore_ch:set[int]|None=None) -> list[tuple[str, str]]:
    '''
    指定 guild
    使用embedding 資料夾內的 tem_num.json 比較 chat_fold 內的 tem_num.json，
    查看哪些是還沒被加進向量資料庫的內容，輸出 contents，並更新 embedding/tem_num.json

    return : [()]
    '''

    dc_tem = get_tum_num(CHAT_FOLD)
    emb_tem = get_tum_num(EMBEDDING_FOLD)
    dc_tem_guild = dc_tem[str(guild_id)]

    contents :list[tuple[str, str]] = []
    message_ids: list = []

    for ch_id_str in dc_tem_guild:
        if ignore_ch and int(ch_id_str) in ignore_ch : continue # 如果不是在 ignore_ch 內就跳過

        if ch_id_str not in emb_tem:
            d = emb_tem.setdefault(ch_id_str, {})
            d['last_id'] = 0


        new_message = dc_tem_guild[ch_id_str]['last_id'] - emb_tem[ch_id_str]['last_id']
        if new_message == 0 : continue

        obj = sql_get_msgs(guild_id, ch_id_str, emb_tem[ch_id_str]['last_id'], dc_tem_guild[ch_id_str]['last_id'])
        conts = get_contents_str_by_messages(obj, guild_id, int(ch_id_str))
        
        contents += conts

        message_ids += [msg['message_id'] for msg in obj]

        d = emb_tem.setdefault(ch_id_str, {})
        d['last_id'] = dc_tem_guild[ch_id_str]['last_id']

    def save_emb_tem_num():
        save_tem_num(emb_tem, EMBEDDING_FOLD)
    
    return contents, message_ids, save_emb_tem_num

async def batch_rag(pool: SmartMechinePool, task_queue: asyncio.Queue):
    """從任務隊列取任務，用空閒的客戶端處理"""
    results = []
    
    async def worker():
        while True:
            try:
                task = await task_queue.get()
                if task is None: break # 結束信號
                content, msg_ids = task

                
                ids = [cont[0] for cont in content]
                docs = [cont[1] for cont in content]
                
                # 取得空閒客戶端
                client = await pool.acquire()
                
                try:
                    a = await client.get_id_doc_embedding(ids, docs)
                    a = [t + (msg_id,) for t, msg_id in zip(a, msg_ids)]
                    results.extend(a)
                    
                finally:
                    await pool.release(client)
                    task_queue.task_done()
                    
            except Exception as e:
                raise e
                print(f"處理錯誤: {e}")
    
    # 啟動工作協程
    workers = [asyncio.create_task(worker()) for _ in range(pool.worker_num)]  # 可調整工作者數量
    
    # 等待任務隊列清空
    await task_queue.join()
    
    # 發送結束信號
    for _ in workers:
        await task_queue.put(None)
    
    # 等待所有工作者結束
    await asyncio.gather(*workers)

    return results


# def embedding(client, ids, docs:list[str]) -> list[list]:
    # response =client.embeddings.create(
    #     input=docs,
    #     model=EMBEDDING_MODEL,
    #     dimensions=1536
    # )

#     return [(id_, doc_, emb_) for id_, doc_, emb_ in zip(ids, docs, [item.embedding for item in response.data])]

def cut_list_by_batch(contents_list:list[str, str], batch_size):
    '''
    將 contents 依照batch_size 的大小切，讓每個 Client 一次處理 batch_size 的量
    '''
    return [contents_list[i:i + batch_size] for i in range(0, len(contents_list), batch_size)]


def add_vectors_in_chroma(contents:list[tuple[str, str, list, str]], collection_name:str, 
                          embedding_function = None, batch_size = 5000):
    '''
    將ids, documents, embeddings, message_id 加進 chroma 資料庫
    '''
    if contents:
        chroma_client = chromadb.PersistentClient(CHROMA_CLIENT_PATH)
        try:
            collection = chroma_client.get_collection(name=collection_name, embedding_function=embedding_function)
        except chromadb.errors.NotFoundError:
            collection = chroma_client.create_collection(name=collection_name, embedding_function=embedding_function)

        # collection.upsert(
        #     ids=[cont[0] for cont in contents],
        #     documents=[cont[1] for cont in contents],
        #     embeddings=[cont[2] for cont in contents],
        # )
        

        for i in range(0, len(contents), batch_size):
            batch = contents[i:i+batch_size]
            batch_metadatas = []
            for c in batch:
                g_id, ch_id, doc_id = c[0].split('_') # 假設 c[0] 是你的 ID 字串
                batch_metadatas.append({
                    'guild_id': int(g_id),
                    'channel_id': int(ch_id),
                    'id': int(doc_id),
                    'message_id' : str(c[3])
                })
            collection.upsert(
                ids=[c[0] for c in batch],
                documents=[c[1] for c in batch],
                embeddings=[c[2] for c in batch],
                metadatas=batch_metadatas
            )




async def rag_new_message_by_guild(guild_id:int|None, ignore_ch:set[int]|None=None, 
                                   text_predeal_func:Callable[[str], Awaitable[str]]|None=None):
    '''
    guild_id:int :只針對單一 guild 內的訊息去做 RAG
    guild_id:None :對所有訊息做RAG
    text_predeal_func :對embedding 前的字串做處理，輸入輸出必須都是 str
    '''
    if guild_id is not None:
        contents, message_ids, save_emb_tem_num = get_contents_from_guild(guild_id, ignore_ch)
    else :
        contents, message_ids, save_emb_tem_num = get_contents_from_chat(ignore_ch)

    if contents:
        print(f"正在處理 {len(contents)} 條新訊息...")

        if text_predeal_func:
            contents = [(rag_id_str, await text_predeal_func(doc)) for rag_id_str, doc in contents]

        batched_contents = cut_list_by_batch(contents, BATCH_SIZE)
        batched_msg_ids = cut_list_by_batch(message_ids, BATCH_SIZE)

        print(batched_msg_ids, len(batched_contents))

        
        q = asyncio.Queue()

        # for x in batched_contents:
        #     q.put_nowait(x)
        for contents, msg_ids in zip(batched_contents, batched_msg_ids):
            # 每個 batch 本身可能是 list，直接一起放入
            q.put_nowait((contents, msg_ids))

        results:list[tuple[str, str, list, str]] = await batch_rag(embedding_pool, q) # list[tuple[id, doc, embedding]]

        if guild_id is None:
            grouped_data = defaultdict(list)
            for rag_id_str, doc, emb, msg_id in results:
                guild_id_str = rag_id_str.split('_')[0]
                grouped_data[guild_id_str].append((rag_id_str, doc, emb, msg_id))

            dict_result = dict(grouped_data) # 依 guild_id 分好類的 results
            for g_id_str in dict_result :
                dict_result[g_id_str]
                add_vectors_in_chroma(dict_result[g_id_str], g_id_str) # 依 guild_id 分別加入 chroma

        else: 
            add_vectors_in_chroma(results, str(guild_id))

        save_emb_tem_num()
        print("RAG complete!")
    
    else : print("Has no more new data need to rag")

async def rag_a_new_message(message:Message, guild_id:int, channel_id:int, 
                            message_id, ignore_ch:set[int]|None=None):
    
    ch_id_str = str(channel_id)
    emb_tem = get_tum_num(EMBEDDING_FOLD)
    contents = get_contents_str_by_messages([message], guild_id, channel_id)

    if contents:
        batched_contents = cut_list_by_batch(contents, 1)
        batched_msg_ids = cut_list_by_batch([message_id], 1)

        q = asyncio.Queue()
        # for x in batched_contents:
        #     q.put_nowait(x)
        for contents, msg_ids in zip(batched_contents, batched_msg_ids):
            # 每個 batch 本身可能是 list，直接一起放入
            q.put_nowait((contents, msg_ids))

        results:list[tuple[str, str, list, str]] = await batch_rag(embedding_pool, q) # list[tuple[id, doc, embedding]]
        add_vectors_in_chroma(results, str(guild_id))

        d = emb_tem.setdefault(ch_id_str, {})
        d['last_id'] = message['id']
        save_tem_num(emb_tem, EMBEDDING_FOLD)

        print("RAG complete!")
    
    else : print("Something wrong!")

    
    

    
# if __name__ == '__main__':
#     import time

#     start = time.time()
#     asyncio.run(rag_new_message_by_guild(1216378539947851786))
#     print(f"excute time : {str(time.time() - start)} s")














def batch_update_metadata(collection, batch_size=5000):
    # 1. 取得總數
    total_count = collection.count()
    print(f"總計資料量: {total_count}")

    for i in range(0, total_count, batch_size):
        # 2. 獲取當前分段的資料 (只需 ids)
        current_batch = collection.get(
            include=[], # 節省頻寬，只拿 ID
            limit=batch_size,
            offset=i
        )
        
        batch_ids = current_batch["ids"]
        if not batch_ids:
            break
            
        new_metadatas = []
        
        # 3. 解析 ID 字串 (假設格式為 data1_data2_num1)
        for doc_id in batch_ids:
            g_id, ch_id, id = doc_id.split('_')
            msg = sql_get_msgs(int(g_id), int(ch_id), id, id)
            msg = msg[0]
            # 取得最後一部分並轉為整數，供後續 1~150 篩選

            # new_metadatas.append(
            #     {
            #     'guild_id' : int(g_id),
            #     'channel_id' : int(ch_id),
            #     'id' : int(id)
            #         }
            # )
            new_metadatas.append(
                {
                    'message_id' : int(msg['message_id'])
                }
            )

        # 4. 更新當前分批
        collection.update(
            ids=batch_ids,
            metadatas=new_metadatas
        )
        
        print(f"已完成: {i + len(batch_ids)} / {total_count}")

def verify_update(collection, n=5):
    # 抽樣檢查
    sample = collection.get(limit=n, include=["metadatas"])
    
    for i in range(len(sample["ids"])):
        print(f"ID: {sample['ids'][i]}")
        print(f"Metadata: {sample['metadatas'][i]}")
        print("-" * 20)




# # 執行
# if __name__ == '__main__':
#     import time

#     start = time.time()
    
#     client = chromadb.PersistentClient(CHROMA_CLIENT_PATH)
#     collection_names = [col.name for col in client.list_collections()]

#     # 批次更新範例
#     for name in collection_names:
#         try :
#             col = client.get_collection(name)
#             batch_update_metadata(col)

#             verify_update(col)
#         except:
#             print(f'{name} update failed!!')


#     print(f"excute time : {str(time.time() - start)} s")