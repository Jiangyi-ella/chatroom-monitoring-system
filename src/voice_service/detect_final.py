import os
import re
import json
import time
import hashlib
import threading
import tempfile
import requests
import subprocess
import urllib.request
from datetime import datetime
from functools import wraps
from flask import Flask, request, jsonify
import torch
import whisper
import librosa

# ---------- 配置 ----------
WHISPER_MODEL = os.getenv("WHISPER_MODEL", "base")
BASE_URL = os.getenv("WEDEFENSE_SPACE_URL", "https://wedefense-fake-audio-detection-demo.hf.space")
RISK_KEYWORDS = ["危险", "转账", "账号", "密码", "打架", "骗子", "汇款"]
SUPPORTED_EXT = ('.wav', '.mp3', '.webm', '.m4a')
MAX_AUDIO_SIZE = 20 * 1024 * 1024  # 20 MB
CACHE_DIR = os.getenv("VOICE_CACHE_DIR", "./cache")
LOG_FILE = os.getenv("VOICE_LOG_FILE", "./voice_detection.log")
PORT = int(os.getenv("VOICE_SERVICE_PORT", "8093"))

BACKUP_DETECTION_URL = os.getenv("BACKUP_DETECTION_URL", "http://127.0.0.1:5001/predict")

os.makedirs(CACHE_DIR, exist_ok=True)

# ---------- 日志装饰器 ----------
def log_request(func):
    @wraps(func)
    def wrapper(*args, **kwargs):
        start = time.time()
        result = func(*args, **kwargs)
        elapsed = time.time() - start
        with open(LOG_FILE, 'a', encoding='utf-8') as f:
            f.write(f"{datetime.now().isoformat()} | {func.__name__} | {elapsed:.3f}s | result: {str(result)[:200]}\n")
        return result
    return wrapper

# ---------- 音频处理辅助函数 ----------
def convert_to_wav(input_path, output_path=None, sr=16000):
    if output_path is None:
        fd, output_path = tempfile.mkstemp(suffix=".wav")
        os.close(fd)
    cmd = [
        "ffmpeg", "-i", input_path,
        "-ar", str(sr), "-ac", "1", "-c:a", "pcm_s16le",
        "-y", output_path
    ]
    subprocess.run(cmd, check=True, capture_output=True)
    return output_path

def _sniff_audio_suffix(data: bytes) -> str:
    """按文件头猜扩展名：上游只传基地址码流、不带文件名，避免把 wav 当成 webm 去转码"""
    head = data[:12]
    if head[:4] == b"RIFF":
        return ".wav"
    if head[:4] == b"OggS":
        return ".ogg"
    if head[:4] == b"fLaC":
        return ".flac"
    if head[:4] == b"\x1aE\xdf\xa3":
        return ".webm"
    if head[:3] == b"ID3" or head[:2] in (b"\xff\xfb", b"\xff\xf3", b"\xff\xf2"):
        return ".mp3"
    return ".webm"


def get_audio_from_source(source, source_type):
    if source_type == 'file':
        temp = tempfile.NamedTemporaryFile(delete=False, suffix=os.path.splitext(source.filename)[1])
        source.save(temp.name)
        return temp.name
    elif source_type == 'base64':
        import base64
        if ',' in source:
            source = source.split(',', 1)[1]
        audio_bytes = base64.b64decode(source)
        temp = tempfile.NamedTemporaryFile(delete=False, suffix=_sniff_audio_suffix(audio_bytes))
        temp.write(audio_bytes)
        temp.close()
        return temp.name
    elif source_type == 'url':
        temp = tempfile.NamedTemporaryFile(delete=False, suffix='.tmp')
        urllib.request.urlretrieve(source, temp.name)
        return temp.name
    else:
        raise ValueError("不支持的 source_type")

def compute_md5(file_path):
    hash_md5 = hashlib.md5()
    with open(file_path, "rb") as f:
        for chunk in iter(lambda: f.read(4096), b""):
            hash_md5.update(chunk)
    return hash_md5.hexdigest()

def get_cached_result(md5):
    cache_file = os.path.join(CACHE_DIR, f"{md5}.json")
    if os.path.exists(cache_file):
        with open(cache_file, 'r', encoding='utf-8') as f:
            return json.load(f)
    return None

