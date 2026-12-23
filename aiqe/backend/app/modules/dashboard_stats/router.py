"""dashboard_stats 模块路由：/api/dashboard-stats/*

- GET /dashboard-stats/{project_id}    获取当前项目的全局统计 + 图表数据

约定：所有数据均从项目工作空间目录树下扫描派生，不写库。
"""
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.common.response import ok
from app.core.deps import get_current_user
from app.db.session import get_db
from app.modules.dashboard_stats import service
from app.modules.project import service as project_service

router = APIRouter(prefix="/dashboard-stats", tags=["dashboard_stats"])


@router.get("/{project_id}")
def get_dashboard_stats(
    project_id: str,
    db: Session = Depends(get_db),
    _user: dict = Depends(get_current_user),
):
    """获取项目的全局数据报表中心统计

    返回：
      {
        "manual": {
          "total": int,
          "fileCount": int,
          "byModule": [{"module": str, "count": int}, ...],
          "byPriority": [{"priority": "P0|P1|P2|其他", "count": int}, ...]
        },
        "automation": {
          "orchestrationFiles": int,    # AI-自动化测试编排/ 下 yaml 数
          "plans": int,                 # AI-自动化测试计划/ 下 plan-* 子目录数
          "executions": int,            # AI-自动化测试报告/ 下所有执行次数
          "cases": int,                 # 所有执行的累计用例数
          "passedCases": int,           # 所有执行通过的用例数
          "passRate": float,            # 整体通过率（0..1）
          "lastExecutions": [{          # 最近 10 次执行（按时间倒序→返回给前端重排）
              "planId": str,
              "planName": str,
              "execId": str,            # YYYYMMDD-HHMMSS
              "execTime": str,          # YYYY-MM-DD HH:MM:SS
              "total": int,
              "passed": int,
              "failed": int,
              "passRate": float
          }, ...]
        }
      }
    """
    p = project_service.get_project(db, project_id)
    workspace_path = (p.get("workspace_path") or "").strip()
    stats = service.collect_stats(workspace_path)
    return ok(stats)