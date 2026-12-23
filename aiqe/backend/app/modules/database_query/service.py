"""项目环境只读查询。客户端提供结构化条件，预览和执行共用同一构造器。"""
import json
import time
from contextlib import contextmanager
from datetime import date, time as daytime

from sqlalchemy import URL, and_, column, create_engine, inspect, or_, select, table
from sqlalchemy.dialects import mysql, postgresql
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.pool import NullPool

from app.core.exceptions import BizException
from app.modules.env_var import service as variables
from app.modules.environment import service as environments
from .schemas import QuerySpec


def _options(ws, env, driver):
    if not any(e["key"] == env and e["enabled"] for e in environments.list_environments(ws)):
        raise BizException("请选择当前项目中已启用的环境")
    values = {item["key"]: item["value"] for item in variables.list_env_vars(ws, env)}
    prefix = "PG" if driver == "postgresql" else "DB"
    keys = {"host": ["HOST"], "port": ["PORT"], "database": ["NAME", "DB"],
            "username": ["USERNAME", "USER"], "password": ["PASSWORD"]}
    if driver == "mysql":
        keys["username"] = ["USER", "USERNAME"]
    options, missing = {}, []
    for name, suffixes in keys.items():
        candidates = [f"{prefix}_{s}" for s in suffixes]
        value = next((values[k] for k in candidates if values.get(k)), "")
        if not value:
            missing.append(candidates[0])
        options[name] = value
    return options, missing


def config_status(ws, env, driver):
    _, missing = _options(ws, env, driver)
    return {"missing": missing}


@contextmanager
def connection(ws, env, driver):
    opts, missing = _options(ws, env, driver)
    if missing:
        raise BizException("请先补齐环境变量 " + "、".join(missing))
    engine = None
    try:
        opts["port"] = int(opts["port"])
        if not 1 <= opts["port"] <= 65535:
            raise ValueError()
        pg = driver == "postgresql"
        url = URL.create("postgresql+psycopg2" if pg else "mysql+pymysql", **opts)
        args = ({"connect_timeout": 5, "options": "-c statement_timeout=10000 -c default_transaction_read_only=on"}
                if pg else {"connect_timeout": 5, "read_timeout": 12, "write_timeout": 5})
        engine = create_engine(url, poolclass=NullPool, connect_args=args, hide_parameters=True)
        with engine.connect() as conn:
            if pg:
                conn.exec_driver_sql("SET TRANSACTION READ ONLY")
            else:
                conn.exec_driver_sql("START TRANSACTION READ ONLY")
            try:
                yield conn
            finally:
                conn.rollback()
    except ImportError as exc:
        raise BizException("服务端尚未安装对应数据库驱动") from exc
    except (SQLAlchemyError, ValueError, OSError) as exc:
        raise BizException("连接或查询失败，请检查环境变量、网络、读取权限和筛选值类型") from exc
    finally:
        if engine is not None:
            engine.dispose()


def catalog(conn, name):
    inspector = inspect(conn)
    tables = sorted(inspector.get_table_names())
    if not name:
        return {"tables": tables}
    if name not in tables:
        raise BizException("请选择当前数据库中的表")
    pk = inspector.get_pk_constraint(name).get("constrained_columns") or []
    return {"fields": [{"name": c["name"], "type": str(c["type"]), "primary": c["name"] in pk}
                       for c in inspector.get_columns(name)]}


def _statement(spec: QuerySpec):
    if len(set(spec.columns)) != len(spec.columns):
        raise BizException("查询字段重复")
    names = set(spec.columns) | {c.field for c in spec.filters}
    if spec.order:
        names.add(spec.order)
    source = table(spec.table, *(column(n) for n in names))
    stmt = select(*(source.c[n] for n in spec.columns))
    conditions = []
    for clause in spec.filters:
        field, value = source.c[clause.field], clause.value
        expr = {"eq": field.__eq__, "ne": field.__ne__, "lt": field.__lt__, "le": field.__le__,
                "gt": field.__gt__, "ge": field.__ge__, "contains": lambda v: field.contains(v, autoescape=True),
                "null": lambda _: field.is_(None), "notNull": lambda _: field.is_not(None)}
        conditions.append(expr[clause.op](value))
    if conditions:
        stmt = stmt.where((and_ if spec.join == "AND" else or_)(*conditions))
    if spec.order:
        sort = source.c[spec.order]
        stmt = stmt.order_by(sort.desc() if spec.direction == "DESC" else sort.asc())
    return stmt.limit(spec.size + 1).offset((spec.page - 1) * spec.size)


def preview(spec, driver):
    dialect = (postgresql if driver == "postgresql" else mysql).dialect(paramstyle="named")
    stmt = _statement(spec)
    bound = stmt.compile(dialect=dialect)
    sql = stmt.compile(dialect=dialect, compile_kwargs={"literal_binds": True})
    return {"sql": str(sql) + ";", "template": str(bound) + ";", "parameters": bound.params}


def _cell(value):
    if value is None or isinstance(value, (bool, float)):
        return value
    if isinstance(value, (bytes, bytearray, memoryview)):
        return f"[二进制 {len(value)} 字节]"
    if isinstance(value, (date, daytime)):
        return value.isoformat()
    if isinstance(value, (dict, list)):
        value = json.dumps(value, ensure_ascii=False, default=str)
    if isinstance(value, int) and abs(value) < 2**53:
        return value
    text = str(value)
    return text if len(text) <= 4096 else text[:4096] + "…"


def _display(column, value):
    import re
    if value is not None and re.search(
        r"password|passwd|pwd|secret|token|private_?key|api_?key|cookie|authorization|phone|mobile|email|id_card|密码|密钥|手机号|身份证",
        column, re.I
    ):
        return "••••••"
    return _cell(value)


def query(conn, spec, driver):
    start = time.monotonic()
    names = {f["name"] for f in catalog(conn, spec.table)["fields"]}
    requested = set(spec.columns) | {c.field for c in spec.filters}
    if spec.order:
        requested.add(spec.order)
    if not requested.issubset(names):
        raise BizException("查询字段已变化，请重新加载表结构")
    rows = conn.execute(_statement(spec)).fetchmany(spec.size + 1)
    return {**preview(spec, driver), "columns": spec.columns, "hasMore": len(rows) > spec.size,
            "rows": [[_display(k,v) for k,v in zip(spec.columns,r)] for r in rows[:spec.size]],
            "elapsedMs": round((time.monotonic() - start) * 1000)}