def save_to_cache(md5, result):
    cache_file = os.path.join(CACHE_DIR, f"{md5}.json")
    with open(cache_file, 'w', encoding='utf-8') as f:
        json.dump(result, f, ensure_ascii=False, indent=2)

# ===== 修正备用检测调用 =====
def call_backup_detection(audio_path, retries=2):
    """调用备用检测服务，返回统一格式 {'confidence': float, 'verdict': str}"""
    import base64
    with open(audio_path, "rb") as f:
        audio_b64 = base64.b64encode(f.read()).decode()
    payload = {"audio": audio_b64}
    for attempt in range(retries):
        try:
            resp = requests.post(BACKUP_DETECTION_URL, json=payload, timeout=15)
            if resp.status_code == 200:
                data = resp.json()
                # 尝试解析多种格式
                # 格式1: 直接包含 confidence 和 verdict
                if "confidence" in data and "verdict" in data:
                    return {"confidence": float(data["confidence"]), "verdict": data["verdict"]}
                # 格式2: 包含 probs [[fake_prob, real_prob]]
                probs = data.get("probs")
                if probs and isinstance(probs, list) and len(probs) > 0:
                    fake_prob = float(probs[0][0])
                    confidence = fake_prob * 100.0
                    verdict = "spoof" if fake_prob > 0.5 else "bonafide"
                    return {"confidence": confidence, "verdict": verdict}
                # 格式3: 包含 fake_prob 和 real_prob
                if "fake_prob" in data and "real_prob" in data:
                    fake_prob = float(data["fake_prob"])
                    confidence = fake_prob * 100.0
                    verdict = "spoof" if fake_prob > 0.5 else "bonafide"
                    return {"confidence": confidence, "verdict": verdict}
                print(f"警告: 无法解析备用检测响应: {data}")
                return None
        except Exception as e:
            print(f"备用检测调用失败 (尝试 {attempt+1}/{retries}): {e}")
            time.sleep(1)
    return None

