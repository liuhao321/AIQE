"""testcase 模块的请求 / 响应模型"""
from pydantic import BaseModel, Field


class TestCaseTypeItem(BaseModel):
    """类型列表项（来自 AI-自动化测试用例/ 的子目录）"""
    name: str
    count: int = Field(0, description="该类型下 _index.yaml 中声明的用例数")


class TestCaseListItem(BaseModel):
    """用例列表项（来自 _index.yaml + 用例 yaml 的 case_title）"""
    case_id: str
    case_type: str
    case_title: str
    case_priority: str = "P2"
    case_path: str = Field(..., description="相对 type 目录的路径（在 _index.yaml 中声明）")


class TestCaseDetail(BaseModel):
    """单个用例的完整 yaml 内容（用于编辑器 TAB2 Yaml 面板）"""
    case_id: str
    case_type: str
    case_title: str
    case_priority: str = "P2"
    raw_yaml: str = Field(..., description="用例文件的原始 yaml 文本")
