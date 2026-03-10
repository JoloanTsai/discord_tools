from sqlalchemy import Column, Integer, String, Boolean, Text, Index, Table
from sqlalchemy import text, insert, create_engine, delete, select
from sqlalchemy.orm import declarative_base, sessionmaker
# from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy.ext.declarative import declarative_base
from env_settings import CHAT_FOLD, DB_FILE, SERVER_INFO_FILE_PATH
from type_hint import *
from datetime import datetime, timezone, timedelta
from os import makedirs
import discord
import json
import os, asyncio


# 定義模型
Base = declarative_base()

class SqlMessage(Base):
    __tablename__ = 'messages'
    guild_id = Column(Integer)
    channel_id = Column(Integer)
    message = Column(Text)
    message_id = Column(Integer, primary_key=True)
    date = Column(Text) # isoformat
    id = Column(Integer)
    attachment_urls = Column(Text) # :list[str]
    author_id = Column(Integer)
    author_name = Column(Text)
    mentions = Column(Text, nullable=True) # :list[str] | None
    replied_message = Column(Text, nullable=True)
    replied_message_id= Column(Integer, nullable=True)

    __table_args__ = (
        Index('idx_guild_channel', "guild_id", "channel_id"),
    )



engine = create_engine(f'sqlite:///{DB_FILE}')
Base.metadata.create_all(engine) # 建立 'messages' 資料表

Session = sessionmaker(bind=engine)
session = Session()
SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)

sql_msg_table: Table = SqlMessage.__table__

# engine = create_async_engine(f'sqlite+aiosqlite:///{DB_FILE}')
# async def init_db():
#     # 獲取非同步連線
#     async with engine.begin() as conn:
#         await conn.run_sync(Base.metadata.create_all)

# SessionLocal = sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)

from sqlalchemy import bindparam

def sort_id_in_ch(ch_id:int, g_id:int|None = None):
    '''
    輸入 ch_id 後可以將該品到內的 id 重排為連續整數
    '''
    with engine.connect() as conn:
        stmt = select(sql_msg_table).where(
            *( [sql_msg_table.c.guild_id == g_id] if g_id else [] ), #if has g_id 才執行
            sql_msg_table.c.channel_id == ch_id,
        )

        rows = conn.execute(stmt.order_by(sql_msg_table.c.id)).fetchall()

        update_data = [
            {
                "target_id": row.id, 
                "new_id": i, 
                "msg_id": row.message_id  # 傳入 channel_id
            } 
            for i, row in enumerate(rows, 1)
        ]

        if update_data:
            update_stmt = (
                sql_msg_table.update()
                .where(sql_msg_table.c.message_id == bindparam("msg_id"))
                .values(id=bindparam("new_id"))
            )

            conn.execute(update_stmt, update_data)
            conn.commit()
        else:
            # 選擇性：印出日誌或直接略過
            print("No rows to update.")

def chat_fold_json_to_sqlite(CHAT_FOLD = CHAT_FOLD):
    def json_to_sql(JSONL_FILE, guild_id, channel_id):
        session = SessionLocal()
        data_to_save = []
        try:
            with open(JSONL_FILE, 'r', encoding='utf-8') as f:
                for line_num, line in enumerate(f):
                    try:
                        # 假設每行是一個完整的 JSON 物件
                        data = json.loads(line.strip())

                        # 處理 list[str] 欄位：將列表轉換為 JSON 字串
                        attachment_urls_str = json.dumps(data.get('attachment_urls', []))
                        mentions_str = json.dumps(data.get('mentions', None)) if data.get('mentions') is not None else None

                        # 建立 SqlMessage 物件
                        msg_obj = SqlMessage(
                            guild_id = guild_id,
                            channel_id = channel_id,
                            id=data.get('id'),
                            message=data.get('message'),
                            message_id=data.get('message_id'),
                            attachment_urls=attachment_urls_str,
                            date=data.get('date'),
                            author_id=data.get('author_id'),
                            author_name=data.get('author_name'),
                            mentions=mentions_str,
                            replied_message=data.get('replied_message'),
                            replied_message_id=data.get('replied_message_id')
                        )
                        data_to_save.append(msg_obj)

                    except json.JSONDecodeError:
                        print(f"Skipping bad JSON line at {JSONL_FILE}:{line_num + 1}")
                    except Exception as e:
                        print(f"Error processing line {line_num + 1}: {e}")
                        
            # 執行批量寫入，效率優於 session.add_all()
            session.bulk_save_objects(data_to_save)
            session.commit()
            print(f"成功將 {len(data_to_save)} 筆資料寫入 {DB_FILE}")

        except FileNotFoundError:
            print(f"錯誤：找不到檔案 {JSONL_FILE}。")
        except Exception as e:
            session.rollback()
            print(f"寫入資料庫時發生錯誤：{e}")
        
        finally : session.close()

    for guild_id in os.listdir(CHAT_FOLD):
        guild_folder_path = os.path.join(CHAT_FOLD, guild_id)
        if not os.path.isdir(guild_folder_path):continue

        for ch_josnl in os.listdir(guild_folder_path):
            ch_id = ch_josnl.replace('.jsonl', '')
            jsonl_path = os.path.join(guild_folder_path, ch_josnl)
            print(jsonl_path)

            json_to_sql(jsonl_path, guild_id, ch_id)

