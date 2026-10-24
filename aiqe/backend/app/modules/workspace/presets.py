"""预置工作空间目录模板

新建项目时会基于此列表初始化工作空间目录树。增删此处即可批量调整预置模板。

参考：Phase1/API项目-读书屋 的一级目录（取第一层目录名）
"""
PRESET_FOLDERS: list[str] = [
    "AI-信息采集",
    "AI-动态函数管理",
    "AI-接口管理",
    "AI-测试用例",
    "AI-环境变量",
    "AI-自动化测试报告",
    "AI-自动化测试用例",
    "AI-自动化测试编排",
    "AI-自动化测试计划",
]


def get_preset_folders() -> list[str]:
    """获取预置目录列表（便于将来扩展为从配置/DB 读取）"""
    return list(PRESET_FOLDERS)