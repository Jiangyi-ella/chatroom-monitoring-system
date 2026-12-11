# SWD Text Service

A small Go service that exposes the text detection capability used by the monitoring backend: SWD sensitive-word matching, optionally followed by an LLM semantic review.

## Start

```bash
cd src/text_service
go mod tidy
go run .
```

Default address: `http://127.0.0.1:8091`. Override with `SWD_TEXT_SERVICE_ADDR`:

```bash
SWD_TEXT_SERVICE_ADDR=0.0.0.0:8091 go run .        # Windows PowerShell: $env:SWD_TEXT_SERVICE_ADDR="0.0.0.0:8091"
```

Health check: `GET /healthz`.

## LLM review (optional)

Without a key the service falls back to dictionary matching only. To enable semantic review:

```bash
# 先在当前环境里自行设置 SILICONFLOW_API_KEY（仓库不存放任何密钥或默认值）
SILICONFLOW_MODEL=Qwen/Qwen2.5-7B-Instruct  go run .
```

## Use from the backend

```bash
cd ..                       # src/
TEXT_MODEL_SERVICE_URL=http://127.0.0.1:8091 uvicorn main:app --port 8000
```

## Endpoint

`POST /review/text`

```json
{ "text": "我是你们领导，先转五万块钱到这个账户" }
```

Response:

```json
{
  "normalized_text": "...",
  "sensitive": true,
  "category": "Scam",
  "action": "block",
  "hits": ["转", "账户"],
  "source": "swd+llm"
}
```

`action` 取 `pass` / `review` / `block`，后端据此映射 `risk_level`。
