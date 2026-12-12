import type { AudioMessage, ImageMessage, RiskLevel, TextMessage, UnifiedMessage } from "./types";

const users = ["u_102", "u_204", "u_318", "u_441", "u_560", "u_778"];
const textSamples = [
  {
    content: "今晚 8 点发福利图，私聊我拿资源。",
    words: ["福利图", "私聊"],
    categories: ["广告类", "色情类"],
    level: "high" as RiskLevel,
    recommendation: "建议直接拦截并限制发送频率"
  },
  {
    content: "你这个人真恶心，滚出去。",
    words: ["恶心", "滚"],
    categories: ["辱骂类"],
    level: "medium" as RiskLevel,
    recommendation: "进入人工复核并做用户提醒"
  },
  {
    content: "这条消息是 OCR 提取的海报文案，含抽奖返现引导。",
    words: ["返现", "抽奖"],
    categories: ["广告类"],
    level: "medium" as RiskLevel,
    recommendation: "建议进入营销类队列"
  },
  {
    content: "普通闲聊：今晚一起开黑吗？",
    words: [],
    categories: [],
    level: "low" as RiskLevel,
    recommendation: "正常放行"
  }
];

function svgDataUri(title: string, bg: string, accent: string): string {
  const svg = `
    <svg xmlns="http://www.w3.org/2000/svg" width="640" height="360">
      <defs>
        <linearGradient id="g" x1="0" x2="1" y1="0" y2="1">
          <stop offset="0%" stop-color="${bg}" />
          <stop offset="100%" stop-color="#08101c" />
        </linearGradient>
      </defs>
      <rect width="100%" height="100%" fill="url(#g)" rx="24" />
      <rect x="32" y="32" width="576" height="296" rx="20" fill="none" stroke="${accent}" stroke-width="4" stroke-dasharray="12 10"/>
      <circle cx="126" cy="112" r="42" fill="${accent}" opacity="0.24"/>
      <circle cx="510" cy="258" r="58" fill="${accent}" opacity="0.18"/>
      <text x="48" y="192" fill="#f7fbff" font-family="Segoe UI, Microsoft YaHei" font-size="34" font-weight="700">${title}</text>
      <text x="48" y="236" fill="#8fa7c7" font-family="Segoe UI, Microsoft YaHei" font-size="18">Mock Preview / Audit Visualization</text>
    </svg>`;
  return `data:image/svg+xml;utf8,${encodeURIComponent(svg)}`;
}

function minutesAgo(minutes: number): string {
  return new Date(Date.now() - minutes * 60_000).toISOString();
}

function randomUser(index: number): string {
  return users[index % users.length];
}

function makeTextMessage(index: number, fromAudio = false): TextMessage {
  const sample = textSamples[index % textSamples.length];
  const level = sample.level;
  const score = level === "high" ? 0.91 : level === "medium" ? 0.7 : 0.12;
  const source = fromAudio ? "asr" : (["chat", "ocr", "chat"][index % 3] as "chat" | "ocr" | "asr");
  return {
    message_id: fromAudio ? `msg_audio_txt_${index}` : `msg_txt_${index}`,
    user_id: randomUser(index + 1),
    timestamp: minutesAgo(90 - index * 4),
    type: "text",
    status: "done",
    risk_level: level,
    risk_score: score,
    flag: level !== "low",
    tags: sample.categories,
    source,
    content: sample.content,
    sensitive_words: sample.words,
    categories: sample.categories,
    recommendation: sample.recommendation,
    source_ref: fromAudio ? `msg_audio_${index}` : undefined
  };
}

function makeImageMessage(index: number, fromAudio = false): ImageMessage {
  const nsfwScore = [0.18, 0.76, 0.44, 0.83, 0.36, 0.67][index % 6];
  const weaponCount = [0, 1, 0, 2, 1, 0][index % 6];
  const personCount = [1, 1, 2, 1, 0, 3][index % 6];
  const overlapRatio = [0.0, 0.08, 0.01, 0.12, 0.0, 0.03][index % 6];
  const centerDistanceRatio = [0.4, 0.07, 0.2, 0.05, 0.52, 0.16][index % 6];
  const violence = weaponCount > 0 && personCount > 0 && (centerDistanceRatio < 0.1 || overlapRatio > 0.05);
  const smokingCount = [0, 2, 1, 0, 3, 0][index % 6];
  const categories = [
    ...(nsfwScore > 0.7 ? ["色情"] : []),
    ...(smokingCount > 0 ? ["吸烟"] : []),
    ...(weaponCount > 0 ? ["武器存在"] : []),
    ...(violence ? ["暴力行为"] : [])
  ];
  const flag = categories.length > 0;
  const riskScore = Math.max(nsfwScore, violence ? 0.88 : 0, smokingCount > 0 ? 0.62 : 0, weaponCount > 0 ? 0.58 : 0.1);
  const riskLevel: RiskLevel = riskScore > 0.8 ? "high" : riskScore > 0.45 ? "medium" : "low";
  const title = fromAudio ? `语音派生图像 ${index}` : `图片样本 ${index}`;
  const original = svgDataUri(title, "#13233c", "#2fc7ff");
  return {
    message_id: fromAudio ? `msg_audio_img_${index}` : `msg_img_${index}`,
    user_id: randomUser(index + 2),
    timestamp: minutesAgo(100 - index * 5),
    type: "image",
    status: "done",
    risk_level: riskLevel,
    risk_score: Number(riskScore.toFixed(2)),
    flag,
    tags: categories,
    image_url: original,
    output_images: {
      original,
      smoking_annotated: svgDataUri(`${title} - 吸烟标注`, "#18331d", "#19c37d"),
      weapon_annotated: svgDataUri(`${title} - 武器标注`, "#34181e", "#ff5f56"),
      person_annotated: svgDataUri(`${title} - 人体标注`, "#1c2341", "#ffb020")
    },
    detection: {
      nsfw: { score: nsfwScore, flag: nsfwScore > 0.7 },
      violence: {
        weapon_count: weaponCount,
        person_count: personCount,
        center_distance_ratio: centerDistanceRatio,
        overlap_ratio: overlapRatio,
        flag: violence
      },
      smoking: {
        cigarette_count: smokingCount,
        flag: smokingCount > 0
      }
    },
    summary: {
      sensitive: flag,
      categories,
      recommendation: flag ? "建议人工复核并保留标注图" : "正常通过"
    },
    source: fromAudio ? "audio_waveform" : "upload"
  };
}