def check_index(table_name ='messages'):
    with engine.connect() as connection:
        print(f"## ⚙️ 資料表 '{table_name}' 的索引欄位：")

        # 1. 取得所有索引名稱
        index_list = connection.execute(
            text(f"PRAGMA index_list('{table_name}')")
        ).fetchall()
        
        # 2. 遍歷每個索引，找出它包含的欄位
        for index_row in index_list:
            index_name = index_row[1] # 索引名稱通常在第二個欄位
            
            # 排除 SQLite 內部自動建立的，例如主鍵
            if index_name.startswith('sqlite_autoindex'):
                continue 

            # 查詢索引包含的欄位資訊
            field_info = connection.execute(
                text(f"PRAGMA index_info('{index_name}')")
            ).fetchall()
            
            # 提取欄位名稱
            columns = [info[2] for info in field_info] # 欄位名稱通常在第三個欄位
            
            print(f"* **{index_name}** 包含欄位: {', '.join(columns)}")

def add_msg_to_sql(messages:list[Message], g_id, ch_id):
    session = SessionLocal()
    data_to_save = [message_to_sql_message(message, g_id, ch_id) for message in messages]
    try:
        session.bulk_save_objects(data_to_save)
        session.commit()
        # print(f"成功將 {len(data_to_save)} 筆資料寫入 {DB_FILE}")

    except Exception as e:
        session.rollback()
        print(f"將{data_to_save}寫入資料庫時發生錯誤：{e}")
    
    finally : session.close()

            
async def add_msg_to_sql_async(messages:list[Message], g_id, ch_id):
    async with SessionLocal() as session:
        # data_to_save = [message_to_sql_message(message, g_id, ch_id) for message in messages]
        sql_sg_dict = [message_add_ch_g_id(message, g_id, ch_id) for message in messages]
        try:
            await session.execute(insert(SqlMessage.__table__), sql_sg_dict)
            await session.commit()
            # print(f"成功將 {len(data_to_save)} 筆資料寫入 {DB_FILE}")

        except Exception as e:
            # raise e
            await session.rollback()
            print(f"將{sql_sg_dict}寫入資料庫時發生錯誤：{e}")
        

def delete_sql_data(col_name, col_num):
    '''
    col_name : SqlMessage.obeject

    刪除指定 col_name == 特定數值(col_num)的所有 data
    ex. delete_sql_data(SqlMessage.channel_id, 123456) 刪除 channel_id==123456 的資料
    '''
    session = SessionLocal()
    try:
        stmt = delete(SqlMessage).where(col_name == col_num)
        session.execute(stmt)
        session.commit()

    except Exception as e:
        session.rollback()
        print(f"寫入資料庫時發生錯誤：{e}")
    
    finally : session.close()

def sql_operate():
    session = SessionLocal()
    try:
        session.commit()

    except Exception as e:
        session.rollback()
        print(f"寫入資料庫時發生錯誤：{e}")
    
    finally : session.close()

def message_to_sql_message(message:Message, g_id, ch_id) -> SqlMessage:
    # 處理 list[str] 欄位：將列表轉換為 JSON 字串
    attachment_urls_str = json.dumps(message.get('attachment_urls', []))
    mentions_str = json.dumps(message.get('mentions', None)) if message.get('mentions') is not None else None

    # 建立 SqlMessage 物件
    msg_obj = SqlMessage(
        guild_id = g_id,
        channel_id = ch_id,
        id=message.get('id'),
        message=message.get('message'),
        message_id=message.get('message_id'),
        attachment_urls=attachment_urls_str,
        date=message.get('date'),
        author_id=message.get('author_id'),
        author_name=message.get('author_name'),
        mentions=mentions_str,
        replied_message=message.get('replied_message'),
        replied_message_id=message.get('replied_message_id')
    )

    return msg_obj

def message_add_ch_g_id(message:Message, g_id, ch_id) -> dict:
    msg = message
    attachment_urls_str = json.dumps(msg.get('attachment_urls', []))
    mentions_str = json.dumps(msg.get('mentions', None)) if msg.get('mentions') is not None else None
    msg['guild_id'] = g_id
    msg['channel_id'] = ch_id
    msg['attachment_urls'] = attachment_urls_str
    msg['mentions'] = mentions_str

    return msg

def sql_get_msgs(g_id:int, ch_id:int, id_start:int, id_stop:int) -> list[Message]:
    '''
    其實輸出的 Message 還多了 guild_id, channel_id :P
    '''
    with engine.connect() as conn:
        stmt = select(sql_msg_table).where(
        sql_msg_table.c.guild_id == g_id,
        sql_msg_table.c.channel_id == ch_id,
        sql_msg_table.c.id >= id_start,
        sql_msg_table.c.id <= id_stop,
    )

        result = conn.execute(stmt)
        result_list_dict = [row._asdict() for row in result]

    return result_list_dict

