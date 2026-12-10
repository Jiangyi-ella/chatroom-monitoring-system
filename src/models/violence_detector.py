
import sys
import os
import torch
import cv2


def _repo_file(*parts):
    """按仓库根定位资源（src/models -> 仓库根），并兼容 PyInstaller 打包目录。"""
    base_path = getattr(sys, "_MEIPASS", None) or os.path.dirname(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    )
    return os.path.join(base_path, *parts)


# 让 `import yolov5` 与 yolov5 内部的 `from utils.*` 绝对导入都能解析
for _p in (_repo_file("third_party", "yolov5"), _repo_file("third_party")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from yolov5.models.common import DetectMultiBackend, AutoShape

weapon_path = _repo_file("weights", "weapon.pt")
person_path = _repo_file("weights", "yolov5s.pt")

print(f"[Violence] 加载武器模型: {weapon_path}")
weapon_model = DetectMultiBackend(weapon_path, device='cpu', dnn=False, data=None, fp16=False)
weapon_model.eval()
weapon_model = AutoShape(weapon_model)

print(f"[Violence] 加载人员模型: {person_path}")
person_model = DetectMultiBackend(person_path, device='cpu', dnn=False, data=None, fp16=False)
person_model.eval()
person_model = AutoShape(person_model)

print("[Violence] 模型加载完成")

def detect_violence(image_path):
    img = cv2.imread(image_path)
    if img is None:
        print(f"[Violence] 无法读取图片: {image_path}")
        return {"weapons": 0, "persons": 0, "assault_risk": False}

    # 武器检测
    with torch.no_grad():
        weapon_results = weapon_model(image_path, size=640)
    weapon_dets = weapon_results.xyxy[0] if weapon_results.xyxy is not None and len(weapon_results.xyxy) > 0 else []
    weapon_count = len([d for d in weapon_dets if len(d) >= 5 and d[4] > 0.5])

    # 人员检测
    with torch.no_grad():
        person_results = person_model(image_path, size=640)
    person_dets = person_results.xyxy[0] if person_results.xyxy is not None and len(person_results.xyxy) > 0 else []
    person_count = len([d for d in person_dets if len(d) >= 5 and d[4] > 0.5])
    assault_risk = person_count > 5

    print(f"[Violence] Weapons: {weapon_count}, Persons: {person_count}, Assault Risk: {assault_risk}")
    
    return {
        "weapons": weapon_count,
        "persons": person_count,
        "assault_risk": assault_risk
    }