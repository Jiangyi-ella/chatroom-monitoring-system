# 模拟聊天室（chatroom）

一间能自己开房、自己发消息的演示聊天室，用来验证「先审后发」这条链路：消息先送给监控后端审核，拿到结论后才决定出现在房间里、打警告标记，还是直接拦掉。

前端是原生 JS 单页（`frontend/`），不需要 Node 构建；后端是 FastAPI + WebSocket，单进程跑。

## 目录

```
src/chatroom/
├── main.py              # 启动入口
├── backend/
│   ├── app.py           # 路由：页面、房间快照、WebSocket、封禁台账
│   ├── services.py      # 先审后发的编排与消息广播
│   ├── database.py      # 聊天室库连接
│   ├── models.py        # users / messages 两张表
│   └── schemas.py       # 请求与广播消息结构
└── frontend/            # index.html / app.js / styles.css
```

## 接口

| 入口 | 用途 |
| --- | --- |
| `GET /` | 聊天室页面 |
| `GET /api/rooms/{room}/snapshot?limit=50` | 进房时补最近消息 |
| `WS /ws/chat?room=&username=` | 收发消息与广播；图片 / 语音也走这条连接（`content_base64` + `file_name`） |
| `GET /api/admin/banned-users` | 封禁台账 |

## 先审后发怎么走

| 审核结论 | 聊天室里的行为 |
| --- | --- |
| `pass` | 直接入库并广播 |
| `review`（中风险） | 入库并广播，消息带警告标记，提示剩余次数 |
| `block`（高风险） | 静默拦截，消息不入库，只回一条系统提示 |

文本消息先送文本服务；图片与语音先落临时文件再送审，判为高风险时不入库。

## 封禁规则

违规次数记在聊天室库的 `users` 表上：`high_risk_count > 5` 或 `medium_risk_count >= 10` 时置 `is_banned` 并写 `banned_at`，同时向房间广播一条系统事件、把该用户踢下线；台账页读 `GET /api/admin/banned-users`。

## 跑起来

```bash
pip install -r ../../requirements.txt     # 依赖统一在仓库根
cd src/chatroom
uvicorn main:app --port <聊天室端口>
```

| 变量 | 默认 | 说明 |
| --- | --- | --- |
| `MONITOR_SYSTEM_API_BASE` | `http://127.0.0.1:8000` | 审核请求发给谁 |
| `CHATROOM_HOST` / `CHATROOM_PORT` | `127.0.0.1` / `8001` | 仅 `python main.py` 直接启动时生效 |

聊天室库与上传目录按 `src/chatroom/data/` 固定（`data/chatroom.db`、`data/uploads/`），代码里没有开放这类环境变量；`CHATROOM_DB_PATH` / `CHATROOM_UPLOAD_DIR` 是给 `src/pipelines` 旁路采集用的。

库里的两张表：`users`（`id` / `username` / `high_risk_count` / `medium_risk_count` / `is_banned` / `banned_at` / `created_at` / `last_seen_at`）与 `messages`（`id` / `room_name` / `username` / `message_type` / `text_content` / `file_name` / `mime_type` / `file_path` / `created_at`）。
