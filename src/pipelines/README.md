# 轮询式检测流水线（pipelines）

除了「聊天室先审后发」这条主链路，仓库里还有两个独立轮询脚本，直接把聊天室库里没处理过的文件捞出来送检、把结论写进监控库。适合聊天室不接后端、只想旁路采集的场景。

| 脚本 | 轮询的消息类型 | 打标记 | 结论写回 |
| --- | --- | --- | --- |
| `image_pipeline.py` | `image` | `messages.is_processed = 1` | `tasks` + `media_security`（NSFW 分、YOLO 命中、告警等级） |
| `voice_pipeline.py` | `voice` | `messages.voice_processed = 1` | `tasks` + `media_security`（伪造分、告警等级、原始响应） |

```bash
cd src/pipelines
python image_pipeline.py         # 每 2 秒扫一次新图片
python voice_pipeline.py         # 每 2 秒扫一次新语音
```

默认读仓库内的 `src/chatroom/data/chatroom.db`，可用 `CHATROOM_DB_PATH`、`CHATROOM_UPLOAD_DIR`、`MONITOR_DB_PATH` 覆盖；语音检测服务地址取 `VOICE_SERVICE_URL`（默认 `127.0.0.1:8093`）。

两个脚本都会顺手给聊天室的 `messages` 表补上处理标记列（已存在则跳过），所以第一次跑不需要额外建表。