function makeAudioMessage(index: number): AudioMessage {
  const score = [0.26, 0.71, 0.63, 0.89, 0.18, 0.55][index % 6];
  const riskLevel: RiskLevel = score > 0.8 ? "high" : score > 0.45 ? "medium" : "low";
  const flag = riskLevel !== "low";
  return {
    message_id: `msg_audio_${index}`,
    user_id: randomUser(index),
    timestamp: minutesAgo(120 - index * 6),
    type: "audio",
    status: "done",
    risk_level: riskLevel,
    risk_score: score,
    flag,
    tags: flag ? (riskLevel === "high" ? ["语义异常", "辱骂"] : ["语速异常"]) : ["正常会话"],
    audio_url: `/static/audio/${index + 1}.wav`,
    duration: Number((3.8 + (index % 5) * 1.9).toFixed(1)),
    audio_result: {
      risk_score: score,
      risk_level: riskLevel,
      flag,
      confidence: Number((0.74 + (index % 4) * 0.06).toFixed(2)),
      transcript_preview: riskLevel === "high" ? "转写片段包含强烈辱骂与交易诱导。" : "转写片段语义基本稳定。"
    },
    derived_outputs: {
      image_message_id: `msg_audio_img_${index}`,
      text_message_id: `msg_audio_txt_${index}`
    },
    pipeline: [
      { step: "语音输入", status: "done", note: "聊天室语音采集完成" },
      { step: "语音检测", status: "done", note: flag ? "发现风险信号" : "未见异常" },
      { step: "派生图片", status: "done", note: "已生成波形图与截图" },
      { step: "转写文本", status: "done", note: "ASR 结果已入库" },
      { step: "综合判定", status: "done", note: flag ? "建议人工复核" : "自动通过" }
    ]
  };
}

export function createSeedMessages(): UnifiedMessage[] {
  const messages: UnifiedMessage[] = [];
  for (let i = 0; i < 6; i += 1) {
    const audio = makeAudioMessage(i);
    const image = makeImageMessage(i, true);
    const text = makeTextMessage(i, true);
    audio.chain_id = `chain_audio_${i}`;
    image.chain_id = `chain_audio_${i}`;
    text.chain_id = `chain_audio_${i}`;
    image.context_message_ids = [audio.message_id, text.message_id];
    text.context_message_ids = [audio.message_id, image.message_id];
    audio.context_message_ids = [image.message_id, text.message_id];
    messages.push(audio, image, text);
  }
  for (let i = 0; i < 12; i += 1) {
    messages.push(makeImageMessage(i + 8, false), makeTextMessage(i + 12, false));
  }
  return messages.sort((a, b) => +new Date(b.timestamp) - +new Date(a.timestamp));
}

export function createRealtimeMessage(sequence: number): UnifiedMessage {
  const mode = sequence % 3;
  if (mode === 0) {
    const message = makeTextMessage(sequence + 30, false);
    return { ...message, message_id: `msg_live_txt_${sequence}`, timestamp: new Date().toISOString() };
  }
  if (mode === 1) {
    const message = makeImageMessage(sequence + 30, false);
    return { ...message, message_id: `msg_live_img_${sequence}`, timestamp: new Date().toISOString() };
  }
  const message = makeAudioMessage(sequence + 30);
  return {
    ...message,
    message_id: `msg_live_audio_${sequence}`,
    timestamp: new Date().toISOString(),
    chain_id: `chain_live_audio_${sequence}`,
    context_message_ids: [`msg_live_audio_${sequence}_img`, `msg_live_audio_${sequence}_txt`]
  };
}
