"""Day 2 实验二。只用标准库对比不同会话和同一会话的执行顺序。"""

import asyncio
import os
import threading
import time


async def experiment(same_conversation, limit=4):
    group = "同一会话" if same_conversation else "不同会话"
    print(f"\n{group}，并发上限 {limit}")
    start = time.perf_counter()
    locks = {"C1": asyncio.Lock(), "C2": asyncio.Lock()}
    slots = asyncio.Semaphore(limit)

    def log(cid, event):
        elapsed = time.perf_counter() - start
        task = asyncio.current_task().get_name()
        print(
            f"{elapsed:.2f}s  PID={os.getpid()}  TID={threading.get_native_id()}"
            f"  任务={task}  会话={cid}  {event}"
        )

    async def reply(cid, delay):
        log(cid, "请求到达")
        async with locks[cid], slots:
            log(cid, "开始等回复")
            await asyncio.sleep(delay)  # 只模拟网络等待，不调用大模型
            log(cid, "完成")
            return asyncio.current_task().get_name()

    task_a = asyncio.create_task(reply("C1", 1.0), name="A")
    task_b = asyncio.create_task(reply("C1" if same_conversation else "C2", 0.2), name="B")
    results = await asyncio.gather(task_a, task_b)
    print("gather 返回的结果列表", results)


async def main():
    for limit in (4, 1):
        await experiment(same_conversation=False, limit=limit)
        await experiment(same_conversation=True, limit=limit)


if __name__ == "__main__":
    asyncio.run(main())
