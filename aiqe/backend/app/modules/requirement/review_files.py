"""需求评审的导入模板与附件校验。"""
import io
import re
import unicodedata
from pathlib import Path

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font
from PIL import Image

from app.core.exceptions import BizException

MB = 1024 * 1024
MAX_FILE = 4 * MB
MAX_BATCH = 20 * MB
MAX_ROWS = 100
COLUMNS = ("需求标题", "需求描述", "验收标准", "优先级", "需求文件名")
FILE_COLUMNS = ("需求文件名", "需求原型", "关联文件")
PRIORITIES = ("P0", "P1", "P2", "P3")
IMAGE_EXT = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp"}
DOC_EXT = {
    ".pdf": "application/pdf",
    ".txt": "text/plain",
    ".md": "text/markdown",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
}


def _text(value):
    if value is None:
        return ""
    return str(value).strip()


def _at(cells, index):
    return cells[index] if index is not None and index < len(cells) else None


def _clean_name(name):
    name = unicodedata.normalize("NFC", str(name or "")).replace("\\", "/").split("/")[-1].strip()
    name = re.sub(r'[\x00-\x1f<>:"|?*]', "", name).strip(". ")
    if name in ("", ".", ".."):
        return ""
    if len(name) > 180:
        name = Path(name).stem[:150] + Path(name).suffix[:20]
    return name


def template():
    book = Workbook()
    sheet = book.active
    sheet.title = "需求"
    sheet.append(list(COLUMNS))
    for index, width in enumerate((28, 60, 50, 12, 36), start=1):
        sheet.column_dimensions[chr(64 + index)].width = width
    for cell in sheet[1]:
        cell.font = Font(bold=True)
        cell.alignment = Alignment(vertical="center")
    sheet.freeze_panes = "A2"
    guide = book.create_sheet("填写说明")
    guide.append(["列名", "填写说明"])
    guide.append(["需求标题", "必填，1–160 字"])
    guide.append(["需求描述", "必填，说明使用者、场景、业务规则和期望结果"])
    guide.append(["验收标准", "可选，逐条描述操作和预期结果，最多 16000 字；发布后写入需求列表"])
    guide.append(["优先级", "P0 / P1 / P2 / P3，不填默认 P1"])
    guide.append(["需求文件名", "这条需求对应的原型图文件名，多张用分号分隔，如 登录页.png;列表页.png；导入时上传同名文件"])
    guide.append(["提示", "请保留第 1 行表头；一次最多导入 100 条需求。"])
    guide.column_dimensions["A"].width = 16
    guide.column_dimensions["B"].width = 80
    out = io.BytesIO()
    book.save(out)
    return out.getvalue()


def spreadsheet(sheet):
    """解析导入 Excel，返回 [(行号, 字段, 文件名列表)]。"""
    raw = sheet.file.read() if hasattr(sheet, "file") else b""
    if not raw:
        raise BizException("请选择需求 Excel 文件")
    if len(raw) > 10 * MB:
        raise BizException("需求 Excel 不能超过 10 MB")
    try:
        book = load_workbook(io.BytesIO(raw), read_only=True, data_only=True)
    except Exception as exc:
        raise BizException("无法读取 Excel，请使用平台提供的模板") from exc
    try:
        rows = book.active.iter_rows(values_only=True)
        header = next(rows, None)
        if not header:
            raise BizException("模板为空，请填写需求后再导入")
        names = [_text(cell) for cell in header]
        index = {col: names.index(col) for col in ("需求标题", "需求描述", "验收标准", "优先级") if col in names}
        if "需求标题" not in index or "需求描述" not in index:
            raise BizException("模板表头应包含 需求标题、需求描述、优先级、需求文件名（可加验收标准）")
        file_col = next((names.index(col) for col in FILE_COLUMNS if col in names), None)
        result = []
        for number, row in enumerate(rows, start=2):
            cells = list(row or [])
            if not any(_text(cell) for cell in cells):
                continue
            title = _text(_at(cells, index["需求标题"]))
            description = _text(_at(cells, index["需求描述"]))
            priority = (_text(_at(cells, index.get("优先级"))) or "P1").upper()
            acceptance = _text(_at(cells, index.get("验收标准")))
            if len(acceptance) > 16000:
                raise BizException(f"第 {number} 行验收标准超过 16000 字")
            if not title:
                raise BizException(f"第 {number} 行缺少需求标题")
            if not description:
                raise BizException(f"第 {number} 行缺少需求描述")
            if priority not in PRIORITIES:
                raise BizException(f"第 {number} 行优先级只能是 P0–P3")
            files = []
            if file_col is not None:
                text = _text(_at(cells, file_col))
                files = [Path(part.strip()).name for part in re.split(r"[;；]", text) if part.strip()]
            result.append((number, {"title": title, "description": description,
                                    "acceptance": acceptance, "priority": priority}, files))
            if len(result) > MAX_ROWS:
                raise BizException("一次最多导入 100 条需求")
        if not result:
            raise BizException("模板里没有可导入的需求，请填写后再试")
        return result
    finally:
        book.close()


def _magic_ok(raw, mime):
    if mime == "image/png":
        return raw.startswith(b"\x89PNG\r\n\x1a\n")
    if mime == "image/jpeg":
        return raw.startswith(b"\xff\xd8\xff")
    if mime == "image/webp":
        return raw[:4] == b"RIFF" and raw[8:12] == b"WEBP"
    if mime == "application/pdf":
        return raw.startswith(b"%PDF")
    if mime.endswith("document") or "openxmlformats" in mime:
        return raw[:2] == b"PK"
    return True


def verify_prototype(raw, mime):
    """原型图必须能真解码（只有文件头的坏图直接拒）。"""
    if mime not in IMAGE_EXT.values():
        raise BizException("原型图只支持 PNG、JPG、WebP")
    if len(raw) > MAX_FILE:
        raise BizException("单张原型图不能超过 4 MB")
    try:
        with Image.open(io.BytesIO(raw)) as image:
            image.verify()
        with Image.open(io.BytesIO(raw)) as image:
            image.load()
            width, height = image.size
    except Exception as exc:
        raise BizException("图片无法解码，请重新截图或压缩后上传") from exc
    if width < 1 or height < 1:
        raise BizException("图片尺寸无效")


def attachments(files, prototype=False):
    """校验本次上传的文件，返回 {文件名: (mime, bytes)}。"""
    result, total = {}, 0
    for upload in files:
        name = _clean_name(getattr(upload, "filename", ""))
        if not name:
            raise BizException("上传的文件缺少文件名")
        raw = upload.file.read()
        if not raw:
            raise BizException(f"{name} 是空文件")
        if len(raw) > MAX_FILE:
            raise BizException(f"{name} 超过 4 MB")
        total += len(raw)
        if total > MAX_BATCH:
            raise BizException("一次上传的文件合计不能超过 20 MB")
        if name in result:
            raise BizException(f"文件重名：{name}")
        suffix = Path(name).suffix.lower()
        if prototype:
            mime = IMAGE_EXT.get(suffix)
            if not mime:
                raise BizException(f"{name} 不是原型图，只支持 PNG、JPG、WebP")
            verify_prototype(raw, mime)
        else:
            mime = IMAGE_EXT.get(suffix) or DOC_EXT.get(suffix)
            if not mime:
                raise BizException(f"{name} 类型不支持，请上传图片或 PDF / TXT / MD / DOCX / XLSX")
            if not _magic_ok(raw, mime):
                raise BizException(f"{name} 内容与扩展名不一致，请重新导出后再上传")
        result[name] = (mime, raw)
    return result
