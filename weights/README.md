# 模型权重

运行时实际加载的三个权重（均已随仓库提供，克隆即可跑）：

| 文件 | 用途 | 加载位置 |
| --- | --- | --- |
| `weapon.pt` | 武器（枪支 / 刀具）检测 | `src/models/violence_detector.py` |
| `smoking.pt` | 吸烟行为检测 | `src/models/smoking_detector.py` |
| `yolov5s.pt` | 人员检测（COCO 预训练） | `src/models/violence_detector.py` |

三者均为 YOLOv5 格式，直接由 `third_party/yolov5/models/common.py` 的 `DetectMultiBackend` 加载，无需 ultralytics 包。

## 判定口径

权重在 CPU 上推理，输入尺寸 640，置信度阈值 0.5。吸烟模型输出目标计数并给出 `flag`；`violence_detector.py` 实际只做两件事——武器计数与人数计数（人数 > 5 时置 `assault_risk` 旗标，仅作人数阈值启发式，**不做暴力行为分类**）。这些结果与 NSFW 分数一起，由 `src/app/services/my_image_audit.py` 汇总成 `alert_level`。
