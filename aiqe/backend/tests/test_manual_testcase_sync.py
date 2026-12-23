"""manual_testcase_sync 模块测试

覆盖：
- apitest 同步 → api/模块名/<id>.yaml（步骤由 request/headers/urlParams/body 合成）
- uitest + 平台=安卓 → app/<模块名>/<id>.yaml
- uitest + 平台=浏览器 → web/<模块名>/<id>.yaml
- uitest + 无平台 → ui/<模块名>/<id>.yaml
- 同步已有 case_id → 覆盖更新（updated=True），不重复追加
- 校验：case_id 必须 32 hex；moduleName 拒绝路径穿越
"""
from __future__ import annotations

from pathlib import Path as Path
import pytest

from app.modules.manual_testcase_sync import service
from app.modules.manual_testcase_sync.schemas import (
    CasePayload, CaseTable, CaseExpectedItem,
)


# ============================================================
# 工具
# ============================================================

def _make_project(client, auth_header: dict, tmp_path, monkeypatch) -> dict:
    """创建一个项目，并把工作空间根目录重定向到 tmp_path"""
    from app.config import settings
    fake_root = tmp_path / "mts_ws"
    fake_root.mkdir()
    monkeypatch.setattr(settings, "WORKSPACE_ROOT", str(fake_root))
    r = client.post("/api/projects", headers=auth_header, json={"name": "sync-测试项目"})
    assert r.json()["ok"] is True, r.json()
    return r.json()["data"]


def _apitest_payload(case_id: str = "a1b2c3d4e5f60718293a4b5c6d7e8f90"):
    return CasePayload(
        id=case_id,
        title="登录-正常",
        info=CaseTable(
            header=["字段", "内容"],
            rows=[
                ["用例编号", case_id],
                ["用例名称", "登录-正常"],
                ["优先级", "P0"],
                ["前置条件", "未登录态"],
            ],
        ),
        request=CaseTable(
            header=["项目", "内容"],
            rows=[
                ["请求URL", "http://example.com/api/login"],
                ["请求方法", "POST"],
            ],
        ),
        headers=CaseTable(
            header=["参数名", "值", "说明"],
            rows=[["Authorization", "Bearer {{token}}", "登录态"]],
        ),
        urlParams=CaseTable(
            header=["参数名", "值", "说明"],
            rows=[],
        ),
        body=CaseTable(
            header=["参数名", "值", "说明"],
            rows=[
                ["phone", "13800000000", "手机号"],
                ["password", "{{pwd}}", "密码"],
            ],
        ),
        expected=[
            CaseExpectedItem(text="返回 200", ordered=False),
            CaseExpectedItem(text="跳转首页", ordered=False),
        ],
    )


def _uitest_payload(case_id: str, platform: str | None):
    rows = [
        ["用例编号", case_id],
        ["用例名称", "发货人姓名-正常输入"],
        ["优先级", "P1"],
        ["前置条件", "已登录态"],
    ]
    if platform:
        rows.append(["平台", platform])
    return CasePayload(
        id=case_id,
        title="发货人姓名-正常输入",
        info=CaseTable(header=["字段", "内容"], rows=rows),
        steps=["点击「发货人姓名」输入框", "输入 {{ 合法姓名 }}"],
        expected=[CaseExpectedItem(text="输入框回显姓名", ordered=False)],
    )


def _sync(client, auth_header, project_id: str, source_type: str,
          module_name: str, case: CasePayload):
    body = {
        "sourceType": source_type,
        "moduleName": module_name,
        "case": case.model_dump(),
    }
    return client.post(
        "/api/manual-testcases/sync", headers=auth_header,
        params={"projectId": project_id}, json=body,
    )


# ============================================================
# 路由 + 业务
# ============================================================