def sql_get_time_msgs(g_id:int, ch_id:int, start_dt:datetime, end_dt:datetime, 
                      max_outputs:int = 100) -> list[Message]:
    with engine.connect() as conn:
        stmt = select(sql_msg_table).where(
            sql_msg_table.c.guild_id == g_id,
            sql_msg_table.c.channel_id == ch_id,
            sql_msg_table.c.date >= start_dt,  # 建議用 >= 和 <
            sql_msg_table.c.date < end_dt
        )
        result = conn.execute(stmt)
        result_list_dict = [row._asdict() for row in result]
    
    return result_list_dict[-max_outputs:]




if __name__ == '__main__':
    # d = [
    #     {"id": 1, "message": "test", "message_id": 1, "attachment_urls": [], "date": "2025-11-11 15:56:41.380000+00:00", "author_id": 844105761977008149, "author_name": "Joloan", "mentions": None, "replied_message": None, "replied_message_id": None},
    #     {"id": 1, "message": "test", "message_id": 2, "attachment_urls": [], "date": "2025-11-11 15:56:41.380000+00:00", "author_id": 844105761977008149, "author_name": "Joloan", "mentions": None, "replied_message": None, "replied_message_id": None}
    # ]

    # add_msg_to_sql(d, 1, 2)
    # chat_fold_json_to_sqlite()
    # delete_sql_data(SqlMessage.message_id, 1415222552619651102)
    pass


# Server Info

def get_server_info_json(server_info_file_path=SERVER_INFO_FILE_PATH) -> dict:
    try : 
        with open(server_info_file_path, 'r', encoding="utf-8") as f:
            server_info_json = json.load(f)
    except FileNotFoundError : server_info_json = {}

    return server_info_json


def get_server_guild_info(g_id:int|str, server_info_file_path=SERVER_INFO_FILE_PATH) -> GuildInfo:
    '''
    未來可以改用調用資料庫
    '''
    server_info_json = get_server_info_json(server_info_file_path)

    return server_info_json.get(str(g_id), {})


def get_server_channels(g_id:int|str, server_info_file_path=SERVER_INFO_FILE_PATH) -> dict[str, ChannelInfo]:
    '''
    未來可以改用調用資料庫
    '''
    server_info_json = get_server_info_json(server_info_file_path)

    return server_info_json.get(str(g_id), {}).get("channels", {})

def get_channel_info(g_id:int|str, ch_id:int|str, server_info_file_path=SERVER_INFO_FILE_PATH) -> dict[str, ChannelInfo]:
    '''
    未來可以改用調用資料庫
    '''
    server_info_json = get_server_info_json(server_info_file_path)

    return server_info_json.get(str(g_id), {}).get("channels", {}).get(str(ch_id), {})

def get_channel_name(g_id:int|str, ch_id:int|str, server_info_file_path=SERVER_INFO_FILE_PATH) -> str:
    '''
    未來可以改用調用資料庫
    '''

    server_info_json = get_server_info_json(server_info_file_path)
    
    return server_info_json.get(str(g_id), {}).get("channels", {}).get(str(ch_id), {}).get('channel_name', {})

def get_gids_from_chids_server_info(ch_ids:list[int], server_info_file_path=SERVER_INFO_FILE_PATH)->list[str]:
    '''
    未來可以改用調用資料庫
    '''
    server_info_json = get_server_info_json(server_info_file_path)
    # 建立反向索引
    state_to_country = {ch_id: guild_id for guild_id, g_info in server_info_json.items() for ch_id in g_info.get("channels", {})}
    g_ids_str = [state_to_country.get(str(ch_id), None) for ch_id in ch_ids]
    return g_ids_str



def update_server_info_by_g_id_json(new_guild_info_data:GuildInfo, server_info_file_path=SERVER_INFO_FILE_PATH):

        server_info_json = get_server_info_json(server_info_file_path)
        g_id = new_guild_info_data['guild_id']
        server_info_json[str(g_id)] = new_guild_info_data
        save_json(server_info_json, server_info_file_path)




def update_new_json_format(j_data:dict):
    pass




def save_jsonl(json_dict:list, save_fold:str, file_name:str):
    try:
        with open(os.path.join(save_fold, file_name), "a", encoding="utf-8") as json_file:
            for j_dict in json_dict:
                j_data = json.dumps(j_dict, ensure_ascii=False)
                json_file.write(j_data + '\n')
    except FileNotFoundError:
        makedirs(save_fold, exist_ok=True)
        with open(os.path.join(save_fold, file_name), "a", encoding="utf-8") as json_file:
            for j_dict in json_dict:
                j_data = json.dumps(j_dict, ensure_ascii=False)
                json_file.write(j_data + '\n')

def save_json(json_dict:dict|list, save_path:str):
    j_data = json.dumps(json_dict, indent=2, ensure_ascii=False)
    try:
        save_fold, file_name = os.path.split(save_path)
        with open(os.path.join(save_fold, file_name), "w", encoding="utf-8") as json_file:
            json_file.write(j_data)
    except FileNotFoundError:
        makedirs(save_fold, exist_ok=True)
        with open(os.path.join(save_fold, file_name), "w", encoding="utf-8") as json_file:
            json_file.write(j_data)


