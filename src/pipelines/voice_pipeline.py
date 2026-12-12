"""
语音检测流水线
从 chatroom 数据库读取音频，检测后写入 monitor_system 数据库
"""

import os
import sys
import sqlite3
import json
import time
import base64
import requests
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

# 数据库路径：默认取仓库内的聊天室库与上传目录，可用环境变量覆盖
CHATROOM_DB_PATH = os.getenv("CHATROOM_DB_PATH", str(ROOT / "src" / "chatroom" / "data" / "chatroom.db"))
CHATROOM_UPLOAD_DIR = os.getenv("CHATROOM_UPLOAD_DIR", str(ROOT / "src" / "chatroom" / "data" / "uploads"))
MONITOR_DB_PATH = os.getenv("MONITOR_DB_PATH", str(ROOT / "monitor_system.db"))

# 语音检测服务（src/voice_service/detect_final.py），默认本机 8093
VOICE_DETECTION_URL = os.getenv("VOICE_SERVICE_URL", "http://127.0.0.1:8093").rstrip("/") + "/detect"

class VoicePipeline:
    def __init__(self):
        pass

    def init_monitor_tables(self):
        """确保数据库有必要的表"""
        conn = sqlite3.connect(MONITOR_DB_PATH)
        cursor = conn.cursor()

        # 创建 tasks 表（如果不存在）
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS tasks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                task_type TEXT,
                status TEXT,
                error_message TEXT,
                created_at TIMESTAMP,
                updated_at TIMESTAMP
            )
        """)

        # 创建 media_security 表（如果不存在）
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS media_security (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                task_id INTEGER,
                media_type TEXT,
                deepfake_score REAL,
                alert_level TEXT,
                raw_model_output TEXT,
                created_at TIMESTAMP
            )
        """)

        # 给 chatroom 的 messages 表添加处理标记列
        try:
            conn2 = sqlite3.connect(CHATROOM_DB_PATH)
            cursor2 = conn2.cursor()
            cursor2.execute("ALTER TABLE messages ADD COLUMN voice_processed INTEGER DEFAULT 0")
            conn2.commit()
            conn2.close()
        except:
            pass

        conn.commit()
        conn.close()
        print("✅ Database tables ready")

    def get_unprocessed_audios(self):
        """从 chatroom 数据库获取未处理的音频"""
        if not os.path.exists(CHATROOM_DB_PATH):
            print(f"❌ Chatroom database not found: {CHATROOM_DB_PATH}")
            return []

        conn = sqlite3.connect(CHATROOM_DB_PATH)
        cursor = conn.cursor()

        try:
            cursor.execute("""
                SELECT id, room_name, username, file_path, file_name, created_at
                FROM messages 
                WHERE message_type = 'voice'
                AND (voice_processed = 0 OR voice_processed IS NULL)
                AND file_path IS NOT NULL
                ORDER BY created_at ASC
            """)
            return cursor.fetchall()
        except Exception as e:
            print(f"❌ Query error: {e}")
            return []
        finally:
            conn.close()

    def mark_as_processed(self, message_id):
        """标记音频已处理"""
        conn = sqlite3.connect(CHATROOM_DB_PATH)
        cursor = conn.cursor()
        try:
            cursor.execute("UPDATE messages SET voice_processed = 1 WHERE id = ?", (message_id,))
            conn.commit()
        except Exception as e:
            print(f"⚠️ Mark error: {e}")
        finally:
            conn.close()

    def get_audio_base64(self, file_path):
        """读取音频文件并转换为 base64"""
        upload_dir = CHATROOM_UPLOAD_DIR

        if not file_path:
            return None

        # 构建完整路径
        full_path = os.path.join(upload_dir, 'voices', os.path.basename(file_path))
        if not os.path.exists(full_path):
            full_path = os.path.join(upload_dir, os.path.basename(file_path))
        if not os.path.exists(full_path):
            print(f"   Audio not found: {full_path}")
            return None

        with open(full_path, 'rb') as f:
            return base64.b64encode(f.read()).decode('utf-8')

    def detect_voice(self, audio_base64):
        """调用语音检测服务（POST /detect，base64 入参）"""
        try:
            payload = {"source_type": "base64", "source": audio_base64}
            response = requests.post(VOICE_DETECTION_URL, json=payload, timeout=45)
            if response.status_code == 200:
                return response.json()
            else:
                print(f"  API 错误: HTTP {response.status_code}")
                return None
        except Exception as e:
            print(f"  检测失败: {e}")
            return None

    def save_to_monitor_db(self, detection_result):
        """保存检测结果到数据库"""
        conn = sqlite3.connect(MONITOR_DB_PATH)
        cursor = conn.cursor()

        try:
            now = datetime.now().isoformat()

            # 1. 插入 tasks 表
            cursor.execute("""
                INSERT INTO tasks (task_type, status, created_at, updated_at)
                VALUES (?, ?, ?, ?)
            """, ('AUDIO', 'DONE', now, now))
            task_id = cursor.lastrowid
            print(f"  📝 创建任务记录 (task_id: {task_id})")

            # 解析检测服务返回：{"detection": {"confidence": .., "verdict": ..}, "transcription": ..}
            detection = detection_result.get('detection') or {}
            confidence = detection.get('confidence') or 0
            verdict = detection.get('verdict') or 'bonafide'

            deepfake_score = confidence / 100.0
            alert_level = "HIGH" if str(verdict).lower() in ("spoof", "fake") else "LOW"

            # 2. 插入 media_security 表
            cursor.execute("""
                INSERT INTO media_security (
                    task_id, media_type, deepfake_score, alert_level, raw_model_output, created_at
                ) VALUES (?, ?, ?, ?, ?, ?)
            """, (
                task_id, 'audio', deepfake_score, alert_level,
                json.dumps(detection_result, ensure_ascii=False),
                now
            ))

            conn.commit()
            print(f"  ✅ 已写入 | 伪造检测: {verdict} ({confidence}%)")
            return True
        except Exception as e:
            print(f"❌ Save error: {e}")
            return False
        finally:
            conn.close()

    def process_one_audio(self, message_id, room_name, username, file_path, file_name, created_at):
        """处理单个音频"""
        try:
            print(f"\n🎤 Processing: {file_name}")
            print(f"   Room: {room_name}, User: {username}")

            audio_base64 = self.get_audio_base64(file_path)
            if not audio_base64:
                print(f"   ❌ Audio not found")
                return False

            result = self.detect_voice(audio_base64)
            if not result:
                print(f"   ❌ Detection failed")
                return False

            self.save_to_monitor_db(result)
            self.mark_as_processed(message_id)

            return True
        except Exception as e:
            print(f"   ❌ Error: {e}")
            return False

    def run_once(self):
        """运行一次检测"""
        audios = self.get_unprocessed_audios()
        if not audios:
            return

        print(f"\n🎙️ Found {len(audios)} new audios")
        for audio in audios:
            self.process_one_audio(*audio)


if __name__ == "__main__":
    pipeline = VoicePipeline()
    pipeline.init_monitor_tables()

    print("\n" + "="*50)
    print("🎙️ 全自动语音监控已启动")
    print("   每 2 秒检查一次新音频")
    print("   按 Ctrl+C 停止")
    print("="*50 + "\n")

    try:
        while True:
            pipeline.run_once()
            time.sleep(2)
    except KeyboardInterrupt:
        print("\n\n👋 监控已停止")