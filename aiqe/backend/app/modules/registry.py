"""模块注册中心：聚合所有模块的 router

新模块 = 新建目录 + 在 MODULES 加一行
"""
from fastapi import APIRouter

from app.modules.auth.router import router as auth_router
from app.modules.chat.router import router as chat_router
from app.modules.dashboard_stats.router import router as dashboard_stats_router
from app.modules.project.router import router as project_router
from app.modules.user.router import router as user_router
from app.modules.workspace.router import router as workspace_router
from app.modules.environment.router import router as environment_router
from app.modules.env_var.router import router as env_var_router
from app.modules.function.router import router as function_router
from app.modules.proxy.router import router as proxy_router
from app.modules.automation_flow.router import router as automation_flow_router
from app.modules.automation_plan.router import router as automation_plan_router
from app.modules.automation_report.router import router as automation_report_router
from app.modules.testcase.router import router as testcase_router
from app.modules.manual_testcase_sync.router import router as manual_testcase_sync_router
from app.modules.model_center.router import router as model_center_router
from app.modules.prompt_center.router import router as prompt_center_router
from app.modules.skill_center.router import router as skill_center_router
from app.modules.mcp_center.router import router as mcp_center_router
from app.modules.agent_center.router import router as agent_center_router
from app.modules.agent_sessions.router import router as agent_sessions_router
from app.modules.record_center.router import router as record_center_router
from app.modules.knowledge.router import router as knowledge_router

# 在这里注册所有模块
MODULES = [
    {"name": "auth", "router": auth_router},
    {"name": "chat", "router": chat_router},
    {"name": "user", "router": user_router},
    {"name": "project", "router": project_router},
    {"name": "workspace", "router": workspace_router},
    {"name": "environment", "router": environment_router},
    {"name": "env_var", "router": env_var_router},
    {"name": "function", "router": function_router},
    {"name": "proxy", "router": proxy_router},
    {"name": "automation_flow", "router": automation_flow_router},
    {"name": "automation_plan", "router": automation_plan_router},
    {"name": "automation_report", "router": automation_report_router},
    {"name": "testcase", "router": testcase_router},
    {"name": "manual_testcase_sync", "router": manual_testcase_sync_router},
    {"name": "dashboard_stats", "router": dashboard_stats_router},
    {"name": "model_center", "router": model_center_router},
    {"name": "prompt_center", "router": prompt_center_router},
    {"name": "skill_center", "router": skill_center_router},
    {"name": "mcp_center", "router": mcp_center_router},
    {"name": "agent_center", "router": agent_center_router},
    {"name": "agent_sessions", "router": agent_sessions_router},
    {"name": "record_center", "router": record_center_router},
    {"name": "knowledge", "router": knowledge_router},
]


def build_api_router() -> APIRouter:
    """聚合所有模块的 router 到一个 /api 前缀下"""
    api = APIRouter(prefix="/api")
    for m in MODULES:
        api.include_router(m["router"])
    return api
