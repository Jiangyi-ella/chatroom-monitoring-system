# file: app/services/ai_clients.py

"""External AI client abstractions with optional remote model endpoints."""

import asyncio
import base64
import hashlib
import os
import tempfile
from typing import Any

import aiofiles
import httpx


class AIClient:
    def __init__(
        self,
        *,
        text_service_url: str | None = None,
        audio_service_url: str | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        configured_text_url = text_service_url or os.getenv("TEXT_MODEL_SERVICE_URL", "").strip()
        self.text_service_url = configured_text_url.rstrip("/") if configured_text_url else ""

        configured_audio_url = audio_service_url or os.getenv("AUDIO_MODEL_SERVICE_URL", "").strip()
        self.audio_service_url = (
            configured_audio_url.rstrip("/")
            if configured_audio_url
            else "http://127.0.0.1:8093"
        )

        self.transport = transport
        self._audio_cache: dict[str, Any] = {}

        print(f"[AIClient] text_service_url = {self.text_service_url or '(local mock)'}")
        print(f"[AIClient] audio_service_url = {self.audio_service_url}")

    def build_skipped_text_result(
        self,
        reason: str = "empty_text",
        text: str = "",
        *,
        provider: str = "text_service",
        raw: Any = None,
    ) -> dict[str, Any]:
        normalized_text = (text or "").strip()
        return {
            "category": "normal",
            "is_rumor": 0,
            "confidence": 0.0,
            "normalized_text": normalized_text,
            "provider": provider,
            "review_action": "pass",   # 关键：跳过时也是 pass
            "review_category": reason,
            "hits": [],
            "review_source": provider,
            "raw": raw,
        }

    async def classify_text(self, text: str) -> dict[str, Any]:
        normalized = (text or "").strip()
        if not normalized:
            return self.build_skipped_text_result(
                reason="empty_text",
                text="",
                provider="text_service" if self.text_service_url else "local_mock",
            )

        if self.text_service_url:
            return await self._classify_text_remote(normalized)

        await asyncio.sleep(0.05)
        lowered = normalized.lower()
        rumor = int("fake" in lowered or "rumor" in lowered or "scam" in lowered)
        category = "rumor" if rumor else "normal"
        confidence = 0.92 if rumor else 0.88
        return {
            "category": category,
            "is_rumor": rumor,
            "confidence": confidence,
            "normalized_text": normalized,
            "provider": "local_mock",
            "review_action": "review" if rumor else "pass",
            "review_category": "rumor" if rumor else "normal",
            "hits": [],
            "review_source": "local_mock",
        }

    async def _classify_text_remote(self, text: str) -> dict[str, Any]:
        async with httpx.AsyncClient(
            timeout=httpx.Timeout(5.0, connect=2.0),
            transport=self.transport,
        ) as client:
            response = await client.post(
                f"{self.text_service_url}/review/text",
                json={"text": text},
            )

            if response.status_code == 400:
                raw = self._safe_json_or_text(response)
                print(f"[AIClient] text review 400, skipped. body = {raw}")
                return self.build_skipped_text_result(
                    reason="remote_400",
                    text=text,
                    provider="text_service",
                    raw=raw,
                )

            response.raise_for_status()
            payload = response.json()

        print(f"[AIClient] text payload = {payload}")

        action = str(payload.get("action", "pass")).lower()
        review_category = str(payload.get("category", "unknown")).lower()
        hits = payload.get("hits") or []
        source = str(payload.get("source", "remote"))
        normalized_text = str(payload.get("normalized_text", text)).strip()

        explicit_is_rumor = payload.get("is_rumor")
        rumor_categories = {"rumor", "misinformation", "fake_news", "scam"}

        if explicit_is_rumor is None:
            is_rumor = int(review_category in rumor_categories)
        else:
            is_rumor = int(bool(explicit_is_rumor))

        raw_confidence = payload.get("confidence")
        if raw_confidence is None:
            confidence = 0.99 if action == "block" else 0.90 if action == "review" else 0.85
        else:
            confidence = float(raw_confidence)

        return {
            "category": "rumor" if is_rumor else "normal",
            "is_rumor": is_rumor,
            "confidence": confidence,
            "normalized_text": normalized_text,
            "provider": "text_service",
            "review_action": action,
            "review_category": review_category,
            "hits": hits if isinstance(hits, list) else [],
            "review_source": source,
        }

    @staticmethod
    def _safe_json_or_text(response: httpx.Response) -> Any:
        try:
            return response.json()
        except Exception:
            return response.text

    def _normalize_audio_uri(self, audio_uri: str) -> str:
        if audio_uri.startswith("file://"):
            return audio_uri[7:]
        return audio_uri

    async def _read_audio_bytes(self, audio_uri: str) -> bytes:
        """直接读取原始音频字节，不转换格式（Whisper 支持 webm）"""
        normalized = self._normalize_audio_uri(audio_uri)

        if normalized.startswith(("http://", "https://")):
            async with httpx.AsyncClient(transport=self.transport) as client:
                resp = await client.get(normalized)
                resp.raise_for_status()
                return resp.content

        # 本地文件：直接读取
        async with aiofiles.open(normalized, "rb") as f:
            return await f.read()

    async def _call_audio_service(self, audio_uri: str) -> dict[str, Any]:
        print(f"[AIClient] _call_audio_service audio_uri = {audio_uri}")

        if not self.audio_service_url:
            raise RuntimeError("Audio service URL not configured")

        normalized = self._normalize_audio_uri(audio_uri)
        print(f"[AIClient] normalized audio path = {normalized}")

        if not normalized.startswith(("http://", "https://")) and not os.path.exists(normalized):
            raise FileNotFoundError(f"Audio file not found: {normalized}")

        cache_key = hashlib.md5(normalized.encode("utf-8")).hexdigest()
        if cache_key in self._audio_cache:
            print("[AIClient] returning cached audio result")
            return self._audio_cache[cache_key]

        try:
            audio_bytes = await self._read_audio_bytes(audio_uri)
        except Exception as exc:
            print(f"[AIClient] failed to read audio bytes: {type(exc).__name__}: {exc}")
            raise RuntimeError(f"Failed to read audio from {audio_uri}: {exc}") from exc

        audio_b64 = base64.b64encode(audio_bytes).decode("ascii")
        payload = {
            "source_type": "base64",
            "source": audio_b64,
            "async": False,
        }

        detect_url = f"{self.audio_service_url}/detect"
        print(f"[AIClient] sending audio request to {detect_url}")

        async with httpx.AsyncClient(
            timeout=httpx.Timeout(30.0, connect=5.0),
            transport=self.transport,
        ) as client:
            response = await client.post(detect_url, json=payload)
            print(f"[AIClient] audio response status = {response.status_code}")
            print(f"[AIClient] audio response body = {response.text[:500]}")
            response.raise_for_status()
            result = response.json()

        if result.get("status") != "success":
            raise RuntimeError(f"Audio service error: {result.get('message', 'unknown error')}")

        self._audio_cache[cache_key] = result
        return result

    async def get_full_audio_result(self, audio_uri: str) -> dict[str, Any]:
        return await self._call_audio_service(audio_uri)

    async def asr_transcribe(self, audio_uri: str) -> dict[str, Any]:
        full = await self.get_full_audio_result(audio_uri)
        text = str(full.get("transcription") or "").strip()
        return {
            "text": text,
            "lang": "zh",
            "confidence": 0.9 if text else 0.0,
        }

    async def detect_deepfake(self, audio_uri: str) -> dict[str, Any]:
        full = await self.get_full_audio_result(audio_uri)
        detection = full.get("detection") or {}
        confidence = detection.get("confidence")
        verdict = str(detection.get("verdict", "bonafide")).lower()
        deepfake_score = (
            confidence / 100.0
            if confidence is not None
            else (0.9 if verdict == "spoof" else 0.1)
        )
        alert_level = "HIGH" if verdict == "spoof" else "LOW"
        return {
            "deepfake_score": deepfake_score,
            "alert_level": alert_level,
            "raw_detection": detection,
        }

    async def detect_image_security(self, image_uri: str) -> dict[str, Any]:
        await asyncio.sleep(0.05)
        nsfw = 0.82 if "nsfw" in image_uri else 0.17
        objects = ["person", "screen"] if "screen" in image_uri else ["person"]
        alert = "HIGH" if nsfw >= 0.8 else "LOW"
        return {
            "nsfw_score": nsfw,
            "yolo_objects": objects,
            "alert_level": alert,
        }