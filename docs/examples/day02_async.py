"""Day 2 实验一。只用标准库模拟网络等待，不访问模型或数据库。"""

import asyncio
import time


async def reply(name, delay, start, *, blocking=False):
    print(f"  {time.perf_counter() - start:.2f}s  {name} 开始")
    if blocking:
        time.sleep(delay)  # 故意阻塞事件循环，用于第三组对照
    else:
        await asyncio.sleep(delay)
    print(f"  {time.perf_counter() - start:.2f}s  {name} 完成")


async def main():
    # 练习：把 B 的等待改为 0.2 秒，先预测三组完成顺序，再运行。
    delay_a = 1.0
    delay_b = 1.0

    print("实验一：依次等待")
    start = time.perf_counter()
    await reply("A", delay_a, start)
    await reply("B", delay_b, start)

    print("实验二：并发等待")
    start = time.perf_counter()
    await asyncio.gather(
        reply("A", delay_a, start),
        reply("B", delay_b, start),
    )

    print("实验三：并发调度，但阻塞事件循环")
    start = time.perf_counter()
    await asyncio.gather(
        reply("A", delay_a, start, blocking=True),
        reply("B", delay_b, start, blocking=True),
    )


if __name__ == "__main__":
    asyncio.run(main())
