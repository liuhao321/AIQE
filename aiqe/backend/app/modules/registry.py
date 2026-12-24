from fastapi import APIRouter
import importlib

_MODULES = ['auth','dashboard_stats','project','user','workspace','environment','env_var','function','automation_flow','automation_plan','automation_report','testcase','model_center','prompt_center','skill_center','mcp_center','agent_center','agent_sessions','record_center','knowledge','manual_testcase_sync','proxy','requirement']

def _load():
    routers=[]
    for name in _MODULES:
        try:
            mod=importlib.import_module(f'app.modules.{name}.router')
            router=getattr(mod,'router',None)
            if router is not None: routers.append(router)
        except Exception:
            continue
    return routers

def build_api_router():
    api=APIRouter(prefix='/api')
    for router in _load(): api.include_router(router)
    # Requirement assets are kept as separate routers because they expose
    # directory, AI-design and review endpoints alongside CRUD.
    for module_name in ('requirement.tree', 'requirement.design', 'requirement.review', 'case_center.tree'):
        try:
            mod = importlib.import_module(f'app.modules.{module_name}')
            router = getattr(mod, 'router', None)
            if router is not None:
                api.include_router(router)
        except Exception:
            continue
    return api
