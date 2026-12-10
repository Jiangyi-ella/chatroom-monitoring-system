"""Image enhancement module, intentionally decoupled from core task service."""

import asyncio
from app.services.my_image_audit import get_engine


class ImageSecurityModule:
    """Enhancement module with its own contract for image checks."""

    def __init__(self, ai_client=None):
        # 保留 ai_client 参数以兼容原有调用，但不使用
        self.ai_client = ai_client
        # 初始化你的图像审核引擎
        self.engine = get_engine()

    async def scan(self, image_uri: str) -> dict:
        """图像审核主方法 - 调用你的检测模块"""
        try:
            # 解析图片路径
            if image_uri.startswith('file://'):
                image_path = image_uri[7:]
            else:
                image_path = image_uri
            
            # 调用你的审核引擎
            result = self.engine.get_audit_result(image_path)
            
            return {
                "nsfw_score": result["nsfw_score"],
                "yolo_objects": result["yolo_objects"],
                "alert_level": result["alert_level"]
            }
        except Exception as e:
            print(f"Image scan error: {e}")
            return {
                "nsfw_score": 0.0,
                "yolo_objects": [],
                "alert_level": "LOW"
            }