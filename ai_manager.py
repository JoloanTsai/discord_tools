import asyncio
import time
from openai import AsyncOpenAI, OpenAI
from collections import deque
from dataclasses import dataclass, field
from enum import Enum
from typing import Dict, List, Optional, Callable

class WorkerState(Enum):
    IDLE = 1      # 閒置可用
    BUSY = 2      # 正在工作中
    COOLDOWN = 3  # 冷卻中 (例如額度用完)

@dataclass
class WorkerMeta:
    worker: any
    state: WorkerState = WorkerState.IDLE
    last_minute_slot: int = 0
    last_day_slot: int = 0
    tpm_counter: int = 0
    tpd_counter: int = 0
    rpm_counter: int = 0
    rpd_counter: int = 0
    limits: dict|None = field(default_factory=lambda: {
        "tpm": 99999999,
        "tpd": 99999999,
        "rpm": 99999999,
        "rpd": 99999999,
    })
    cooldown_until: float = 0.0
    

class SmartMechinePool:
    def __init__(self, machines: list, expected_tokens: int = 3000):
        # 狀態字典：管理所有 Worker 的即時資訊
        self.pool: Dict[str, WorkerMeta] = {
            f"w_{i}": WorkerMeta(worker=m) for i, m in enumerate(machines)
        }
        for w_id, meta in self.pool.items():
            meta.worker._pool_w_id = w_id
            
        # 等待隊列：存儲正在等待資源的 Future
        self.waiters: asyncio.Queue[asyncio.Future] = asyncio.Queue()
        self.expected_tokens = expected_tokens
        self.worker_ids = list(self.pool.keys())
        self._current_idx = 0  # 用於紀錄輪詢位置

    def _get_worker(self) -> Optional[str]:
        now = time.time()
        minute_slot = int(now // 60)
        day_slot = int(now // 86400)
        total_workers = len(self.worker_ids)

        for _ in range(total_workers):
            self._current_idx = (self._current_idx + 1) % total_workers
            w_id = self.worker_ids[self._current_idx]
            meta = self.pool[w_id]

            if meta.state == WorkerState.BUSY:
                continue

            # [修正 1] 若 worker 正在外部 quota 冷卻 (report_quota_limit 所設)，
            # 先判斷冷卻時間是否已過；若未過，直接跳過（不浪費時間重置計數）
            if meta.cooldown_until > now:
                continue  # 冷卻時間尚未到，跳過
            elif meta.cooldown_until > 0:
                # 冷卻時間已過，清除冷卻標記並繼續往下判斷
                meta.cooldown_until = 0.0

            # 檢查並重置時間區間
            if minute_slot > meta.last_minute_slot:
                meta.tpm_counter = meta.rpm_counter = 0
                meta.last_minute_slot = minute_slot

            if day_slot > meta.last_day_slot:
                meta.tpd_counter = meta.rpd_counter = 0
                meta.last_day_slot = day_slot

            # [修正 2] 把 >= 改成 >，讓 limit 語義真正等於「每分鐘最多 N 次」
            # 原本 counter + 1 >= limit 導致 limit=3 時只能跑 2 次
            if (meta.tpm_counter + self.expected_tokens > meta.limits['tpm'] or
                meta.tpd_counter + self.expected_tokens > meta.limits['tpd'] or
                meta.rpm_counter + 1 > meta.limits['rpm'] or
                meta.rpd_counter + 1 > meta.limits['rpd']):

                meta.state = WorkerState.COOLDOWN
                continue

            meta.state = WorkerState.IDLE
            return w_id

        return None


    async def acquire(self):
        """獲取資源：有空閒直接拿，沒空閒則排隊等待"""
        while True:
            w_id = self._get_worker()
            
            if w_id:
                # 搶到可用 Worker，標記為 BUSY 並返回
                self.pool[w_id].state = WorkerState.BUSY
                return self.pool[w_id].worker
            
            # 全忙或全冷卻，建立 Future 進入等待
            loop = asyncio.get_running_loop()
            fut = loop.create_future()
            await self.waiters.put(fut)
            
            try:
                # 卡在這裡等 release 呼叫 fut.set_result(None) 喚醒
                await fut
                # 醒來後會直接進入下一次 while 迴圈，重新 _get_worker()
            except asyncio.CancelledError:
                # 如果排隊排到一半被取消 (例如外部 Task 被 cancel)
                raise

    async def release(self, worker):
        """釋放資源並更新用量，然後通知下一個等待者"""
        w_id = worker._pool_w_id
        used_tokens = worker.token_count
        meta = self.pool[w_id]
        

        # 1. 結算剛用掉的額度
        meta.rpm_counter += 1
        meta.rpd_counter += 1
        meta.tpm_counter += used_tokens
        meta.tpd_counter += used_tokens

        # [修正 3] release 後立刻預判是否已超限，若是直接標 COOLDOWN；
        # 否則設回 IDLE。這樣等待者被喚醒時 _get_worker 可立刻跳過
        # 已確定超限的 worker，不需每次都重新計算。
        if (meta.rpm_counter + 1 > meta.limits['rpm'] or
                meta.rpd_counter + 1 > meta.limits['rpd'] or
                meta.tpm_counter + self.expected_tokens > meta.limits['tpm'] or
                meta.tpd_counter + self.expected_tokens > meta.limits['tpd']):
            meta.state = WorkerState.COOLDOWN
        else:
            meta.state = WorkerState.IDLE

        # 2. 喚醒「一個」排隊中的等待者
        while not self.waiters.empty():
            fut = self.waiters.get_nowait()
            if not fut.done():  # 確保該排隊者沒被取消 (例如 timeout)
                fut.set_result(None)
                break


    async def report_quota_limit(self, w_id: str, cooldown_seconds: int = 3600):
        """當發現 Worker 額度用完時呼叫此函式"""
        meta = self.pool[w_id]
        meta.state = WorkerState.COOLDOWN
        meta.cooldown_until = time.time() + cooldown_seconds
        print(f"Worker {w_id} 進入冷卻，直到 {time.ctime(meta.cooldown_until)}")
        
        # 注意：這裡不呼叫 release，因為這個 worker 暫時廢了
        # 如果這是唯一工作的 worker，系統會自動在 acquire 卡住直到有其他 release



class LlmClient():
    def __init__(self, model_name, api_key, api_base_url, rpm=30, 
                 stream=False, temperature=0.05):
        self.model=model_name
        self.stream=stream
        self.temperature=temperature
        self.client = AsyncOpenAI(
            # This is the default and can be omitted
            api_key=api_key, 
            base_url=api_base_url
        )
        self.rpm = rpm
        self.requests = deque()
        self._lock = asyncio.Lock()
        self.token_count = 0

    async def run(self):
        # await self.add_request()
        # dojob()
        print('this')

    async def invoke(self, messages:list[dict], reasoning_effort=None)-> str:
        # await self.add_request()
        response =await self.client.chat.completions.create(
            messages=messages,
            model=self.model,
            stream=self.stream,
            temperature=self.temperature,
            reasoning_effort=reasoning_effort
        )
        self._usage_data_update(response)
        return response.choices[0].message.content
    
    async def invoke_json_response(self, messages:list[dict], response_format={"type": "json_object"}):
        # await self.add_request()
        response =await self.client.chat.completions.create(
            messages=messages,
            model=self.model,
            stream=self.stream,
            temperature=self.temperature,
            response_format=response_format,
        )
        await self._usage_data_update(response)
        return response.choices[0].message.content
    

    async def _usage_data_update(self, response):
        self.token_count += response.usage.total_tokens
    

    async def add_request(self):
        async with self._lock:
            while True:
                now = time.time()

                # 移除過期的 request
                while self.requests and self.requests[0] < now - 60:
                    self.requests.popleft()

                if len(self.requests) < self.rpm:
                    self.requests.append(now)
                    return

                wait_time = 60 - (now - self.requests[0])
                if wait_time > 0:
                    await asyncio.sleep(wait_time)


class EmbeddingClient():
    def __init__(self, model_name, api_key, api_base_url, rpm=100, dimensions=1536):
        self.model=model_name
        self.dimensions = dimensions
        self.rpm = rpm
        self.requests = deque()
        self._lock = asyncio.Lock()
        self.client = AsyncOpenAI(
            api_key=api_key, 
            base_url=api_base_url
        )
        self.no_async_client = OpenAI(
            api_key=api_key, 
            base_url=api_base_url
        )
        self.token_count=0
        

    async def embedding(self, docs:list[str]) -> list[list]:
        # await self.add_request(len(docs))
        response = await self.client.embeddings.create(
            input=docs,
            model=self.model,
            dimensions=self.dimensions
            
        )
        return [item.embedding for item in response.data]
    
    async def get_id_doc_embedding(self, ids:list[str], docs:list[str]) -> list[tuple[str, str, list]]:
        embeddings = await self.embedding(docs)

        return [(id_, doc_, emb_) for id_, doc_, emb_ in zip(ids, docs, embeddings)]
    
    async def add_request(self, counts:int):
        async with self._lock:
            while True:
                now = time.time()

                # 移除過期的 request
                while self.requests and self.requests[0] < now - 60:
                    self.requests.popleft()

                if len(self.requests) < self.rpm:
                    for _ in range(counts):
                        self.requests.append(now)
                    return

                wait_time = 60 - (now - self.requests[0])
                if wait_time > 0:
                    await asyncio.sleep(wait_time)
    

from env_settings import LLM_MODELS, EMBEDDING_MODELS, EMBEDDING_DIMENSION

llms = [LlmClient(x['model_name'], x['api_key'], x['api_url']) for x in LLM_MODELS]
llm_pool = SmartMechinePool(llms)

emb_models = [EmbeddingClient(x['model_name'], x['api_key'], x['api_url'], x['rpm'], EMBEDDING_DIMENSION) for x in EMBEDDING_MODELS]
embedding_pool = SmartMechinePool(emb_models)


async def pool_ai_invoke(pool, message):
    machine = await pool.acquire()
    print(machine)
    a = await machine.invoke(message)
    print(a)
    pool.release(machine)


if __name__ == '__main__':
    pass


