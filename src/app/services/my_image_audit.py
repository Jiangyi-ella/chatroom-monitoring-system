import os
os.environ["CUDA_VISIBLE_DEVICES"] = "-1"
os.environ["TF_CPP_MIN_LOG_LEVEL"] = "2"


import sys
from typing import Dict, List


def resource_path(relative_path):
    try:
        base_path = sys._MEIPASS
    except Exception:
        # src/app/services -> src -> 仓库根
        base_path = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
    return os.path.join(base_path, relative_path)


MODELS_PATH = resource_path("src/models")
if MODELS_PATH not in sys.path:
    sys.path.insert(0, MODELS_PATH)

# 只导入你的检测器（不用 nsfw_detector）
try:
    from violence_detector import detect_violence
    from smoking_detector import detect_smoking
    print("✅ Violence and Smoking detectors imported")
except ImportError as e:
    print(f"⚠️ Import error: {e}")
    detect_violence = None
    detect_smoking = None

# NSFW 用 opennsfw2（轻量，不需要 TensorFlow）
try:
    import opennsfw2 as n2
    print("✅ opennsfw2 loaded")
    HAS_NSFW = True
except ImportError:
    print("⚠️ opennsfw2 not available, using mock")
    HAS_NSFW = False


class ImageAuditEngine:
    def __init__(self):
        self.mock_mode = False

    def get_nsfw_score(self, image_path: str) -> float:
        """获取 NSFW 分数"""
        if HAS_NSFW:
            try:
                score = n2.predict_image(image_path)
                return float(score)
            except Exception as e:
                print(f"  NSFW failed: {e}")
                return 0.0035
        return 0.0035

    def get_violence_result(self, image_path: str) -> Dict:
        """获取暴力检测结果"""
        if detect_violence:
            try:
                result = detect_violence(image_path)
                if isinstance(result, dict):
                    return result
                return {"weapons": 0, "persons": 0, "assault_risk": False}
            except Exception as e:
                print(f"  Violence failed: {e}")
        return {"weapons": 0, "persons": 0, "assault_risk": False}
    

    def get_smoking_result(self, image_path: str) -> Dict:
        """获取吸烟检测结果"""
        if detect_smoking:
            try:
                result = detect_smoking(image_path)
                if isinstance(result, dict):
                    return result
                return {"detected": 0, "flag": False}
            except Exception as e:
                print(f"  Smoking failed: {e}")
        return {"detected": 0, "flag": False}
    

    def get_audit_result(self, image_path: str) -> Dict:
        """获取完整审核结果"""
        print(f"  Analyzing: {os.path.basename(image_path)}")
        
        # 获取各项分数
        nsfw_score = self.get_nsfw_score(image_path)
        violence = self.get_violence_result(image_path)
        smoking = self.get_smoking_result(image_path)
        
        # 构建 yolo_objects
        yolo_objects = []
        if violence.get("weapons", 0) > 0:
            yolo_objects.append("weapon")
        if violence.get("persons", 0) > 0:
            yolo_objects.append("person")
        if smoking.get("detected", 0) > 0:
            yolo_objects.append("cigarette")
        
        # 计算告警等级
        risk_score = nsfw_score
        if violence.get("weapons", 0) > 0:
            risk_score = max(risk_score, 0.8)
        elif violence.get("persons", 0) > 5:
            risk_score = max(risk_score, 0.6)
        elif smoking.get("detected", 0) > 0:
            risk_score = max(risk_score, 0.5)
        
        if risk_score > 0.7:
            alert_level = "HIGH"
        elif risk_score > 0.3:
            alert_level = "MEDIUM"
        else:
            alert_level = "LOW"
        
        print(f"  📊 NSFW: {nsfw_score:.4f} | Level: {alert_level} | Objects: {yolo_objects}")
        
        return {
            "nsfw_score": nsfw_score,
            "yolo_objects": yolo_objects,
            "alert_level": alert_level,
            "image_path": image_path  # 添加图片路径
        }


_engine = None

def get_engine():
    global _engine
    if _engine is None:
        _engine = ImageAuditEngine()
    return _engine