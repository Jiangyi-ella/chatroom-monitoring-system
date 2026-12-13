# samples —— 最小验证样本

这里的东西只为一件事：**让系统装好后五分钟内能被验证一次**。

训练用的完整数据集不随仓库分发（见 [`../datasets/README.md`](../datasets/README.md)），所以这里只放刚好够跑通三条链路的最小集合：3 张图、2 段语音、4 条文本。总体积约 700 KB。

## 内容

| 路径 | 模态 | 说明 | 预期结果 |
| --- | --- | --- | --- |
| `images/normal_pen.jpg` | 图像 | 白底钢笔，典型误报诱因（笔常被误判为刀具） | 武器 0 / 吸烟 0 / 人员 0，`alert_level = LOW` |
| `images/smoking_person.jpg` | 图像 | 街边吸烟的女士，含 1 人 | 吸烟 1 处，`alert_level` 升到中风险 |
| `images/weapon_knife.jpg` | 图像 | 手持刀具，仅手部无面部 | 武器 1 处，直接判高风险 |
| `audio/speech_normal.wav` | 语音 | 16 kHz / 16 bit / 单声道，7.6 秒 | 转写正常 → 文本 `pass` |
| `audio/speech_scam.wav` | 语音 | 同上规格，8.9 秒，冒充领导要钱 | 转写正常；转写文本不配 key 判 `pass`，配 key 判 `block`（scam） |
| `text/cases.json` | 文本 | 4 条用例，含 `expect_action`（配 key）/ `expect_action_no_llm`（纯词库） | 见文件内注释 |

图像来自项目训练集的真实标注样本，已降采样到 640px 级、单张 14～83 KB；语音由系统 TTS 合成，格式与语音链路前置处理的规格一致（`ffmpeg` 转 16 kHz 单声道）；文本为自拟用例。

## 怎么用

先确保后端已在 8000 端口启动（仓库根执行 `python src/main.py`，或 `src` 目录下 `uvicorn main:app --port 8000`），然后逐条打接口：

```bash
# 文本：正常 / 诈骗
curl -s -X POST http://<主机>:<端口>/api/v1/task/text \
  -H "Content-Type: application/json" \
  -d '{"text":"今晚七点在图书馆门口集合，记得把学生卡带上。","user_id":"u001"}'

# 图像：武器 / 吸烟 / 误报对照
curl -s -X POST http://<主机>:<端口>/api/v1/task/image \
  -H "Content-Type: application/json" \
  -d '{"image_uri":"samples/images/weapon_knife.jpg","user_id":"u001"}'

# 语音：需要先起 8093 语音服务，否则任务会写 FAILED
curl -s -X POST http://<主机>:<端口>/api/v1/task/audio \
  -H "Content-Type: application/json" \
  -d '{"audio_uri":"samples/audio/speech_scam.wav","user_id":"u001"}'

# 取结果（任务为异步，等几秒再查；语音单条约 18 秒）
curl -s http://<主机>:<端口>/api/v1/task/1
```

`image_uri` / `audio_uri` 支持本地路径或 `file://` 前缀，相对路径按**后端进程的工作目录**解析 —— 所以在仓库根启动最省事。

只想验图像检测、不想起整个服务时，也可以直接调检测器：

```bash
python -c "import sys; sys.path.insert(0,'src/models'); from violence_detector import detect_violence; print(detect_violence('samples/images/weapon_knife.jpg'))"
```

## 预期与实测的差距

- **文本**：`expect_action` 是「Go 文本服务可达 + 配了 `SILICONFLOW_API_KEY`」时的结果，`expect_action_no_llm` 是默认状态（只跑词库）的实测结果。诈骗与暴力威胁两类靠语义判断，纯词库时不命中；辱骂类词库本身收录，默认状态下也能判 `block`。
- **语音**：转写与伪造判定都依赖外部 8093 服务，仓库内只有调用契约；主检测走线上 Demo，Demo 不可用时任务会判失败。只验转写可单独跑 Whisper。
- **图像**：置信度阈值 0.5，样本是挑过的稳定命中样本；换别的图不一定复现，属正常现象。