def test_apitest_sync_creates_api_yaml_and_index(client, auth_header, tmp_path, monkeypatch):
    """apitest 类型 → AI-自动化测试用例/api/<模块>/<id>.yaml"""
    p = _make_project(client, auth_header, tmp_path, monkeypatch)
    ws = Path(p["workspacePath"])
    r = _sync(client, auth_header, p["id"], "apitest", "登录", _apitest_payload())
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["ok"] is True, body
    d = body["data"]
    assert d["target_type"] == "api"
    assert d["module_name"] == "登录"
    assert d["updated"] is False

    # case yaml：按 Phase1 已有格式，case_content.request 是结构化对象
    case_file = ws / "AI-自动化测试用例" / "api" / "登录" / f"{_apitest_payload().id}.yaml"
    assert case_file.exists(), f"case yaml not created: {case_file}"
    import yaml
    case_yaml = yaml.safe_load(case_file.read_text(encoding="utf-8"))
    assert case_yaml["case_id"] == _apitest_payload().id
    assert case_yaml["case_type"] == "api"
    assert case_yaml["case_priority"] == "P0"
    assert case_yaml["case_title"] == "登录-正常"
    assert case_yaml["case_precondition"] == "未登录态"
    # 关键：apitest 输出结构化的 request（不是 steps 列表）
    req = case_yaml["case_content"]["request"]
    assert req["url"] == "http://example.com/api/login"
    assert req["method"] == "POST"
    # headers: 列表 of {name, value, desc}
    assert req["headers"][0]["name"] == "Authorization"
    assert req["headers"][0]["value"] == "Bearer {{token}}"
    # bodyParams: 列表 of {name, value, desc}
    body_kv = {p["name"]: p["value"] for p in req["bodyParams"]}
    assert body_kv["phone"] == "13800000000"
    # expected: 平铺字符串列表
    assert "返回 200" in case_yaml["case_content"]["expected"]
    # urlParams 为空 → 输出 []
    assert req["urlParams"] == []

    # _index.yaml
    idx_file = ws / "AI-自动化测试用例" / "api" / "_index.yaml"
    assert idx_file.exists(), f"index yaml not created: {idx_file}"
    idx = yaml.safe_load(idx_file.read_text(encoding="utf-8"))
    assert isinstance(idx, dict)
    assert _apitest_payload().id in idx
    entry = idx[_apitest_payload().id]
    assert entry["case_id"] == _apitest_payload().id
    assert entry["case_title"] == "登录-正常"
    assert entry["case_path"] == f"登录/{_apitest_payload().id}.yaml"
    assert entry["case_type"] == "api"
    assert entry["case_priority"] == "P0"


def test_uitest_sync_to_app_when_platform_安卓(client, auth_header, tmp_path, monkeypatch):
    """uitest + 平台=安卓 → app/<模块>/<id>.yaml"""
    p = _make_project(client, auth_header, tmp_path, monkeypatch)
    ws = Path(p["workspacePath"])
    cid = "0cee1fd43e964f68a87661729193dfa2"
    r = _sync(client, auth_header, p["id"], "uitest", "首页",
              _uitest_payload(cid, platform="安卓"))
    assert r.status_code == 200
    body = r.json()
    assert body["ok"] is True
    assert body["data"]["target_type"] == "app"
    case_file = ws / "AI-自动化测试用例" / "app" / "首页" / f"{cid}.yaml"
    assert case_file.exists()


def test_uitest_sync_to_web_when_platform_浏览器(client, auth_header, tmp_path, monkeypatch):
    """uitest + 平台=浏览器 → web/<模块>/<id>.yaml"""
    p = _make_project(client, auth_header, tmp_path, monkeypatch)
    ws = Path(p["workspacePath"])
    cid = "244d5b6d8bc64535b9ef1ec72974e88c"
    r = _sync(client, auth_header, p["id"], "uitest", "登录",
              _uitest_payload(cid, platform="浏览器"))
    assert r.status_code == 200
    body = r.json()
    assert body["data"]["target_type"] == "web"
    case_file = ws / "AI-自动化测试用例" / "web" / "登录" / f"{cid}.yaml"
    assert case_file.exists()


def test_uitest_sync_to_ui_when_no_platform(client, auth_header, tmp_path, monkeypatch):
    """uitest + 无 平台 → ui/<模块>/<id>.yaml"""
    p = _make_project(client, auth_header, tmp_path, monkeypatch)
    ws = Path(p["workspacePath"])
    cid = "9ee3cc7d1d1f4c36849e12221a02dba3"
    r = _sync(client, auth_header, p["id"], "uitest", "个人中心",
              _uitest_payload(cid, platform=None))
    assert r.status_code == 200
    body = r.json()
    assert body["data"]["target_type"] == "ui"
    case_file = ws / "AI-自动化测试用例" / "ui" / "个人中心" / f"{cid}.yaml"
    assert case_file.exists()


