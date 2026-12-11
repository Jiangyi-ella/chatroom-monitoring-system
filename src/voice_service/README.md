# 语音检测服务（voice_service）

聊天室里每条语音消息最终都会落到这里：先转写，再判是不是合成/伪造语音，然后把结论回给监控后端。

`detect_final.py` 是一个 Flask 服务，对外只暴露三个接口：

| 接口 | 方法 | 说明 |
| --- | --- | --- |
| `/detect` | POST | 提交音频，同步返回结果（`async=true` 时返回 `task_id`） |
| `/result/<task_id>` | GET | 取异步任务结果 |
| `/health` | GET | 健康检查 |

入参：`{"source_type": "file" \| "base64" \| "url", "source": ..., "async": false}`

返回：`{"status": "success", "transcription": "...", "risk_keywords": [...], "detection": {"confidence": .., "verdict": "spoof" \| "bonafide", "main": {...}, "backup": {...}}}`

## 跑起来

```bash
pip install -r ..\..\requirements.txt     # 依赖统一在仓库根：flask / openai-whisper / librosa / torch
python detect_final.py                   # 默认 8093
```

需要 `ffmpeg` 在 PATH 上（非 wav 音频先转 16 kHz 单声道）。

环境变量：

| 变量 | 默认 | 说明 |
| --- | --- | --- |
| `VOICE_SERVICE_PORT` | `8093` | 监听端口 |
| `WHISPER_MODEL` | `base` | 转写模型大小 |
| `WEDEFENSE_SPACE_URL` | Hugging Face 上的 WeDefense Demo | 主检测走的在线 Gradio 接口 |
| `BACKUP_DETECTION_URL` | `127.0.0.1:5001/predict` | 备用检测（AntiDeepfake）服务，跑在另一台机器上 |
| `VOICE_CACHE_DIR` / `VOICE_LOG_FILE` | `./cache` / `./voice_detection.log` | 结果缓存与请求日志 |

## 判定逻辑

1. `ffmpeg` 统一转 16 kHz 单声道；
2. 本地 Whisper 转写，顺带扫一遍风险词（危险 / 转账 / 账号 / 密码 / 打架 / 骗子 / 汇款）；
3. 主检测：把音频传到 WeDefense Demo 的 Gradio 队列，解析返回的 HTML 拿 `confidence` 与 `verdict`；
4. 备用检测：调 AntiDeepfake 服务，拿到 `[fake, real]` 概率；
5. 融合：两边结论一致时按 0.6（主）: 0.4（备）加权；**不一致时采信备用检测**；备用挂掉就直接用主检测结果。

结果按音频 MD5 缓存，重传同一段音频不会重复跑模型。

> 主检测依赖外网可访问的公开 Demo，网络不通时这条链路会退化。要完全离线，把 `WEDEFENSE_SPACE_URL` 换成本地部署的同一套服务即可。
