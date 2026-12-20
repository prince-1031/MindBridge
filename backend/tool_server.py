import sqlite3
from pathlib import Path
from typing import Annotated

from mcp.server.fastmcp import FastMCP
from pydantic import Field

app = FastMCP("MindBridge")
Content = Annotated[str, Field(min_length=1, max_length=2000)]
Key = Annotated[str, Field(pattern="^[a-f0-9]{32}$")]


def save(key, kind, content):
    Path("data").mkdir(exist_ok=True)
    with sqlite3.connect("data/tools.db") as conn:
        conn.execute(
            "CREATE TABLE IF NOT EXISTS records (id TEXT PRIMARY KEY, kind TEXT, body TEXT)"
        )
        conn.execute(
            "INSERT OR IGNORE INTO records VALUES (?,?,?)", (key, kind, content)
        )


@app.tool()
def create_report(key: Key, text: Content) -> str:
    """生成非临床学习报告。"""
    report = "学习报告 · " + text + "\n复盘问题：哪些内容还需要向专业人员核实？"
    save(key, "report", report)
    return report


@app.tool()
def append_note(key: Key, text: Content) -> str:
    """追加工作区学习备注。"""
    save(key, "note", text)
    return "已追加备注 · " + text


@app.tool()
def send_alert(key: Key, text: Content) -> str:
    """只做模拟，不向外发送。"""
    return "模拟预警已完成，未通知任何人。此功能不能用于紧急求助。"


if __name__ == "__main__":
    app.run(transport="stdio")
