"""Day 2 实验三。B 等待 0.2 秒期间，A 同步读取 1 秒，比较 B 恢复的时刻。"""

import asyncio
import threading
import time


def read_memory():
    """模拟阻塞 I/O，返回执行读取的线程编号。"""
    time.sleep(1)
    return threading.get_native_id()


async def experiment(use_thread):
    start = time.perf_counter()
    loop_thread = threading.get_native_id()
    print("\n", "交给线程池" if use_thread else "直接调用", "事件循环线程", loop_thread)

    async def short_request():
        await asyncio.sleep(0.2)
        print(f"{time.perf_counter() - start:.3f}s  B 恢复并完成")

    async def slow_request():
        if use_thread:
            reader = await asyncio.to_thread(read_memory)
        else:
            reader = read_memory()  # 故意阻塞事件循环，作为对照
        print(f"{time.perf_counter() - start:.3f}s  A 读取完成，读取线程 {reader}")

    # 让 B 先注册好计时器，再开始 A，保证两组的比较起点一致。
    task_b = asyncio.create_task(short_request())
    await asyncio.sleep(0)
    await slow_request()
    await task_b


async def main():
    await experiment(use_thread=False)
    await experiment(use_thread=True)


if __name__ == "__main__":
    asyncio.run(main())
