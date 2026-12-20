"""Day 3：在内存里请求一个教学用 FastAPI 应用，不接数据库或模型。"""

from fastapi import FastAPI, HTTPException, Query
from fastapi.testclient import TestClient
from pydantic import BaseModel, ConfigDict, Field

app = FastAPI()
lessons = {3: "FastAPI 与 Pydantic"}


class Note(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    text: str = Field(min_length=1, max_length=2000)


@app.post("/lessons/{day}/preview")
def preview(day: int, note: Note, limit: int = Query(10, ge=1, le=50)):
    if day not in lessons:
        raise HTTPException(status_code=404, detail="课程不存在")
    return {"title": lessons[day], "preview": note.text[:limit]}


if __name__ == "__main__":
    with TestClient(app) as client:
        # 只改一个输入，观察错误来自 path、query、body 还是业务逻辑。
        cases = [
            ("3", 4, "  今天学习路由  ", 200),
            ("abc", 4, "今天学习路由", 422),
            ("3", 0, "今天学习路由", 422),
            ("3", 4, "   ", 422),
            ("99", 4, "今天学习路由", 404),
        ]
        for day, limit, text, expected in cases:
            url = f"/lessons/{day}/preview?limit={limit}"
            response = client.post(url, json={"text": text})
            assert response.status_code == expected
            data = response.json()
            if expected == 200:
                assert data["preview"] == "今天学习"
            print(response.status_code, url, data)
