"""自定义 Swagger UI 页面（使用本地静态资源，不依赖 CDN）

解决：CDN（cdn.jsdelivr.net）被网络环境拦截导致 SwaggerUIBundle is not defined
"""
import mimetypes
from pathlib import Path
from fastapi import FastAPI, Response
from fastapi.openapi.docs import get_swagger_ui_html, get_redoc_html

# swagger-ui-bundle 包内的静态资源目录
SWAGGER_VENDOR = Path(__file__).resolve().parent.parent.parent / "swagger_vendor"


def setup_local_swagger(app: FastAPI) -> None:
    """挂载本地 Swagger UI 资源 + 替换 /docs、/redoc 的 CDN URL"""
    # 模块加载时就复制资源
    setup_swagger_assets()

    if not SWAGGER_VENDOR.exists():
        raise RuntimeError(f"Swagger vendor dir missing: {SWAGGER_VENDOR}")

    # 直接用 route 而非 mount（避免与 error_handler 冲突）
    @app.get("/static/swagger/{file_name:path}", include_in_schema=False)
    def serve_swagger_asset(file_name: str):
        # 防止路径穿越
        if ".." in file_name or file_name.startswith("/"):
            return Response(status_code=400)
        file_path = SWAGGER_VENDOR / file_name
        if not file_path.is_file():
            return Response(status_code=404)
        mime, _ = mimetypes.guess_type(str(file_path))
        if not mime:
            mime = "application/octet-stream"
        return Response(content=file_path.read_bytes(), media_type=mime)

    # 替换默认 docs_url 的 CDN 链接
    @app.get("/docs", include_in_schema=False)
    async def custom_swagger_ui():
        return get_swagger_ui_html(
            openapi_url=app.openapi_url,
            title=app.title + " - Swagger UI",
            swagger_js_url="/static/swagger/swagger-ui-bundle.js",
            swagger_css_url="/static/swagger/swagger-ui.css",
            swagger_favicon_url="/static/swagger/favicon-32x32.png",
        )

    @app.get("/redoc", include_in_schema=False)
    async def custom_redoc():
        return get_redoc_html(
            openapi_url=app.openapi_url,
            title=app.title + " - ReDoc",
            redoc_js_url="/static/swagger/swagger-ui-bundle.js",  # redoc fallback
            redoc_favicon_url="/static/swagger/favicon-32x32.png",
        )


def setup_swagger_assets() -> None:
    """从 swagger-ui-bundle 包复制静态资源到项目 swagger_vendor/ 目录"""
    import shutil
    import swagger_ui_bundle

    src = Path(swagger_ui_bundle.__file__).parent / "vendor" / "swagger-ui-4.15.5"
    if not src.exists():
        # 兜底：找任何 swagger-ui-* 子目录
        vendor = Path(swagger_ui_bundle.__file__).parent / "vendor"
        if vendor.exists():
            for d in vendor.iterdir():
                if d.is_dir() and d.name.startswith("swagger-ui-"):
                    src = d
                    break

    if not src.exists():
        raise RuntimeError(f"Cannot find swagger-ui assets in {src}")

    SWAGGER_VENDOR.mkdir(parents=True, exist_ok=True)
    copied, skipped, failed = 0, 0, 0
    for f in src.iterdir():
        if not f.is_file():
            continue
        dst = SWAGGER_VENDOR / f.name
        # 目标文件已存在且大小一致则跳过，避免热重载时重复复制导致文件占用冲突
        if dst.is_file() and dst.stat().st_size == f.stat().st_size:
            skipped += 1
            continue
        try:
            shutil.copy2(f, dst)
            copied += 1
        except OSError as e:
            # 目标文件被占用（如旧进程/杀毒软件扫描）时不阻断应用启动
            failed += 1
            print(f"[docs] WARN: failed to copy {f.name}: {e}")
    print(f"[docs] swagger-ui assets: copied={copied}, skipped={skipped}, failed={failed}")