def test_sync_overwrites_existing_entry(client, auth_header, tmp_path, monkeypatch):
    """再次同步同一 case_id → updated=True，原 case_path 不变、覆盖更新"""
    p = _make_project(client, auth_header, tmp_path, monkeypatch)
    cid = "a1b2c3d4e5f60718293a4b5c6d7e8f90"

    # 第一次
    r1 = _sync(client, auth_header, p["id"], "apitest", "登录", _apitest_payload(cid))
    assert r1.json()["ok"] is True
    assert r1.json()["data"]["updated"] is False

    # 第二次（同一 case_id）
    r2 = _sync(client, auth_header, p["id"], "apitest", "登录", _apitest_payload(cid))
    assert r2.json()["ok"] is True
    assert r2.json()["data"]["updated"] is True

    # index 不重复追加
    import yaml
    ws_path = Path(p["workspacePath"])
    idx = yaml.safe_load((ws_path / "AI-自动化测试用例" / "api" / "_index.yaml").read_text(encoding="utf-8"))
    assert len(idx) == 1, f"index 应只有 1 条，实际 {len(idx)}: {list(idx.keys())}"


def test_invalid_case_id_rejected(client, auth_header, tmp_path, monkeypatch):
    """非法的 case_id（过短 / 含特殊字符）必须被拒绝"""
    p = _make_project(client, auth_header, tmp_path, monkeypatch)
    for bad in ["", "short", "x" * 200, "with/slash", "has space", "中文编号"]:
        r = _sync(client, auth_header, p["id"], "apitest", "登录",
                  _apitest_payload(bad))
        assert r.json()["ok"] is False, f"应拒绝 id={bad!r}"


def test_various_case_id_lengths_accepted(client, auth_header, tmp_path, monkeypatch):
    """不同长度的合法 id 都能同步成功（兼容 32 hex / UUID / 短 id）"""
    p = _make_project(client, auth_header, tmp_path, monkeypatch)
    for ok_id in [
        "a" * 32,                            # 32 hex
        "eeff002bcd456789abcdef012345",       # 28 字符短 id（用户提供的真实数据）
        "abcdef0123456789abcdef0123456789",  # 32 全小写
        "ABC123_-def456_-GHI789_-JKL0123456", # 32 含大小写/下划线/连字符
    ]:
        r = _sync(client, auth_header, p["id"], "apitest", "登录",
                  _apitest_payload(ok_id))
        assert r.json()["ok"] is True, f"应接受 id={ok_id!r}: {r.json()['message']}"


def test_invalid_module_name_rejected(client, auth_header, tmp_path, monkeypatch):
    """moduleName 含路径分隔符必须被拒绝"""
    p = _make_project(client, auth_header, tmp_path, monkeypatch)
    for bad in ["..", "../escape", "a/b", "a\\b"]:
        r = _sync(client, auth_header, p["id"], "apitest", bad, _apitest_payload())
        assert r.json()["ok"] is False, f"应拒绝 moduleName={bad!r}"


def test_unauth_blocked(client, tmp_path, monkeypatch):
    """未登录必须 401"""
    from app.config import settings
    fake_root = tmp_path / "u"
    fake_root.mkdir()
    monkeypatch.setattr(settings, "WORKSPACE_ROOT", str(fake_root))
    r = client.post("/api/manual-testcases/sync", json={
        "projectId": "anything",
        "sourceType": "apitest",
        "moduleName": "登录",
        "case": {"id": "a" * 32, "title": "t"},
    })
    assert r.status_code == 401


# ============================================================
# service 单元测试
# ============================================================

def test_determine_target_type():
    """determine_target_type 各分支"""
    info = {"rows": [["平台", "安卓"]]}
    assert service.determine_target_type("apitest", {}) == "api"
    assert service.determine_target_type("uitest", info) == "app"

    info_web = {"rows": [["平台", "浏览器"]]}
    assert service.determine_target_type("uitest", info_web) == "web"

    info_empty = {"rows": []}
    assert service.determine_target_type("uitest", info_empty) == "ui"

    info_other = {"rows": [["平台", "iOS"]]}
    assert service.determine_target_type("uitest", info_other) == "ui"