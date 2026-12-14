# YOLOv5（推理子集）

这里是 [ultralytics/yolov5](https://github.com/ultralytics/yolov5) 的 **裁剪副本**，只保留 `DetectMultiBackend` + `AutoShape` 加载 `.pt` 权重并做前向推理所需的文件，共 16 个：

```
LICENSE
export.py                 # DetectMultiBackend 通过它加载 checkpoint
models/{__init__,common,experimental,yolo}.py
utils/{__init__,activations,augmentations,autoanchor,dataloaders,downloads,general,metrics,plots,torch_utils}.py
```

已移除的内容：`train.py`、`val.py`、`detect.py`、`hubconf.py`、`benchmarks.py`、`classify/`、`segment/`、`data/*.yaml`、`runs/`、`requirements.txt` 等训练与导出辅助文件。

本仓库只用它做推理（`src/models/violence_detector.py`、`src/models/smoking_detector.py`），依赖统一由仓库根 `requirements.txt` 提供。若要重新训练模型，请拉取上游完整仓库覆盖本目录：

```bash
git clone https://github.com/ultralytics/yolov5
```

许可与版权归上游作者所有，见本目录 `LICENSE`（AGPL-3.0）。