# ---------- 核心检测类 ----------
class VoiceMaster:
    def __init__(self):
        self.device = "cuda" if torch.cuda.is_available() else "cpu"
        print(f"正在加载本地 Whisper ({WHISPER_MODEL})...")
        self.whisper_model = whisper.load_model(WHISPER_MODEL, device=self.device)
        self._init_gradio_api()

    def _init_gradio_api(self):
        self.fn_index = 2
        self.trigger_id = 11
        try:
            resp = requests.get(f"{BASE_URL}/gradio_api/queue/join", timeout=5)
            if resp.status_code != 405:
                print("Gradio API 连接正常")
        except:
            print("Gradio API 连接警告")

    def _upload_file(self, file_path, retries=3):
        upload_url = f"{BASE_URL}/gradio_api/upload"
        for attempt in range(retries):
            try:
                with open(file_path, "rb") as f:
                    files = {"files": (os.path.basename(file_path), f, "audio/wav")}
                    resp = requests.post(upload_url, files=files, timeout=20)
                resp.raise_for_status()
                data = resp.json()
                if isinstance(data, list) and len(data) > 0:
                    temp_path = data[0]
                    file_size = os.path.getsize(file_path)
                    return {
                        "path": temp_path,
                        "orig_name": os.path.basename(file_path),
                        "size": file_size,
                        "mime_type": "audio/wav",
                        "meta": {"_type": "gradio.FileData"}
                    }
                else:
                    raise Exception(f"上传响应解析失败: {data}")
            except Exception as e:
                print(f"上传尝试 {attempt+1}/{retries} 失败: {e}")
                if attempt == retries-1:
                    raise
                time.sleep(1)

    def _submit_task(self, file_info, session_hash, retries=3):
        join_url = f"{BASE_URL}/gradio_api/queue/join"
        payload = {
            "data": [
                {
                    "path": file_info["path"],
                    "orig_name": file_info["orig_name"],
                    "size": file_info["size"],
                    "mime_type": file_info["mime_type"],
                    "meta": file_info["meta"]
                }
            ],
            "event_data": None,
            "fn_index": self.fn_index,
            "trigger_id": self.trigger_id,
            "session_hash": session_hash
        }
        headers = {
            "Content-Type": "application/json",
            "Origin": BASE_URL,
            "Referer": f"{BASE_URL}/?__theme=system"
        }
        for attempt in range(retries):
            try:
                resp = requests.post(join_url, json=payload, headers=headers, timeout=20)
                resp.raise_for_status()
                return resp.json().get("event_id")
            except Exception as e:
                print(f"提交任务尝试 {attempt+1}/{retries} 失败: {e}")
                if attempt == retries-1:
                    raise
                time.sleep(1)

    def _get_result(self, session_hash, timeout=60):
        data_url = f"{BASE_URL}/gradio_api/queue/data"
        params = {"session_hash": session_hash}
        headers = {
            "Accept": "text/event-stream",
            "Cache-Control": "no-cache",
            "Referer": f"{BASE_URL}/?__theme=system"
        }
        with requests.get(data_url, params=params, headers=headers, stream=True, timeout=timeout) as r:
            for line in r.iter_lines():
                if not line:
                    continue
                line = line.decode("utf-8")
                if line.startswith("data:"):
                    data_str = line[5:].strip()
                    if data_str == "null":
                        continue
                    try:
                        data = json.loads(data_str)
                        if isinstance(data, dict) and data.get("msg") == "process_completed":
                            output = data.get("output", {})
                            data_list = output.get("data", [])
                            if data_list:
                                return data_list[0]
                    except json.JSONDecodeError:
                        pass
        return None

    @log_request
    def detect_audio(self, audio_path, original_filename=None):
        if not audio_path.lower().endswith('.wav'):
            print("→ 转换音频格式为 16kHz WAV...")
            try:
                wav_path = convert_to_wav(audio_path)
            except Exception as exc:
                return {"status": "error", "message": f"音频转码失败（压缩格式需 ffmpeg 在 PATH 中）: {exc}"}
            delete_wav = True
        else:
            wav_path = audio_path
            delete_wav = False

        try:
            # Whisper 转写
            print("→ 本地 Whisper 转写中...")
            audio_np, _ = librosa.load(wav_path, sr=16000)
            trans_result = self.whisper_model.transcribe(audio_np, language="zh")
            text = trans_result['text'].strip()
            found_risks = [w for w in RISK_KEYWORDS if w in text]

            # 主检测
            print("→ 主检测 (WeDefense) 中...")
            import random
            import string
            session_hash = ''.join(random.choices(string.ascii_lowercase + string.digits, k=10))
            file_info = self._upload_file(wav_path, retries=2)
            event_id = self._submit_task(file_info, session_hash, retries=2)
            time.sleep(1)
            detection_html = self._get_result(session_hash)
            if not detection_html:
                detection_html = "<h1>云端检测超时或失败</h1>"

            conf_match = re.search(r'<h1 class="display-1[^>]*>([\d.]+)%</h1>', detection_html)
            label_match = re.search(r'<h1 style="text-align: center">(bonafide|spoof|fake)</h1>', detection_html)
            main_confidence = conf_match.group(1) if conf_match else None
            main_verdict = label_match.group(1) if label_match else None

            # 备用检测
            print("→ 备用检测 (AntiDeepfake) 中...")
            backup = call_backup_detection(wav_path)

            # ========== 融合策略（修改后：不一致时采用备用检测） ==========
            if backup:
                try:
                    main_conf_float = float(main_confidence) if main_confidence is not None else 0.0
                except ValueError:
                    main_conf_float = 0.0
                backup_conf_float = backup.get("confidence", 0.0)
                backup_verdict = backup.get("verdict", "bonafide").lower()
                main_verdict_lower = (main_verdict or "bonafide").lower()

                # 如果主检测与备用检测 verdict 不一致，采用备用检测的结果
                if main_verdict_lower != backup_verdict:
                    fused_verdict = backup_verdict
                    fused_conf = backup_conf_float
                    print(f"⚠️ 主检测({main_verdict_lower})与备用检测({backup_verdict})不一致，采用备用检测结果 (conf={backup_conf_float})")
                else:
                    # 一致时加权平均
                    w1, w2 = 0.6, 0.4
                    fused_conf = w1 * main_conf_float + w2 * backup_conf_float
                    fused_verdict = main_verdict_lower
            else:
                # 备用检测失败，直接使用主检测结果
                fused_conf = main_confidence
                fused_verdict = main_verdict
                backup = None

            result = {
                "status": "success",
                "transcription": text,
                "risk_keywords": found_risks,
                "detection": {
                    "confidence": round(fused_conf, 1) if fused_conf is not None else None,
                    "verdict": fused_verdict,
                    "main": {"confidence": main_confidence, "verdict": main_verdict},
                    "backup": backup
                }
            }
            print(result)
            return result

        except Exception as e:
            return {"status": "error", "message": str(e)}
        finally:
            if delete_wav and os.path.exists(wav_path):
                os.unlink(wav_path)

