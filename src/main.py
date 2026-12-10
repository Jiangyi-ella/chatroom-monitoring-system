import os
os.environ.setdefault("TEXT_MODEL_SERVICE_URL", "http://127.0.0.1:8091")

"""FastAPI application entrypoint for monitor system backend."""

import os
import sys
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles

from app.api.routes import router
from app.database import Base, engine
from app.api import routes as routes_module


def resource_path(relative_path):
    """按仓库根定位资源；PyInstaller 打包后走 _MEIPASS。"""
    try:
        base_path = sys._MEIPASS
    except Exception:
        base_path = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # src -> 仓库根
    return os.path.join(base_path, relative_path)


FRONTEND_DIR = resource_path("src/frontend")
_models_loaded = False


@asynccontextmanager
async def lifespan(_: FastAPI):
    global _models_loaded
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    print("🖼️ 预加载图像模型...")
    from app.services.my_image_audit import get_engine
    _image_engine = get_engine()
    print("✅ 图像模型加载完成")

    print("🎤 预加载 Whisper 模型...")
    import whisper
    _whisper_model = whisper.load_model("base", device="cpu", download_root=resource_path("whisper_cache"))
    print("✅ Whisper 模型加载完成")

    _models_loaded = True
    print("✅ 所有模型加载完成")
    yield


app = FastAPI(title="Monitor System API", version="1.0.0", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_credentials=True, allow_methods=["*"], allow_headers=["*"])
app.include_router(router)
app.mount("/app", StaticFiles(directory=FRONTEND_DIR, html=True), name="frontend")


@app.get("/", include_in_schema=False)
async def root():
    return RedirectResponse(url="/app/")


@app.get("/healthz")
async def healthz():
    return {"status": "ok", "models_loaded": _models_loaded}


if __name__ == "__main__":
    import uvicorn
    import webbrowser
    import threading
    import time

    def open_browser_when_ready():
        time.sleep(3)
        import requests
        for _ in range(30):
            try:
                r = requests.get("http://127.0.0.1:8000/healthz", timeout=2)
                if r.json().get("models_loaded"):
                    print("🌐 模型就绪，打开浏览器...")
                    webbrowser.open("http://127.0.0.1:8000")
                    return
            except:
                pass
            time.sleep(2)
        webbrowser.open("http://127.0.0.1:8000")

    threading.Thread(target=open_browser_when_ready, daemon=True).start()
    uvicorn.run(app, host="127.0.0.1", port=8000, log_level="info")