# app/services/config.py
import os

# 语音伪造检测服务（实现见 src/voice_service/）。默认指向本机 8093，
# 部署在别的机器时用环境变量覆盖：VOICE_SERVICE_URL=http://<主机>:<端口>
VOICE_SERVICE_URL = os.getenv("VOICE_SERVICE_URL", "http://127.0.0.1:8093").rstrip("/")
HTTP_TIMEOUT = 45.0  # 语音链路含转写与双模型推理，单条约 18 秒