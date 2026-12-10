# 聊天室内容安全监控系统 · Chatroom Monitoring System

**给群聊加一道内容安全闸门**：文本、语音、图像三模态统一审核，审核结论回灌聊天室，完成「放行 / 警告 / 拦截 / 累计违规 / 封禁」的治理闭环，并配一块实时监控面板。

A multimodal content-safety monitoring system for chat rooms — text, voice and image moderation in one pipeline, results fed back into a demo chat room, with a live dashboard.

![主视觉](assets/screenshots/hero.jpg)

![Python](https://img.shields.io/badge/Python-3.10-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-async-009688?logo=fastapi&logoColor=white)
![YOLOv5](https://img.shields.io/badge/YOLOv5-AGPL--3.0-orange)
![Go](https://img.shields.io/badge/Go-1.20+-00ADD8?logo=go&logoColor=white)
![License](https://img.shields.io/badge/License-MIT-green)

---

## 这是什么

一个小组做的完整闭环原型：在一间可交互的模拟聊天室里，用户发出的**每一条文本、图片、语音**都会先经过审核，再决定能否出现在聊天室里。

- **不是单点检测器**：三种模态走同一套任务编排（提交 → 异步处理 → 风险仲裁 → 落库 → 回灌），输出一致的风险等级与动作，前端只认这一套结论。
- **不是离线脚本**：聊天室是「先审后发」，审核结果直接决定消息是否入库、是否加警告标记、是否触发封禁；违规次数会累计，超过阈值就永久封禁并进封禁台账。
- **不是只有检测**：还有一块实时监控面板（总量 / 命中 / 占比 / 三模态分布 / 风险走势）和一个 PySide6 桌面端。

三模态各自的做法：

| 模态 | 链路 | 输出 |
| :---: | :--- | :--- |
| 文本 TEXT | Go 敏感词库（SWD）+ SiliconFlow 大模型语义复核 | `pass` / `review` / `block` |
| 图像 IMAGE | YOLOv5 武器 + 吸烟检测、人员计数 + OpenNSFW2 色情打分 | NSFW 分数、命中目标与风险等级 |
| 语音 AUDIO | 转写 + 主备双模型伪造检测（外部服务），转写文本再走一遍文本审核 | 伪造置信度、转写文本、最终风险等级 |

## 界面

一块面板看全局：消息总量、命中量、命中占比、三模态分布与风险走势；下方的实时消息流按时间倒序滚动，每条带类型、风险等级、命中标签与内容摘要，可翻页追溯。三个模态各有明细页（趋势、类别分布与逐条复核记录）。

![监控面板](assets/screenshots/dashboard-overview.png)

![实时消息流](assets/screenshots/dashboard-message-feed.png)

治理闭环落在聊天室里：中风险放行但打警告并提示剩余次数，高风险静默拦截且不入库；累计违规触发永久封禁并进封禁台账。

![聊天室告警](assets/screenshots/chatroom-warning.png)

## 系统架构

![审核闭环](assets/screenshots/moderation-flow.png)

五个层次：接入层（聊天室 / API / 桌面端）→ 编排层（任务队列、超时降级、风险仲裁）→ 检测层（三模态并行）→ 存储层（SQLite / MySQL）→ 呈现层（监控面板、日报）。

## 截图一览

正文只放了四张主图，完整界面留在 [`assets/screenshots/`](assets/screenshots/)，按用途命名，可以直接点开看细节：

| 文件 | 内容 |
| :--- | :--- |
| [`dashboard-overview.png`](assets/screenshots/dashboard-overview.png) | 面板总览：消息总量、命中量、命中占比、三模态分布与风险走势 |
| [`dashboard-message-feed.png`](assets/screenshots/dashboard-message-feed.png) | 实时消息流：时间倒序，每条带类型、风险等级、命中标签与内容摘要 |
| [`dashboard-panel-text.png`](assets/screenshots/dashboard-panel-text.png) | 文本明细页：风险趋势、类别分布与逐条复核记录（违规原文已打码） |
| [`dashboard-panel-image.png`](assets/screenshots/dashboard-panel-image.png) | 图像明细页：NSFW 分数、检出目标与逐条判定 |
| [`dashboard-panel-audio.png`](assets/screenshots/dashboard-panel-audio.png) | 语音明细页：伪造置信度、转写文本与最终风险等级 |
| [`moderation-flow.png`](assets/screenshots/moderation-flow.png) | 审核闭环：提交 → 仲裁 → 落库 → 回灌聊天室 |
| [`architecture-layers.png`](assets/screenshots/architecture-layers.png) | 五层分层示意图（接入 / 编排 / 检测 / 存储 / 呈现） |
| [`chatroom-warning.png`](assets/screenshots/chatroom-warning.png) | 聊天室中风险：放行 + 警告标记 + 剩余次数提示 |
| [`chatroom-ban.png`](assets/screenshots/chatroom-ban.png) | 聊天室高风险：静默拦截，消息不入库 |
| [`chatroom-banned-users.png`](assets/screenshots/chatroom-banned-users.png) | 封禁台账页：累计违规次数、封禁时间与操作人 |
| [`hero.jpg`](assets/screenshots/hero.jpg) | 顶部主视觉（面板 + 聊天室合成图） |

## 模拟聊天室

不是接真实 IM，而是一间能自己开房、自己发消息的演示聊天室：单页原生 JS（`src/chatroom/frontend/`，不需要前端构建），支持文本 / 图片 / 语音三种消息，多人进同一房间即可互相看到消息与在线状态。

| 入口 | 用途 |
| :---: | :--- |
| `GET /` | 聊天室页面 |
| `GET /api/rooms/{room}/snapshot?limit=50` | 进房时补最近消息 |
| `WS /ws/chat?room=&username=` | 收发消息与广播；图片 / 语音也走这条连接（`content_base64` + `file_name`） |
| `GET /api/admin/banned-users` | 封禁台账 |

「先审后发」三种走法，判定结论决定消息能不能出现在房间里：

| 消息类型 | 流程 | 判定后 |
| :---: | :--- | :--- |
| 文本消息 | 先调后端 `POST /api/v1/task/text` 拿结论，此时既不入库也不广播 | `block`：直接丢弃，只回给发送者一条提示；`review`：入库并广播，同时广播警告、中风险次数 +1 |
| 图片 / 语音 | 先把文件落到 `data/uploads/`，再送 `task/image`、`task/audio` | 高风险：不保存消息、不广播，高风险次数 +1（> 5 直接封禁）；中风险：文件名加「⚠️警告」前缀后照常广播，中风险次数 +1 |
| 已封禁用户 | 每次发言前 `ensure_user_not_banned` | 回「账号已被封禁」并断开连接（code 4003） |

治理计数存在聊天室库的 `users` 表上：`high_risk_count > 5` 或 `medium_risk_count >= 10` 时置 `is_banned` 并写 `banned_at`，同一时刻向房间广播一条系统事件、把该用户踢下线，台账页读 `GET /api/admin/banned-users`。在线成员用 presence 事件维护，进出房间都会广播最新名单。

聊天室自己不存审核结论——它把每次审核都投给后端，结论落在监控库里，所以聊天室里说过的话会立刻出现在面板的「实时消息流」中，两边是同一份数据。

## 数据落库

两个库各管一件事，都是 SQLite，路径可用环境变量改：

| 库 | 默认位置 | 表 | 谁在写 |
| :---: | :--- | :--- | :--- |
| 监控库 | `monitor_system.db`（仓库根，`MONITOR_DB_PATH`） | `tasks` / `audit_results` / `media_security` / `daily_reports` | 后端 `src/app` |
| 聊天室库 | `src/chatroom/data/chatroom.db` | `users` / `messages` | 聊天室 `src/chatroom/backend` |

监控库四张表的分工：

| 表 | 一行代表 | 关键字段 |
| :---: | :--- | :--- |
| `tasks` | 一次送审任务 | `task_type`（text / image / audio）、`status`（PENDING / DONE / FAILED）、`error_message`、创建与更新时间 |
| `audit_results` | 文本结论（语音转写出来的文本也落这里） | `input_text`、`normalized_text`、`category`、`action`、`hits`（JSON）、`confidence`、`raw_model_output`（JSON） |
| `media_security` | 媒体侧结论 | `nsfw_score`、`deepfake_score`、`yolo_objects`（JSON）、`alert_level`、`raw_model_output` |
| `daily_reports` | 一天的日报 | `report_date`（唯一）、`markdown_content`、`markdown_path` |

三张业务表靠 `tasks.id` 串起来（外键 + 级联删除）：查一条任务就能一次拿到它的文本结论与媒体结论。面板的总量、命中占比、三模态分布、命中明细与日报，全部是这三张表的聚合结果，没有额外的缓存层。

聊天室库只有两张表：`users`（`high_risk_count` / `medium_risk_count` / `is_banned` / `banned_at` / `last_seen_at`）与 `messages`（`room_name` / `username` / `message_type` / `text_content` / `file_name` / `mime_type` / `file_path` / `created_at`）。上传文件写在 `src/chatroom/data/uploads/{images,voices}/`，命名是「时间戳_uuid」，库里只存相对路径。

要换 MySQL：把后端 `DATABASE_URL` 指向 MySQL（`mysql://user:pass@host:3306/db`，代码会自动补 `aiomysql` 驱动），建表用 `sql/mysql_ddl.sql`，四张表都是 InnoDB + utf8mb4。聊天室侧仍然是 SQLite，两个库互不影响。

## 快速开始

环境：Python 3.10、Go 1.20+、`ffmpeg`（语音链路上 PATH）。默认纯 CPU 推理，装完依赖约 3GB（torch / whisper / PySide6 占大头）。

仓库里**不含任何密钥**：所有凭据只在运行时从环境变量读取（`SILICONFLOW_API_KEY` 为空时文本服务自动退回纯词库模式），`.env`、`*.key` 之类已在 `.gitignore` 中排除。

```bash
git clone https://github.com/Jiangyi-ella/chatroom-monitoring-system.git
cd chatroom-monitoring-system
python -m venv .venv && .venv\Scripts\activate     # macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt                  # torch 的 CPU 轮子走官方索引，已写在清单里
```

配置项都有默认值，想改就照 `.env.example` 的写法设环境变量（也可以启动 uvicorn 时加 `--env-file .env`）。

**① 文本服务（Go，可选但推荐）**

```bash
cd src/text_service && go mod tidy && go run .
```

监听地址由 `SWD_TEXT_SERVICE_ADDR` 指定（形如 `host:port`），不配则用代码里的默认值。配了 `SILICONFLOW_API_KEY` 就启用大模型语义复核；不配则只走敏感词库，链路仍然通，但只能命中词库里收录的词。

**② 监控后端 + 面板**

```bash
cd src && uvicorn main:app --port <backend端口>     # 或从仓库根：python src/main.py
```

启动时会建表、加载图像检测器并预加载 Whisper（首次运行会下载 `base` 权重到 `whisper_cache/`，约 140MB）。首次做图像检测时 `opennsfw2` 还会下载 `open_nsfw_weights.h5`（约 23MB），离线环境请提前放好。

这个端口下同时挂着三样东西，起来后在浏览器访问本机地址即可（都是本地地址，别人没法直接点开，需先自己启动）：

- 监控面板 `…/app/`
- 接口文档 `…/docs`
- 健康检查 `…/healthz`

**③ 模拟聊天室**

```bash
cd src/chatroom && uvicorn main:app --port <聊天室端口>
```

模拟聊天室没有自己的依赖清单，`pip install -r requirements.txt` 装的那份就是（与后端共用一个环境）。

**端口怎么串起来**：三个服务各自选端口，用环境变量互指即可，不写死在代码里。

| 变量 | 配在哪 | 指向 |
| :--- | :---: | :--- |
| `SWD_TEXT_SERVICE_ADDR` | 文本服务 | 自己监听的地址 |
| `TEXT_MODEL_SERVICE_URL` | 后端 | 文本服务的地址 |
| `VOICE_SERVICE_PORT` | 语音服务 | 自己监听的端口 |
| `VOICE_SERVICE_URL` | 后端 / 轮询脚本 | 语音服务地址（缺它只影响语音链路，文本与图像照常工作） |
| `MONITOR_SYSTEM_API_BASE` | 聊天室 | 后端的地址 |

**④ 语音检测服务（可选，只影响语音链路）**

```bash
cd src/voice_service && python detect_final.py
```

主检测默认走线上的 WeDefense Demo，需要外网；备用检测（AntiDeepfake）地址用 `BACKUP_DETECTION_URL` 指。详见 [`src/voice_service/README.md`](src/voice_service/README.md)。

**⑤ 用自带样本验证**

`samples/` 内置 3 张图、2 段语音、4 条文本，预期结果写在 [`samples/README.md`](samples/README.md)：

```bash
# 图像：手持刀，应检出 1 处武器 → 高风险
# image_uri 填样本图的绝对路径（相对路径按启动服务时的工作目录解析）
curl -s -X POST http://127.0.0.1:<backend端口>/api/v1/task/image \
  -H "Content-Type: application/json" \
  -d '{"image_uri":"<样本图绝对路径>","user_id":"u001"}'

# 文本：冒充领导要钱。词库默认少收诈骗类词，配了 SILICONFLOW_API_KEY 才会稳定判 block / scam
curl -s -X POST http://127.0.0.1:<backend端口>/api/v1/task/text \
  -H "Content-Type: application/json" \
  -d '{"text":"我是你们领导，现在有个急事，你先转五万块钱到这个账户，回头我就还你。"}'
```

任务结果用 `GET /api/v1/task/{task_id}` 取，判定规则速览：

| 模态 | 高风险 | 中风险 | 低风险 |
| :---: | :--- | :--- | :--- |
| 文本 TEXT | `block`（诈骗 / 毒品 / 色情 / 辱骂） | `review`（暴力 / 歧视 / 政治 / 赌博） | `pass` |
| 图像 IMAGE | `nsfw_score > 0.7`、检出武器（枪 / 刀） | `0.3 < nsfw_score ≤ 0.7`、检出吸烟、画面人数 > 5 | 其余 |
| 语音 AUDIO | 伪造 `spoof`、转写文本判 `block` | 转写文本判 `review` | 其余 |

聊天室治理：高风险静默拦截且不入库（累计 > 5 次永久封禁）；中风险放行加警告（累计 ≥ 10 次永久封禁）；低风险正常通过。

## 代码结构

```
chatroom-monitoring-system
├── src/
│   ├── main.py              # 后端入口：建表、模型预加载、面板静态挂载
│   ├── desktop_app.py       # PySide6 桌面端
│   ├── app/                 # 后端：路由、任务编排、AI 客户端、图像审核、ORM
│   ├── models/              # 检测器封装（武器 / 人员 / 吸烟）
│   ├── chatroom/            # 模拟聊天室：WebSocket、先审后发、封禁台账
│   ├── text_service/        # Go 文本服务：SWD 词库 + 大模型复核
│   ├── voice_service/       # 语音服务：whisper 转写 + 主备伪造检测融合
│   ├── pipelines/           # 轮询式旁路采集：图片 / 语音批处理
│   ├── frontend/            # 监控面板构建产物
│   └── frontend-src/        # 面板 React 源码（Vite + TS）
├── third_party/yolov5/      # 上游 YOLOv5 的推理子集（16 个上游文件，训练脚本已移除）
├── weights/                 # weapon.pt / smoking.pt / yolov5s.pt
├── samples/                 # 验证样本（图 / 音 / 文本）
├── datasets/                # 数据集说明（图像本体与清洗脚本均不入库）
├── sql/                     # MySQL 建表脚本
├── tests/                   # 单元与集成测试
├── packaging/               # PyInstaller spec 与打包脚本
├── assets/screenshots/      # 界面截图 11 张（README 展示与明细页）
└── requirements.txt         # 全仓库唯一依赖清单（按板块分区注释）
```

所有自有代码都在 `src/` 下，路径按仓库根定位，从任意工作目录启动都能找到模型与面板；`third_party/yolov5` 只承担推理（`DetectMultiBackend`），保留的是加载 `.pt` 并前向推理必需的那部分上游文件。

想直接看某一块，可以按下面的入口跳：

| 想看什么 | 去哪里 |
| :--- | :--- |
| 文本审核怎么判 | [`src/text_service/`](src/text_service/)（词库与大模型复核）、[`src/app/services/`](src/app/services/) |
| 语音怎么转写与判伪造 | [`src/voice_service/`](src/voice_service/) |
| 图像检测器与阈值 | [`src/models/`](src/models/)、[`weights/`](weights/) |
| 聊天室先审后发与封禁 | [`src/chatroom/`](src/chatroom/)、[`src/chatroom/README.md`](src/chatroom/README.md) |
| 面板源码（React + Vite） | [`src/frontend-src/`](src/frontend-src/) |
| 拿来试的样本与预期结果 | [`samples/`](samples/) |
| 建表 SQL（切 MySQL） | [`sql/mysql_ddl.sql`](sql/mysql_ddl.sql) |
| 单元与集成测试 | [`tests/`](tests/) |
| 桌面端打包 | [`packaging/`](packaging/) |
| 数据集规模与来源 | [`datasets/README.md`](datasets/README.md) |
| 上游推理代码 | [`third_party/yolov5/`](third_party/yolov5/)、[说明](third_party/yolov5/README.md) |
| 界面截图 | [`assets/screenshots/`](assets/screenshots/) |
| 批处理旁路（图片 / 语音） | [`src/pipelines/`](src/pipelines/) |

## 开源组件与致谢

这个项目建立在一批开源工作上。除标注「自训」外，组件均按原许可使用。

| 组件 | 用途 | 许可 |
| :--- | :--- | :--- |
| [FastAPI](https://github.com/fastapi/fastapi) / [Uvicorn](https://github.com/encode/uvicorn) / [Starlette](https://github.com/encode/starlette) | 后端与 ASGI | MIT / BSD-3-Clause |
| [SQLAlchemy](https://github.com/sqlalchemy/sqlalchemy) 2.0 | 异步 ORM | MIT |
| [Pydantic](https://github.com/pydantic/pydantic) v2 | 请求 / 响应契约 | MIT |
| [aiosqlite](https://github.com/omnilib/aiosqlite) / [aiomysql](https://github.com/aio-libs/aiomysql) | SQLite / MySQL 异步驱动 | MIT |
| [aiohttp](https://github.com/aio-libs/aiohttp) / [httpx](https://github.com/encode/httpx) | 服务间调用 | Apache-2.0 / BSD-3-Clause |
| [PyTorch](https://github.com/pytorch/pytorch) / [torchvision](https://github.com/pytorch/vision) | 检测器推理（CPU） | BSD-3-Clause |
| [Ultralytics YOLOv5](https://github.com/ultralytics/yolov5) | 检测框架（`third_party/yolov5`） | **AGPL-3.0** |
| [OpenNSFW2](https://github.com/bhky/opennsfw2) | 色情概率打分 | MIT |
| [OpenCV](https://github.com/opencv/opencv) | 图像读写与预处理 | Apache-2.0 |
| [Pillow](https://github.com/python-pillow/Pillow) / [NumPy](https://github.com/numpy/numpy) / [pandas](https://github.com/pandas-dev/pandas) | 图像与数据处理 | HPND / BSD-3-Clause |
| [openai/whisper](https://github.com/openai/whisper)（base） | 语音转写 | MIT |
| [FFmpeg](https://ffmpeg.org/) | 音频转 16 kHz 单声道 | LGPL-2.1+（视构建选项可能为 GPL） |
| [go-swd](https://github.com/kirklin/go-swd) | 敏感词库匹配 | 以上游仓库为准 |
| [SiliconFlow](https://siliconflow.cn/)（Qwen2.5-7B-Instruct） | 文本语义复核 | 平台与模型条款见官方说明 |
| [PySide6 / Qt for Python](https://doc.qt.io/qtforpython/) | 桌面端 | LGPL-3.0 / GPL / 商业三选一 |
| [PyInstaller](https://github.com/pyinstaller/pyinstaller) | 桌面端打包 | GPL-2.0 + bootloader 例外 |
| [React](https://github.com/facebook/react) 18 / [Vite](https://github.com/vitejs/vite) | 监控面板 | MIT |

> **AGPL 提醒**：`third_party/yolov5` 为 AGPL-3.0，比 MIT 严格得多。闭源分发或对外提供服务前，请确认合规方式（替换为宽松许可的推理实现，或按 AGPL 开放对应源码）。

### 语音链路具体用了什么

语音检测的模型不是我们训的，全部搭在开源工具上。服务实现就在 [`src/voice_service/detect_final.py`](src/voice_service/detect_final.py)，对外是 `POST /detect`（`VOICE_SERVICE_URL` 指向它）：

| 角色 | 模型 / 工具 | 说明 |
| :---: | :--- | :--- |
| 转写 ASR | [openai/whisper](https://github.com/openai/whisper) base，CPU FP32 | 先 `ffmpeg` 转 16 kHz 单声道，再转写；中文短句约 2～4 秒 |
| 主检测 | [WeDefense](https://arxiv.org/abs/2601.15240)（AASIST-L / RawNet2） | 开源伪造音频检测工具包，含训练、校准与打分融合；AASIST-L 吃梅尔谱，RawNet2 吃原始波形，互补 |
| 备检测 | [AntiDeepfake](https://github.com/nii-yamagishilab/AntiDeepfake)（MMS-300M / Wav2Vec2） | 名古屋大学 NII 团队基于 SSL 预训练模型后训练的检测器，权重发布在 [Hugging Face](https://huggingface.co/nii-yamagishilab) 与 [Zenodo](https://doi.org/10.5281/zenodo.15580542) |
| 融合判决 | 自实现 | 两个模型各输出 `[fake, real]`；结论一致时按 0.6（主）: 0.4（备）加权融合，不一致时采信备用检测，备用不可用则直接取主检测 |

单一检测器跨数据集泛化差（AASIST / RawNet2 在分布外数据上错误率明显上升），主备双模型 + 融合能压低漏判伪造语音的概率，代价是单条耗时约 17.8 秒。

## 数据集与模型

| 权重 | 用途 | 来源 |
| :--- | :---: | :--- |
| `weights/weapon.pt` | gun / knife 检测 | 自训：YOLOv5s 微调 |
| `weights/smoking.pt` | cigarette 检测 | 自训：YOLOv5s 微调 |
| `weights/yolov5s.pt` | 人员计数（COCO 预训练） | Ultralytics 官方权重 |

实测：武器 mAP50 **0.928**（P 0.870 / R 0.839）；吸烟 mAP50 **0.846**（P 0.869 / R 0.781）；伪造语音召回 72.1%。

训练数据来自 Roboflow Universe 等公开集（cigarette 1 885 正 / 1 845 负，weapon 4 206 正 / 2 449 负，另有 CigDet、OD-WeaponDetection 与自采负样本），**图像本体受体积与第三方许可限制不入库**，清洗与训练脚本也不随仓库发布。数据规模、来源许可与目录约定见 [`datasets/README.md`](datasets/README.md)。

## 已知限制

- 语音伪造检测服务在 `src/voice_service/`，主检测默认走线上 WeDefense 公开 Demo：该 Space 会休眠或被限流（实测返回 503），此时若没有配置 `BACKUP_DETECTION_URL` 指向可用的 AntiDeepfake，语音任务会判失败；把 `WEDEFENSE_SPACE_URL` 改成自建实例即可恢复。单条检测约 17.8 秒。
- 文本只跑敏感词库时召回有限（默认词库对诈骗、毒品类收录很少），要稳定识别这类内容需配 `SILICONFLOW_API_KEY` 走大模型复核。
- 图像为 CPU 推理，单张百毫秒级；SQLite 在约 40 任务/秒出现锁等待，高并发需切 MySQL 或加队列。
- 图像侧没有暴力行为识别：只做武器检测 + 画面人数阈值，徒手冲突、推搡这类不会命中，多人合影也可能被误判；面板上的「暴力行为」标签是「检出武器且画面有人」的同框启发式，不是行为分类模型。
- 聊天室是单进程演示版：在线成员与 WebSocket 连接都放在内存里，多 worker 或多实例部署时状态不共享，需要自己换成 Redis 之类的广播层。

## 许可证

本仓库自有代码采用 [MIT](LICENSE)。`third_party/yolov5/` 为 Ultralytics YOLOv5 源码，遵循其 [AGPL-3.0](third_party/yolov5/LICENSE)。
