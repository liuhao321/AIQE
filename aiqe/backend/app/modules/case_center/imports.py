"""手工用例导入模板与解析。"""
import io
import re
import uuid

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font

from app.core.exceptions import BizException

COLUMNS = ("用例标题", "前置条件", "测试步骤", "预期结果", "优先级", "所属用例目录", "关联需求")
PRIORITIES = ("P0", "P1", "P2", "P3")
MAX_ROWS = 200
MB = 1024 * 1024


def _text(value):
    return "" if value is None else str(value).strip()


def _lines(value):
    return [re.sub(r"^\s*\d+\s*[.、)]\s*", "", part).strip() for part in re.split(r"\r?\n", _text(value))]


def template():
    book = Workbook()
    sheet = book.active
    sheet.title = "用例"
    sheet.append(list(COLUMNS))
    for index, width in enumerate((32, 30, 44, 44, 10, 26, 22), start=1):
        sheet.column_dimensions[chr(64 + index)].width = width
    for cell in sheet[1]:
        cell.font = Font(bold=True)
        cell.alignment = Alignment(vertical="center")
    sheet.freeze_panes = "A2"
    guide = book.create_sheet("填写说明")
    guide.append(["列名", "填写说明"])
    guide.append(["用例标题", "必填，1–180 字"])
    guide.append(["前置条件", "可选"])
    guide.append(["测试步骤", "必填，每行一个操作步骤（带编号导入时会自动去掉编号）"])
    guide.append(["预期结果", "必填，每行一个预期结果，与测试步骤逐行一一对应"])
    guide.append(["优先级", "P0 / P1 / P2 / P3，不填默认 P1"])
    guide.append(["所属用例目录", "可选，用 / 分隔的菜单/模块/功能，如 订单/订单列表；目录不存在时自动创建"])
    guide.append(["关联需求", "可选，填需求编号（REQ-xxx）或需求标题"])
    guide.append(["提示", "请保留第 1 行表头；一次最多导入 200 条用例。"])
    guide.column_dimensions["A"].width = 16
    guide.column_dimensions["B"].width = 84
    out = io.BytesIO()
    book.save(out)
    return out.getvalue()


def spreadsheet(sheet):
    raw = sheet.file.read() if hasattr(sheet, "file") else b""
    if not raw:
        raise BizException("请选择用例 Excel 文件")
    if len(raw) > 10 * MB:
        raise BizException("用例 Excel 不能超过 10 MB")
    try:
        book = load_workbook(io.BytesIO(raw), read_only=True, data_only=True)
    except Exception as exc:
        raise BizException("无法读取 Excel，请使用平台提供的模板") from exc
    try:
        rows = book.active.iter_rows(values_only=True)
        header = next(rows, None)
        if not header:
            raise BizException("模板为空，请填写用例后再导入")
        names = [_text(cell) for cell in header]
        index = {col: names.index(col) for col in COLUMNS if col in names}
        missing = [col for col in ("用例标题", "测试步骤", "预期结果") if col not in index]
        if missing:
            raise BizException("模板表头缺少列：" + "、".join(missing))
        result = []
        for number, row in enumerate(rows, start=2):
            cells = list(row or [])
            if not any(_text(cell) for cell in cells):
                continue

            def cell(col):
                pos = index.get(col)
                return _text(cells[pos]) if pos is not None and pos < len(cells) else ""

            title = cell("用例标题")
            if not title:
                raise BizException(f"第 {number} 行缺少用例标题")
            if len(title) > 180:
                raise BizException(f"第 {number} 行用例标题超过 180 字")
            steps = [line for line in _lines(cell("测试步骤")) if line]
            expected = _lines(cell("预期结果"))
            while expected and not expected[-1]:
                expected.pop()
            if not steps:
                raise BizException(f"第 {number} 行缺少测试步骤")
            if not any(expected):
                raise BizException(f"第 {number} 行缺少预期结果")
            priority = (cell("优先级") or "P1").upper()
            if priority not in PRIORITIES:
                raise BizException(f"第 {number} 行优先级只能是 P0–P3")
            result.append((number, {
                "title": title, "precondition": cell("前置条件"),
                "steps": "\n".join(steps), "expected": "\n".join(expected),
                "priority": priority, "dir": cell("所属用例目录"), "requirement": cell("关联需求"),
            }))
            if len(result) > MAX_ROWS:
                raise BizException("一次最多导入 200 条用例")
        if not result:
            raise BizException("模板里没有可导入的用例，请填写后再试")
        return result
    finally:
        book.close()


def ensure_dir(nodes, text):
    """按「菜单/模块/功能」查找或自动创建用例目录，返回节点 id；为空返回空串。"""
    parts = [part.strip() for part in re.split(r"[/／>＞]", text or "") if part.strip()]
    if not parts:
        return ""
    if len(parts) > 3:
        raise BizException("用例目录最多三级（菜单 / 模块 / 功能）")
    parent = ""
    for name in parts:
        found = next((n for n in nodes if (n.get("parentId") or "") == parent and n["name"] == name), None)
        if not found:
            found = {"id": uuid.uuid4().hex[:12], "parentId": parent, "name": name}
            nodes.append(found)
        parent = found["id"]
    return parent
