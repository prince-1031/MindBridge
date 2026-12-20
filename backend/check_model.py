"""One real, billable probe without user content."""

import asyncio

import httpx
import model


async def check():
    if not model.settings():
        raise SystemExit("请先在项目 .env 填写 LLM_API_KEY")
    try:
        result = await model.complete(
            "这是接口测试，请只回复 OK", {"summary": "", "recent": []}, [], None
        )
    except httpx.HTTPStatusError as exc:
        raise SystemExit("模型服务返回 HTTP " + str(exc.response.status_code)) from None
    except Exception:
        raise SystemExit("模型连接或解析失败，请检查网络及配置") from None
    print(model.label(), "收到有效响应", len(result), "字符")


if __name__ == "__main__":
    asyncio.run(check())
