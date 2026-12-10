import sys
import os
import torch
import cv2

_current_dir = os.path.dirname(os.path.abspath(__file__))
_repo_root = os.path.dirname(os.path.dirname(_current_dir))  # src/models -> 仓库根
_yolov5_path = os.path.join(_repo_root, 'third_party', 'yolov5')
_yolov5_parent = os.path.join(_repo_root, 'third_party')
_model_path = os.path.join(_repo_root, 'weights', 'smoking.pt')

# 让 `import yolov5` 与 yolov5 内部的 `from utils.*` 绝对导入都能解析
for _p in (_yolov5_path, _yolov5_parent):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from yolov5.models.common import DetectMultiBackend, AutoShape

os.makedirs(os.path.join(_repo_root, "output"), exist_ok=True)

print(f"[Smoking] 加载模型: {_model_path}")
model = DetectMultiBackend(_model_path, device='cpu', dnn=False, data=None, fp16=False)
model.eval()
model = AutoShape(model)
print("[Smoking] 模型加载完成")

def detect_smoking(image_path):
    img = cv2.imread(image_path)
    if img is None:
        print(f"[Smoking] 无法读取图片: {image_path}")
        return {"detected": 0, "flag": False}

    with torch.no_grad():
        results = model(image_path, size=640)

    detections = results.xyxy[0] if len(results.xyxy) > 0 else []
    valid = []
    for det in detections:
        x1, y1, x2, y2, conf, cls = det
        if conf > 0.5 and x2 > x1 and y2 > y1:
            valid.append(det)

    detected = len(valid) > 0
    count = len(valid)

    print(f"[Smoking] Detected: {count} objects, Flag: {detected}")

    return {
        "detected": count,
        "flag": detected
    }