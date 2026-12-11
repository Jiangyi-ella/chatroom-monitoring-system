# file: chatroom/main.py

from backend.app import app, run


@app.get("/healthz")
async def healthz():
    return {"status": "ok"}


if __name__ == "__main__":
    run()