# 每个请求都重新加载 Whisper 太重，服务内保持单例
_master = None
_master_lock = threading.Lock()

def get_master():
    global _master
    with _master_lock:
        if _master is None:
            _master = VoiceMaster()
    return _master

# ---------- 任务存储 ----------
task_storage = {}
task_lock = threading.Lock()

def background_processing(task_id, input_source, source_type):
    try:
        temp_path = get_audio_from_source(input_source, source_type)
        if os.path.getsize(temp_path) > MAX_AUDIO_SIZE:
            result = {"status": "error", "message": f"文件超过{MAX_AUDIO_SIZE//(1024*1024)}MB限制"}
        else:
            md5 = compute_md5(temp_path)
            cached = get_cached_result(md5)
            if cached:
                result = cached
            else:
                master = get_master()
                result = master.detect_audio(temp_path)
                if result.get("status") == "success":
                    save_to_cache(md5, result)
        os.unlink(temp_path)
    except Exception as e:
        result = {"status": "error", "message": str(e)}
    with task_lock:
        task_storage[task_id] = {"status": "completed", "result": result}

# ---------- Flask 应用 ----------
app = Flask(__name__)

@app.route('/detect', methods=['POST'])
def detect():
    data = request.get_json()
    if not data:
        return jsonify({"error": "需要JSON数据"}), 400

    source_type = data.get('source_type')
    source = data.get('source')
    # 兼容布尔值或字符串的 async 参数
    async_val = data.get('async', False)
    if isinstance(async_val, bool):
        async_mode = async_val
    else:
        async_mode = str(async_val).lower() == 'true'

    if not source_type or not source:
        return jsonify({"error": "缺少 source_type 或 source"}), 400
    if source_type not in ['file', 'base64', 'url']:
        return jsonify({"error": "source_type 必须是 file/base64/url 之一"}), 400

    if async_mode:
        import uuid
        task_id = str(uuid.uuid4())
        with task_lock:
            task_storage[task_id] = {"status": "pending", "created_at": datetime.now().isoformat()}
        thread = threading.Thread(target=background_processing, args=(task_id, source, source_type))
        thread.daemon = True
        thread.start()
        return jsonify({"task_id": task_id, "status": "pending"})
    else:
        try:
            temp_path = get_audio_from_source(source, source_type)
            if os.path.getsize(temp_path) > MAX_AUDIO_SIZE:
                return jsonify({"error": f"文件超过{MAX_AUDIO_SIZE//(1024*1024)}MB限制"}), 400
            md5 = compute_md5(temp_path)
            cached = get_cached_result(md5)
            if cached:
                result = cached
            else:
                master = get_master()
                result = master.detect_audio(temp_path)
                if result.get("status") == "success":
                    save_to_cache(md5, result)
            os.unlink(temp_path)
            return jsonify(result)
        except Exception as e:
            return jsonify({"error": str(e)}), 500

@app.route('/result/<task_id>', methods=['GET'])
def get_result(task_id):
    with task_lock:
        task = task_storage.get(task_id)
        if not task:
            return jsonify({"error": "任务不存在"}), 404
        if task["status"] == "pending":
            return jsonify({"status": "pending"})
        else:
            return jsonify(task["result"])

@app.route('/health', methods=['GET'])
def health():
    return jsonify({"status": "ok"})

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=PORT, debug=False)

