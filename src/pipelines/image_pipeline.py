"""
图像检测流水线
从 chatroom 数据库读取图片，检测后写入 monitor_system 数据库
"""

import os
import sys
import sqlite3
import json
import time
from datetime import datetime
from pathlib import Path

# 仓库根 = src/pipelines 往上两级；把 src 放进 sys.path，才 import 得到 app.*
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from app.services.my_image_audit import get_engine

# 数据库路径：默认取仓库内的聊天室库与上传目录，可用环境变量覆盖
CHATROOM_DB_PATH = os.getenv("CHATROOM_DB_PATH", str(ROOT / "src" / "chatroom" / "data" / "chatroom.db"))
CHATROOM_UPLOAD_DIR = os.getenv("CHATROOM_UPLOAD_DIR", str(ROOT / "src" / "chatroom" / "data" / "uploads"))
MONITOR_DB_PATH = os.getenv("MONITOR_DB_PATH", str(ROOT / "monitor_system.db"))

class ImagePipeline:
    def __init__(self):
        self.engine = get_engine()
        
    def init_monitor_tables(self):
        """确保 monitor_system 有必要的表"""
        conn = sqlite3.connect(MONITOR_DB_PATH)
        cursor = conn.cursor()
        
        # 创建 tasks 表（如果不存在）
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS tasks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                type TEXT,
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
                nsfw_score REAL,
                yolo_objects TEXT,
                alert_level TEXT,
                raw_model_output TEXT,
                source_message_id INTEGER,
                source_room TEXT,
                source_username TEXT,
                created_at TIMESTAMP,
                processed_at TIMESTAMP
            )
        """)
        
        # 给 chatroom 的 messages 表添加处理标记列
        try:
            conn2 = sqlite3.connect(CHATROOM_DB_PATH)
            cursor2 = conn2.cursor()
            cursor2.execute("ALTER TABLE messages ADD COLUMN is_processed INTEGER DEFAULT 0")
            conn2.commit()
            conn2.close()
        except:
            pass
        
        conn.commit()
        conn.close()
        print("✅ Database tables ready")
    
    def get_unprocessed_images(self):
        """从 chatroom 数据库获取未处理的图片"""
        if not os.path.exists(CHATROOM_DB_PATH):
            print(f"❌ Chatroom database not found: {CHATROOM_DB_PATH}")
            return []
        
        conn = sqlite3.connect(CHATROOM_DB_PATH)
        cursor = conn.cursor()
        
        try:
            cursor.execute("""
                SELECT id, room_name, username, file_path, file_name, created_at
                FROM messages 
                WHERE message_type = 'image'
                AND (is_processed = 0 OR is_processed IS NULL)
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
        """标记图片已处理"""
        conn = sqlite3.connect(CHATROOM_DB_PATH)
        cursor = conn.cursor()
        try:
            cursor.execute("UPDATE messages SET is_processed = 1 WHERE id = ?", (message_id,))
            conn.commit()
        except Exception as e:
            print(f"⚠️ Mark error: {e}")
        finally:
            conn.close()
    
    def save_to_monitor_db(self, message_id, room_name, username, file_path, detection_result):
        """保存检测结果到 monitor_system 数据库"""
        conn = sqlite3.connect(MONITOR_DB_PATH)
        cursor = conn.cursor()
        
        try:
            # 1. 先在 tasks 表中插入一条记录
            now = datetime.now().isoformat()
            cursor.execute("""
                INSERT INTO tasks (task_type, status, created_at, updated_at)
                VALUES (?, ?, ?, ?)
            """, ('IMAGE', 'DONE', now, now))
            
            task_id = cursor.lastrowid
            print(f"  📝 创建任务记录 (task_id: {task_id})")
            
            # 2. 在 media_security 表中插入记录
            cursor.execute("""
                INSERT INTO media_security (
                    task_id, media_type, nsfw_score, 
                    yolo_objects, alert_level, raw_model_output,
                    source_message_id, source_room, source_username,
                    created_at, processed_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                task_id, 'image',
                detection_result['nsfw_score'],
                json.dumps({'objects': detection_result['yolo_objects']}),
                detection_result['alert_level'],
                json.dumps({'file_path': file_path}),
                message_id, room_name, username,
                now, now
            ))
            
            conn.commit()
            print(f"  ✅ 已写入 tasks 和 media_security")
            return True
        except Exception as e:
            print(f"❌ Save error: {e}")
            return False
        finally:
            conn.close()
    
    def get_full_image_path(self, file_path):
        """获取图片的完整路径"""
        upload_dir = CHATROOM_UPLOAD_DIR
        
        if not file_path:
            return None
        
        # 已经是完整路径
        if os.path.exists(file_path):
            return file_path
        
        # 拼接 uploads/images/
        full_path = os.path.join(upload_dir, 'images', os.path.basename(file_path))
        if os.path.exists(full_path):
            return full_path
        
        # 拼接 uploads/
        full_path = os.path.join(upload_dir, os.path.basename(file_path))
        if os.path.exists(full_path):
            return full_path
        
        return None
    
    def process_one_image(self, message_id, room_name, username, file_path, file_name, created_at):
        """处理单张图片"""
        try:
            image_path = self.get_full_image_path(file_path)
            
            print(f"\n📷 Processing: {file_name}")
            print(f"   Room: {room_name}, User: {username}")
            
            if not image_path or not os.path.exists(image_path):
                print(f"   ❌ Image not found: {image_path}")
                return False
            
            result = self.engine.get_audit_result(image_path)
            self.save_to_monitor_db(message_id, room_name, username, file_path, result)
            self.mark_as_processed(message_id)
            
            print(f"   📊 NSFW: {result['nsfw_score']:.4f} | Level: {result['alert_level']} | Objects: {result['yolo_objects']}")
            return True
        except Exception as e:
            print(f"   ❌ Error: {e}")
            return False
    
    def run_once(self):
        """运行一次检测"""
        images = self.get_unprocessed_images()
        if not images:
                    return
        
        print(f"\n🖼️ Found {len(images)} new images")
        for img in images:
            self.process_one_image(*img)


if __name__ == "__main__":
    pipeline = ImagePipeline()
    pipeline.init_monitor_tables()
    
    print("\n" + "="*50)
    print("🤖 全自动图像监控已启动")
    print("   每 2 秒检查一次新图片")
    print("   按 Ctrl+C 停止")
    print("="*50 + "\n")
    
    try:
        while True:
            pipeline.run_once()
            time.sleep(2)
    except KeyboardInterrupt:
        print("\n\n👋 监控已停止")