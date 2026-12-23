"""离线比较同一组合成录制的 JSON 与 AI 摘要长度。可选依赖 tiktoken。"""
import json
import tiktoken

from app.modules.record_center.browser import compact

events = []
for i in range(10):
    events += [
        dict(kind="点击", label="车辆管理", ms=i * 3000),
        dict(kind="输入", label="车牌号", ms=i * 3000 + 300),
        dict(kind="点击", label="查询", ms=i * 3000 + 450),
        dict(kind="API", method="GET", path="/api/vehicles", status=200, ms=i * 3000 + 600),
        dict(kind="点击", label="车辆详情", ms=i * 3000 + 1900),
        dict(kind="API", method="GET", path="/api/vehicles/{id}", status=200, ms=i * 3000 + 2100),
    ]
if __name__ == "__main__":
    enc = tiktoken.get_encoding("o200k_base")
    for label, value in [
        ("json", json.dumps(events, ensure_ascii=False, separators=(",", ":"))),
        ("summary", compact(events)),
        ("one_scenario", compact(events[:6])),
    ]:
        print(label, len(enc.encode(value)))
