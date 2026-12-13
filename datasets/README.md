# 数据集

原始图像数据集体积大、且受第三方许可约束，**不随仓库分发**。本目录只留这份说明，不放图像本体，也不放清洗脚本——仓库只保留推理链路，训练与数据加工属于一次性工作，代码在项目归档里另有留存，不随本仓库发布。

只想验证系统能跑，不用看这里 —— 用 [`../samples/`](../samples/README.md) 里的 3 张图 / 2 段语音 / 4 条文本即可。

## 数据规模

| 数据集 | 类别 | 正样本 | 负样本 | 用途 |
| --- | --- | --- | --- | --- |
| cigarette（v1 / v3） | cigarette | 1 885 | 1 845 | 吸烟检测主训练集 |
| weapon | gun / knife | 4 206 | 2 449 | 武器检测主训练集 |
| CigDet | cigarette | 补充 | — | 扩充吸烟正样本 |
| OD-WeaponDetection | — | — | 抽取 | 提供无武器负样本 |
| 自采负样本 | — | — | 白纸 / 房屋 / 条纹 / 牙刷 / 笔 | 抑制误报，尤其针对「笔被误判为刀」 |

正负比例刻意接近 1:1：上线后负样本远多于正样本，只用正样本训练会让阈值偏松、误报偏高。

## 来源与许可

| 数据集 | 来源 | 许可 |
| --- | --- | --- |
| cigarette | Roboflow Universe `study-iksue/cigarette-7yeus` | CC BY 4.0 |
| weapon | Roboflow `thesis-gun-knife` 等公开检测集 | 以各集页面声明为准 |
| CigDet / OD-WeaponDetection / Sohas | 公开武器与吸烟检测集 | 同上 |

**二次分发训练集前请自行核对各集许可。**

## 目录约定

训练时按下面的结构摆放，`data.yaml` 里的 `path` / `train` / `val` 与之对应，解压到别处时改这几行即可：

```
datasets/
├── cigarette_dataset/
│   ├── train/images | labels
│   ├── valid/images | labels
│   └── test/images  | labels
├── weapon_dataset/
│   ├── train/images | labels
│   └── valid/images | labels
└── raw/                       # 各数据源解压后的原始目录
```

## 怎么复现训练

仓库不含 YOLOv5 训练脚本，也不含训练配置。若要重新训练：把数据按上面结构摆好，用上游 [Ultralytics YOLOv5](https://github.com/ultralytics/yolov5) 的 `train.py` 自己写一份 data.yaml 指向该目录，产出的 `best.pt` 改名后放进 `weights/` 覆盖同名文件即可 —— 加载点在 `src/models/smoking_detector.py` 与 `src/models/violence_detector.py`。

当前上线权重实测指标：武器 mAP50 0.928 / P 0.870 / R 0.839，吸烟 mAP50 0.846 / P 0.869 / R 0.781。
