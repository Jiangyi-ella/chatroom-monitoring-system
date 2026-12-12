// src/App.tsx

import { useEffect, useMemo, useState } from "react";
import {
  App as AntdApp,
  Badge,
  Col,
  List,
  Progress,
  Row,
  Segmented,
  Space,
  Statistic,
  Table,
  Tag,
  Typography,
  Switch,
  Button
} from "antd";
import { ThunderboltOutlined, ReloadOutlined , UserOutlined } from "@ant-design/icons";
import ReactECharts from "echarts-for-react";
import dayjs from "dayjs";
import { DashboardHeader } from "./components/DashboardHeader";
import { DetailDrawer } from "./components/DetailDrawer";
import { LiveFeedTable } from "./components/LiveFeedTable";
import { SectionCard } from "./components/SectionCard";
import type { AudioMessage, FiltersState, ImageMessage, TextMessage, UnifiedMessage } from "./types";
import {
  average,
  buildTrend,
  buildTypeRatio,
  filterMessages,
  formatTime,
  getAudioMessages,
  getCategoryColor,
  getImageMessages,
  getTextMessages,
  riskText,
  summarize,
  typeText
} from "./utils";

type FocusView = "all" | "text" | "image" | "audio";

type BackendStats = {
  date: string;
  total_tasks: number;
  text_tasks: number;
  audio_tasks: number;
  image_tasks: number;
  completed_tasks: number;
  failed_tasks: number;
  rumor_count: number;
  high_risk_media_count: number;
};

type BackendTextResult = {
  task_id: number;
  status: string;
  user_id?: string | null;
  input_text: string;
  normalized_text?: string | null;
  category?: string | null;
  is_rumor?: number | null;
  confidence?: number | null;
  review_action?: string | null;
  review_category?: string | null;
  hits: string[];
  created_at: string;
};

type BackendImageResult = {
  task_id: number;
  status: string;
  nsfw_score?: number | null;
  alert_level?: string | null;
  yolo_objects?: Record<string, unknown> | null;
  created_at: string;
  user_id?: string | null;
};

type BackendAudioResult = {
  task_id: number;
  status: string;
  deepfake_score?: number | null;
  alert_level?: string | null;
  raw_model_output?: Record<string, unknown> | null;
  created_at: string;
  user_id?: string | null;
  normalized_text?: string | null;   // 新增
  review_action?: string | null;     // 新增
  raw_json?: Record<string, unknown>;   // 添加这一行
};

type SnapshotPoint = {
  label: string;
  total: number;
  risky: number;
  text: number;
};

type BackendBannedUser = {
  user_id: number;
  username: string;
  high_risk_count: number;
  banned_at: string | null;
};

type BackendBannedUsersResponse = {
  total: number;
  items: BackendBannedUser[];
};


function previewSvg(title: string, bg: string, accent: string): string {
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
      <text x="48" y="182" fill="#f7fbff" font-family="Segoe UI, Microsoft YaHei" font-size="32" font-weight="700">${title}</text>
      <text x="48" y="228" fill="#8fa7c7" font-family="Segoe UI, Microsoft YaHei" font-size="18">Realtime Preview</text>
    </svg>`;
  return `data:image/svg+xml;utf8,${encodeURIComponent(svg)}`;
}

const initialFilters: FiltersState = {
  timeRange: "1h",
  userId: "",
  contentTypes: [],
  categories: [],
  riskLevels: []
};

function apiFetch<T>(path: string): Promise<T> {
  return fetch(path).then(async (response) => {
    const payload = await response.json().catch(() => ({}));
    if (!response.ok) {
      throw new Error((payload as { detail?: string }).detail || `HTTP ${response.status}`);
    }
    return payload as T;
  });
}

function normalizeBackendTimestamp(value: string): string {
  if (!value) return value;
  if (/[zZ]|[+-]\d{2}:\d{2}$/.test(value)) return value;
  return `${value}Z`;
}

function deriveSensitiveTokens(result: BackendTextResult): string[] {
  if (Array.isArray(result.hits) && result.hits.length > 0) {
    return result.hits.filter(Boolean).slice(0, 4);
  }
  const fallbackCategory = result.review_category || result.category;
  if (fallbackCategory && fallbackCategory !== "normal") {
    return [fallbackCategory];
  }
  return [];
}

function mapReviewActionToLevel(action?: string | null): "low" | "medium" | "high" {
  if (action === "block") return "high";
  if (action === "review") return "medium";
  return "low";
}

function mapReviewCategories(result: BackendTextResult): string[] {
  const category = result.review_category || result.category || "normal";
  const values: string[] = [];
  if (category === "pornography") values.push("色情类");
  if (category === "violence") values.push("暴力类");
  if (category === "political") values.push("涉政类");
  if (category === "scam") values.push("广告类");
  if (category === "profanity") values.push("辱骂类");
  if (category === "drugs") values.push("违禁类");
  if (values.length === 0 && (result.is_rumor || result.review_action === "review")) values.push("其他");
  return values;
}

function recommendationByAction(action?: string | null): string {
  if (action === "block") return "建议拦截并保留审计证据";
  if (action === "review") return "建议进入人工复核队列";
  return "自动通过";
}

function mapTextResult(result: BackendTextResult, index: number): TextMessage {
  const reviewAction = result.review_action || (result.is_rumor ? "review" : "pass");
  const categories = mapReviewCategories(result);
  const sensitiveWords = deriveSensitiveTokens(result);

  // 更优雅的 user_id 处理
  const userId = result.user_id?.trim();
  
  return {
    message_id: `text_task_${result.task_id}`,
    user_id: userId || `user_${result.task_id}`,  // 有真实用户ID就用，没有则用 task_id 作为标识
    // 或者更明确的占位符：
    // user_id: userId || "anonymous_user",
    // 或者根据不同场景：
    // user_id: userId || (index !== undefined ? `temp_user_${index}` : "unknown"),
    timestamp: normalizeBackendTimestamp(result.created_at),
    type: "text",
    status: result.status === "DONE" ? "done" : result.status === "RUNNING" ? "reviewing" : "pending",
    risk_level: mapReviewActionToLevel(reviewAction),
    risk_score:
      typeof result.confidence === "number"
        ? result.confidence
        : reviewAction === "block"
          ? 0.92
          : reviewAction === "review"
            ? 0.68
            : 0.18,
    flag: reviewAction !== "pass" || Boolean(result.is_rumor),
    tags: categories,
    source: "chat",
    content: result.input_text,
    sensitive_words: sensitiveWords,
    categories,
    recommendation: recommendationByAction(reviewAction),
    raw_json: result as unknown as Record<string, unknown>,
  };
}


function mapImageResult(result: BackendImageResult, index: number): ImageMessage {
  const nsfwScore = Number(result.nsfw_score ?? 0);
let objects: string[] = [];
const yoloRaw = result.yolo_objects;

if (yoloRaw) {
  try {
    // yolo_objects 是字符串，需要先 JSON 解析
    const parsed = typeof yoloRaw === 'string' ? JSON.parse(yoloRaw) : yoloRaw;
    objects = Array.isArray(parsed.objects) ? parsed.objects.map(String) : [];
  } catch (e) {
    console.error('解析 yolo_objects 失败:', e);
    objects = [];
  }
}
  const weaponCount = objects.filter((item) => /weapon|gun|knife|刀|枪/i.test(item)).length;
  const personCount = objects.filter((item) => /person|human|人体|人/i.test(item)).length;
  const cigaretteCount = objects.filter((item) => /smoke|cigarette|烟/i.test(item)).length;
  const violenceFlag = weaponCount > 0 && personCount > 0;
  const categories = [
    ...(nsfwScore > 0.7 ? ["色情"] : []),
    ...(cigaretteCount > 0 ? ["吸烟"] : []),
    ...(weaponCount > 0 ? ["武器存在"] : []),
    ...(violenceFlag ? ["暴力行为"] : [])
  ];
  const riskScore = Math.max(
    nsfwScore,
    violenceFlag ? 0.86 : 0,
    cigaretteCount > 0 ? 0.62 : 0,
    weaponCount > 0 ? 0.58 : 0.12
  );
  const alertLevel = result.alert_level || "LOW";
  const riskLevel = alertLevel === "HIGH" ? "high" : alertLevel === "MEDIUM" ? "medium" : "low";
  
 const imageUrl = `/api/v1/task/${result.task_id}/image`;
  
  return {
    message_id: `image_task_${result.task_id}`,
    user_id: result.user_id || `image_task_${result.task_id}`,
    timestamp: normalizeBackendTimestamp(result.created_at),
    type: "image",
    status: result.status === "DONE" ? "done" : result.status === "RUNNING" ? "reviewing" : "pending",
    risk_level: riskLevel,
    risk_score: Number(riskScore.toFixed(2)),
    flag: categories.length > 0 || String(result.alert_level || "").toUpperCase() === "HIGH",
    tags: categories,
    image_url: imageUrl,
    output_images: {
      original: imageUrl,
      smoking_annotated: imageUrl,
      weapon_annotated: imageUrl,
      person_annotated: imageUrl
    },
    detection: {
      nsfw: { score: nsfwScore, flag: nsfwScore > 0.7 },
      violence: {
        weapon_count: weaponCount,
        person_count: personCount,
        center_distance_ratio: violenceFlag ? 0.08 : 0.4,
        overlap_ratio: violenceFlag ? 0.08 : 0,
        flag: violenceFlag
      },
      smoking: {
        cigarette_count: cigaretteCount,
        flag: cigaretteCount > 0
      }
    },
    summary: {
      sensitive: categories.length > 0 || String(result.alert_level || "").toUpperCase() === "HIGH",
      categories,
      recommendation: categories.length > 0 ? "建议人工复核并查看标注图" : "自动通过"
    },
    source: "upload",
    raw_json: result as unknown as Record<string, unknown>
  };
}



function mapAudioResult(result: BackendAudioResult, index: number): AudioMessage {
  const deepfakeScore = Number(result.deepfake_score ?? 0);
  const confidence = Math.min(Math.max(deepfakeScore, 0), 1);

  // 获取语音伪造结果
  const verdict = result.raw_model_output?.detection?.verdict || 'bonafide';
  const isSpoof = verdict.toLowerCase() === 'spoof';
  // 获取文本审核结果（从顶层 review_action 或 raw_json 中取）
  const reviewAction = result.review_action || (result.raw_json as any)?.review_action || "pass";

  // 风险等级：伪造语音 → high；文本 review → medium；其他 → low
 // 风险等级：伪造语音 或 文本 block → high；文本 review → medium；其他 → low
  let risk_level: 'low' | 'medium' | 'high';
  let risk_score: number;
  if (isSpoof || reviewAction === 'block') {
      risk_level = 'high';
      risk_score = 0.9;
  } else if (reviewAction === 'review') {
      risk_level = 'medium';
      risk_score = 0.6;
  } else {
      risk_level = 'low';
      risk_score = 0.2;
  }

  // 转写文本（保持你原来的读取方式，比如从 result.normalized_text）
  const transcript = result.normalized_text || '暂无转写文本';

  // 标签（保持原有逻辑）
const tags = [
  ...(isSpoof ? ["伪造语音"] : []),
  ...(reviewAction === "block" ? ["转写违规"] : []),
  ...(reviewAction === "review" ? ["转写内容中风险"] : [])
];

  const flag = risk_level !== 'low';

  return {
    message_id: `audio_task_${result.task_id}`,
    user_id: result.user_id || `audio_task_${result.task_id}`,
    timestamp: normalizeBackendTimestamp(result.created_at),
    type: 'audio',
    status: result.status === 'DONE' ? 'done' : result.status === 'RUNNING' ? 'reviewing' : 'pending',
    risk_level,
    risk_score: Number(risk_score.toFixed(2)),
    flag,
    tags,
    audio_url: `/api/v1/task/${result.task_id}`,
    duration: Number((4 + (index % 5) * 1.6).toFixed(1)),
    audio_result: {
      risk_score: Number(risk_score.toFixed(2)),
      risk_level,
      flag,
      confidence: Number(confidence.toFixed(2)),
      transcript_preview: transcript,
    },
    derived_outputs: {},
    pipeline: [
      { step: '语音输入', status: 'done', note: '已接收音频任务' },
      { step: '伪造检测', status: 'done', note: `deepfake=${deepfakeScore.toFixed(2)}` },
      { step: '文本转写', status: 'done', note: transcript },
      { step: '综合判定', status: 'done', note: risk_level === 'high' ? "高风险音频" : (risk_level === 'medium' ? "中风险音频" : "正常") },
    ],
    raw_json: result as unknown as Record<string, unknown>,
  };
}

function compactTableLocale(emptyText: string) {
  return { emptyText };
}

export default function App() {
  const { message } = AntdApp.useApp();
  const [filters, setFilters] = useState<FiltersState>(initialFilters);
  const [focusView, setFocusView] = useState<FocusView>("all");
  const [selectedRecord, setSelectedRecord] = useState<UnifiedMessage>();
  const [autoRefresh, setAutoRefresh] = useState(true);
  const [lastRefresh, setLastRefresh] = useState(dayjs().format("HH:mm:ss"));
  const [now, setNow] = useState(dayjs().format("YYYY-MM-DD HH:mm:ss"));
  const [imageMessagesState, setImageMessagesState] = useState<ImageMessage[]>([]);
  const [audioMessagesState, setAudioMessagesState] = useState<AudioMessage[]>([]);
  const [backendStats, setBackendStats] = useState<BackendStats>({
    date: dayjs().format("YYYY-MM-DD"),
    total_tasks: 0,
    text_tasks: 0,
    audio_tasks: 0,
    image_tasks: 0,
    completed_tasks: 0,
    failed_tasks: 0,
    rumor_count: 0,
    high_risk_media_count: 0
  });
  const [textMessages, setTextMessages] = useState<TextMessage[]>([]);
  const [backendState, setBackendState] = useState<"ok" | "error" | "loading">("loading");
  const [statsHistory, setStatsHistory] = useState<SnapshotPoint[]>([]);
  const [bannedUsers, setBannedUsers] = useState<BackendBannedUser[]>([]);
  const [bannedUserTotal, setBannedUserTotal] = useState(0);


  useEffect(() => {
    const timer = window.setInterval(() => setNow(dayjs().format("YYYY-MM-DD HH:mm:ss")), 1000);
    return () => window.clearInterval(timer);
  }, []);

  const applyBackendSnapshot = (stats: BackendStats, recent: BackendTextResult[]) => {
    setStatsHistory((current) => {
      const next = [
        ...current,
        {
          label: dayjs().format("HH:mm:ss"),
          total: stats.total_tasks,
          risky: recent.filter((item) => (item.review_action || "pass") !== "pass" || item.is_rumor).length,
          text: stats.text_tasks
        }
      ].slice(-12);
      return next;
    });
  };

  const refreshBackend = async (silent = false) => {
    try {
      const [health, stats, recentText, recentImage, recentAudio, bannedUsersResp] = await Promise.all([
        apiFetch<{ status: string }>("/healthz"),
        apiFetch<BackendStats>("/api/v1/dashboard/stats"),
        apiFetch<BackendTextResult[]>("/api/v1/task/text/recent?limit=40"),
        apiFetch<BackendImageResult[]>("/api/v1/task/image/recent?limit=20"),
        apiFetch<BackendAudioResult[]>("/api/v1/task/audio/recent?limit=20"),
        apiFetch<BackendBannedUsersResponse>("http://127.0.0.1:8001/api/admin/banned-users?limit=50"),
      ]);
      setBannedUsers(bannedUsersResp.items ?? []);
      setBannedUserTotal(Number(bannedUsersResp.total ?? 0));
      setBackendState(health.status === "ok" ? "ok" : "error");
      setBackendStats(stats);
      setTextMessages(recentText.map(mapTextResult));
      setImageMessagesState(recentImage.map(mapImageResult));
      setAudioMessagesState(recentAudio.map(mapAudioResult));
      setLastRefresh(dayjs().format("HH:mm:ss"));
      applyBackendSnapshot(stats, recentText);
    } catch (error) {
      setBackendState("error");
      if (!silent) {
        message.error(`monitor_system 数据刷新失败: ${(error as Error).message}`);
      }
    }
  };

  useEffect(() => {
    void refreshBackend();
  }, []);

  useEffect(() => {
    if (!autoRefresh) return undefined;
    const timer = window.setInterval(() => {
      void refreshBackend(true);
    }, 6000);
    return () => window.clearInterval(timer);
  }, [autoRefresh]);

  const baseMessages = useMemo(
    () => [...textMessages, ...imageMessagesState, ...audioMessagesState],
    [textMessages, imageMessagesState, audioMessagesState]
  );
  const focusFilters = useMemo(() => {
    if (focusView === "all") return filters;
    return { ...filters, contentTypes: [focusView] };
  }, [filters, focusView]);

  const filteredMessages = useMemo(() => filterMessages(baseMessages, focusFilters), [baseMessages, focusFilters]);
  const summary = useMemo(() => summarize(filteredMessages), [filteredMessages]);
  const audioMessages = useMemo(() => getAudioMessages(filteredMessages), [filteredMessages]);
  const imageMessages = useMemo(() => getImageMessages(filteredMessages), [filteredMessages]);
  const filteredTextMessages = useMemo(() => getTextMessages(filteredMessages), [filteredMessages]);

  const relatedRecords = useMemo(() => {
    if (!selectedRecord) return [];
    const ids = new Set<string>(selectedRecord.context_message_ids ?? []);
    if (selectedRecord.type === "audio") {
      if (selectedRecord.derived_outputs.image_message_id) ids.add(selectedRecord.derived_outputs.image_message_id);
      if (selectedRecord.derived_outputs.text_message_id) ids.add(selectedRecord.derived_outputs.text_message_id);
    }
    if (selectedRecord.type === "text" && selectedRecord.source_ref) ids.add(selectedRecord.source_ref);
    return baseMessages.filter((item) => ids.has(item.message_id));
  }, [baseMessages, selectedRecord]);

  const highRiskUsers = useMemo(() => {
    const grouped = filteredTextMessages.reduce<Record<string, { userId: string; total: number; risky: number; blocked: number }>>((acc, item) => {
      const current = acc[item.user_id] ?? { userId: item.user_id, total: 0, risky: 0, blocked: 0 };
      current.total += 1;
      if (item.flag) current.risky += 1;
      if (item.risk_level === "high") current.blocked += 1;
      acc[item.user_id] = current;
      return acc;
    }, {});
    return Object.values(grouped)
      .sort((a, b) => b.blocked - a.blocked || b.risky - a.risky || b.total - a.total)
      .slice(0, 6);
  }, [filteredTextMessages]);

  const blockedUserDetails = useMemo(() => {
  const grouped = filteredTextMessages.reduce<Record<string, { userId: string; total: number; risky: number; blocked: number }>>(
    (acc, item) => {
      const current = acc[item.user_id] ?? { userId: item.user_id, total: 0, risky: 0, blocked: 0 };
      current.total += 1;
      if (item.flag) current.risky += 1;
      if (item.risk_level === "high") current.blocked += 1;
      acc[item.user_id] = current;
      return acc;
    },
    {}
  );

  return Object.values(grouped)
    .filter((item) => item.blocked > 0)
    .sort((a, b) => b.blocked - a.blocked || b.risky - a.risky || b.total - a.total);
}, [filteredTextMessages]);

// 总消息数（不受时间范围影响，只受视图类型影响）
const totalMessageCount = useMemo(() => {
  if (focusView === "text") return backendStats.text_tasks;
  if (focusView === "image") return backendStats.image_tasks;
  if (focusView === "audio") return backendStats.audio_tasks;
  return backendStats.total_tasks;
}, [backendStats, focusView]);

// 总风险命中（不受时间范围影响，只受视图类型影响）
const totalRiskCount = useMemo(() => {
  if (focusView === "text") {
    return textMessages.filter(msg => msg.flag).length;
  }
  if (focusView === "image") {
    return imageMessagesState.filter(msg => msg.flag).length;
  }
  if (focusView === "audio") {
    return audioMessagesState.filter(msg => msg.flag).length;
  }
  // 总览：所有类型的风险消息总和
  return textMessages.filter(msg => msg.flag).length + 
         imageMessagesState.filter(msg => msg.flag).length + 
         audioMessagesState.filter(msg => msg.flag).length;
}, [textMessages, imageMessagesState, audioMessagesState, focusView]);

// 总风险占比（不受时间范围影响）
const totalRiskRatio = useMemo(() => {
  if (totalMessageCount === 0) return 0;
  return (totalRiskCount / totalMessageCount) * 100;
}, [totalMessageCount, totalRiskCount]);

// 当前消息总数（受时间范围影响，通过 filters.timeRange 过滤）
const currentMessageTotal = useMemo(() => {
  return filteredMessages.length;
}, [filteredMessages]);

// // 当前风险命中（受时间范围影响）
// const currentRiskCount = useMemo(() => {
//   return summary.risky;
// }, [summary.risky]);

// // 当前风险占比（受时间范围影响）
// const currentRiskRatio = useMemo(() => {
//   return summary.ratio;
// }, [summary.ratio]);


  const manualRefresh = async () => {
    await refreshBackend();
    message.success("已刷新当前监控数据");
  };


  const overviewTrend = statsHistory.length >= 2
    ? statsHistory.map((item) => ({ label: item.label, total: item.total, risky: item.risky }))
    : buildTrend(filteredMessages);

  const typeRatio = buildTypeRatio(filteredMessages);

  const textCategoryCounts = ["色情类", "暴力类", "涉政类", "广告类", "辱骂类", "违禁类", "其他"].map((category) => ({
    name: category,
    value: filteredTextMessages.filter((item) => item.categories.includes(category)).length
  }));

  const imageCategoryCounts = ["色情", "吸烟", "武器存在", "暴力行为"].map((category) => ({
    name: category,
    value: imageMessages.filter((item) => item.summary.categories.includes(category)).length
  }));

  const imageTrendSeries = Array.from({ length: 8 }).map((_, index) => {
    const sample = imageMessages.slice(index, index + 3);
    return {
      label: `${8 - index}段`,
      avg: average(sample.map((item) => item.detection.nsfw.score)),
      smoke: sample.reduce((sum, item) => sum + item.detection.smoking.cigarette_count, 0)
    };
  });

  const audioTrend = buildTrend(audioMessages, "audio");

  const textTopWords = Object.entries(
    filteredTextMessages.flatMap((item) => item.sensitive_words).reduce<Record<string, number>>((acc, word) => {
      acc[word] = (acc[word] ?? 0) + 1;
      return acc;
    }, {})
  )
    .sort((a, b) => b[1] - a[1])
    .slice(0, 6)
    .map(([word, count]) => ({ word, count }));

  const compactLiveFeed = [...filteredMessages].sort((a, b) => new Date(b.timestamp).getTime() - new Date(a.timestamp).getTime()).slice(0, 8);
  const textRows = filteredTextMessages.slice(0, 8);
  const imageRows = imageMessages.slice(0, 8);
  const audioRows = audioMessages.slice(0, 8);

  const textColumns = [
    {
      title: "时间",
      dataIndex: "timestamp",
      width: 120,
      render: (value: string) => formatTime(value)
    },
    {
      title: "用户",
      dataIndex: "user_id",
      width: 100
    },
    {
      title: "内容",
      dataIndex: "content",
      ellipsis: true,
      render: (value: string) => <span className="line-clamp">{value}</span>
    },
    {
      title: "命中",
      width: 170,
      render: (_: unknown, record: UnifiedMessage) =>
        record.type === "text" ? (
          <Space size={[4, 4]} wrap>
            {record.sensitive_words.length === 0 ? (
              <Tag color="success">无</Tag>
            ) : (
              record.sensitive_words.slice(0, 3).map((word) => <Tag key={word}>{word}</Tag>)
            )}
          </Space>
        ) : null
    },
    {
      title: "等级",
      width: 90,
      render: (_: unknown, record: UnifiedMessage) =>
        record.type === "text" ? (
          <Tag color={record.risk_level === "high" ? "error" : record.risk_level === "medium" ? "warning" : "success"}>
            {riskText(record.risk_level)}
          </Tag>
        ) : null
    }
  ];

  const imageColumns = [
    {
      title: "时间",
      dataIndex: "timestamp",
      width: 120,
      render: (value: string) => formatTime(value)
    },
    {
      title: "缩略图",
      width: 96,
      render: (_: unknown, record: UnifiedMessage) =>
        record.type === "image" ? <img src={record.image_url} alt="" className="thumb-mini" /> : null
    },
    {
      title: "命中类别",
      render: (_: unknown, record: UnifiedMessage) =>
        record.type === "image" ? (
          <Space size={[4, 4]} wrap>
            {record.summary.categories.slice(0, 3).map((tag) => (
              <Tag key={tag} color={getCategoryColor(tag)}>
                {tag}
              </Tag>
            ))}
          </Space>
        ) : null
    },
      {
    title: "风险等级",
    width: 90,
    render: (_: unknown, record: UnifiedMessage) =>
      record.type === "image" ? (
        <Tag color={record.risk_level === "high" ? "error" : record.risk_level === "medium" ? "warning" : "success"}>
          {riskText(record.risk_level)}
        </Tag>
      ) : null
  },
    {
      title: "指标",
      width: 150,
      render: (_: unknown, record: UnifiedMessage) =>
        record.type === "image"
          ? `N ${record.detection.nsfw.score.toFixed(2)} / 武 ${record.detection.violence.weapon_count} / 烟 ${record.detection.smoking.cigarette_count}`
          : null
    }
  ];


  const audioColumns = [
  {
    title: "时间",
    dataIndex: "timestamp",
    width: 120,
    render: (value: string) => formatTime(value)
  },
  {
    title: "用户",
    dataIndex: "user_id",
    width: 90
  },
  {
    title: "时长",
    width: 80,
    render: (_: unknown, record: UnifiedMessage) =>
      record.type === "audio" ? `${record.duration}s` : null
  },
  {
    title: "命中类别",
    width: 120,
    render: (_: unknown, record: UnifiedMessage) =>
      record.type === "audio" ? (
        <Space size={[4, 4]} wrap>
          {record.tags.map((tag) => (
            <Tag key={tag} color={getCategoryColor(tag)}>
              {tag}
            </Tag>
          ))}
        </Space>
      ) : null
},
  {
    title: "结论",
    width: 90,
    render: (_: unknown, record: UnifiedMessage) =>
      record.type === "audio" ? (
        <Tag color={record.risk_level === "high" ? "error" : record.risk_level === "medium" ? "warning" : "success"}>
          {riskText(record.risk_level)}
        </Tag>
      ) : null
  },
  {
    title: "内容摘要",  // 改这里
    render: (_: unknown, record: UnifiedMessage) =>
      record.type === "audio" ? (
        <span className="line-clamp">{record.audio_result.transcript_preview}</span>
      ) : null
  }
];


  const commonAxisLabel = {
    color: "#8fa7c7",
    hideOverlap: true
  };

  const overviewOption = {
    title: { text: "实时风险走势", left: "left", textStyle: { color: "#d7e2f0", fontSize: 14 } },
    tooltip: { trigger: "axis" },
    legend: { top: 0, right: 0, textStyle: { color: "#9db2c8" } },
    grid: { left: 36, right: 16, top: 40, bottom: 30 },
    xAxis: { type: "category", data: overviewTrend.map((item) => item.label), axisLabel: commonAxisLabel },
    yAxis: { type: "value", axisLabel: commonAxisLabel },
    series: [
      {
        name: "总任务",
        type: "line",
        smooth: true,
        data: overviewTrend.map((item) => item.total),
        itemStyle: { color: "#25b3ff" }
      },
      {
        name: "风险命中",
        type: "line",
        smooth: true,
        data: overviewTrend.map((item) => item.risky),
        itemStyle: { color: "#ff5f56" }
      }
    ]
  };

  const renderWorkspace = () => {
    if (focusView === "text") {
      return (
        <Row gutter={[16, 16]}>
          <Col span={8}>
            <SectionCard title="文字风险趋势">
              <ReactECharts
                key={`text-trend-${focusView}`}
                style={{ height: 250 }}
                option={{
                  title: { text: "真实文本命中趋势", left: "left", textStyle: { color: "#d7e2f0", fontSize: 14 } },
                  tooltip: { trigger: "axis" },
                  grid: { left: 34, right: 14, top: 40, bottom: 30 },
                  xAxis: { type: "category", data: statsHistory.map((item) => item.label), axisLabel: commonAxisLabel },
                  yAxis: { type: "value", axisLabel: commonAxisLabel },
                  series: [
                    {
                      type: "line",
                      smooth: true,
                      data: statsHistory.map((item) => item.risky),
                      itemStyle: { color: "#ffb020" }
                    }
                  ]
                }}
              />
            </SectionCard>
          </Col>
          <Col span={8}>
            <SectionCard title="文字类别分布">
              <ReactECharts
                key={`text-category-dist-${focusView}`}
                style={{ height: 250 }}
                option={{
                  title: { text: "风险类别统计", left: "left", textStyle: { color: "#d7e2f0", fontSize: 14 } },
                  tooltip: { trigger: "axis" },
                  grid: { left: 50, right: 14, top: 40, bottom: 30 },
                  xAxis: { 
                    type: "category", 
                    data: textCategoryCounts.map((item) => item.name), 
                    axisLabel: { ...commonAxisLabel, interval: 0, rotate: 0 } 
                  },
                  yAxis: { type: "value", axisLabel: commonAxisLabel },
                  series: [{ 
                    type: "bar", 
                    data: textCategoryCounts.map((item) => item.value), 
                    itemStyle: { color: "#ffb020" } 
                  }]
                }}
              />
            </SectionCard>
          </Col>
          <Col span={24}>
            <SectionCard title="文字审核明细">
              <Table
                rowKey="message_id"
                columns={textColumns}
                dataSource={textRows}
                size="small"
                pagination={{ pageSize: 6 }}
                locale={compactTableLocale("暂无文字审核数据")}
                onRow={(record) => ({ onClick: () => setSelectedRecord(record) })}
              />
            </SectionCard>
          </Col>
        </Row>
      );
    }

    if (focusView === "image") {
      return (
        <Row gutter={[16, 16]}>
          <Col span={10}>
            <SectionCard title="图片风险分布">
              <ReactECharts
                key={`image-risk-dist-${focusView}`} 
                style={{ height: 250 }}
                option={{
                  title: { text: "图片风险类型", left: "left", textStyle: { color: "#d7e2f0", fontSize: 14 } },
                  tooltip: { trigger: "axis" },
                  grid: { left: 34, right: 14, top: 40, bottom: 34 },
                  xAxis: { type: "category", data: imageCategoryCounts.map((item) => item.name), axisLabel: { ...commonAxisLabel, interval: 0 } },
                  yAxis: { type: "value", axisLabel: commonAxisLabel },
                  series: [{ type: "bar", data: imageCategoryCounts.map((item) => item.value), itemStyle: { color: "#ff7a45" } }]
                }}
              />
            </SectionCard>
          </Col>
          <Col span={7}>
            <SectionCard title="NSFW 趋势">
              <ReactECharts
                key={`nsfw-trend-${focusView}`}
                style={{ height: 250 }}
                option={{
                  title: { text: "平均 NSFW", left: "left", textStyle: { color: "#d7e2f0", fontSize: 14 } },
                  tooltip: { trigger: "axis" },
                  grid: { left: 34, right: 14, top: 40, bottom: 30 },
                  xAxis: { type: "category", data: imageTrendSeries.map((item) => item.label), axisLabel: commonAxisLabel },
                  yAxis: { type: "value", min: 0, max: 1, axisLabel: commonAxisLabel },
                  series: [{ type: "line", smooth: true, data: imageTrendSeries.map((item) => Number(item.avg.toFixed(2))), itemStyle: { color: "#ff5f56" } }]
                }}
              />
            </SectionCard>
          </Col>
          <Col span={7}>
            <SectionCard title="命中缩略图">
              <div className="thumbnail-wall compact-wall">
                {imageRows.slice(0, 4).map((item) => (
                  <div key={item.message_id} className="thumb-card" onClick={() => setSelectedRecord(item)}>
                    <img src={item.image_url} alt={item.message_id} />
                    <div className="thumb-meta">
                      <div>{formatTime(item.timestamp)}</div>
                      <Space size={[4, 4]} wrap>
                        {item.summary.categories.slice(0, 2).map((tag) => (
                          <Tag key={tag} color={getCategoryColor(tag)}>
                            {tag}
                          </Tag>
                        ))}
                      </Space>
                    </div>
                  </div>
                ))}
              </div>
            </SectionCard>
          </Col>
          <Col span={24}>
            <SectionCard title="图片复核明细">
              <Table
                rowKey="message_id"
                columns={imageColumns}
                dataSource={imageRows}
                size="small"
                pagination={{ pageSize: 6 }}
                locale={compactTableLocale("暂无图片数据")}
                onRow={(record) => ({ onClick: () => setSelectedRecord(record) })}
              />
            </SectionCard>
          </Col>
        </Row>
      );
    }

    if (focusView === "audio") {
      return (
        <Row gutter={[16, 16]}>
          <Col span={10}>
            <SectionCard title="语音数量趋势">
              <ReactECharts
                key={`audio-trend-${focusView}`}
                style={{ height: 250 }}
                option={{
                  title: { text: "语音消息趋势", left: "left", textStyle: { color: "#d7e2f0", fontSize: 14 } },
                  tooltip: { trigger: "axis" },
                  grid: { left: 34, right: 14, top: 40, bottom: 30 },
                  xAxis: { type: "category", data: audioTrend.map((item) => item.label), axisLabel: commonAxisLabel },
                  yAxis: { type: "value", axisLabel: commonAxisLabel },
                  series: [{ type: "line", smooth: true, data: audioTrend.map((item) => item.total), itemStyle: { color: "#25b3ff" } }]
                }}
              />
            </SectionCard>
          </Col>
          <Col span={7}>
            <SectionCard title="语音结论分布">
              <ReactECharts
                key={`audio-pie-${focusView}`}
                style={{ height: 250 }}
                option={{
                  title: { text: "风险分布", left: "left", textStyle: { color: "#d7e2f0", fontSize: 14 } },
                  tooltip: { trigger: "item" },
                  legend: { bottom: 0, textStyle: { color: "#9db2c8" } },
                  series: [
                    {
                      type: "pie",
                      radius: ["45%", "70%"],
                      data: [
                        { name: "正常", value: audioMessages.filter((item) => item.risk_level === "low").length },
                        { name: "可疑", value: audioMessages.filter((item) => item.risk_level === "medium").length },
                        { name: "高风险", value: audioMessages.filter((item) => item.risk_level === "high").length }
                      ],
                      color: ["#19c37d", "#ffb020", "#ff5f56"]
                    }
                  ]
                }}
              />
            </SectionCard>
          </Col>

          <Col span={24}>
            <SectionCard title="语音审核明细">
              <Table
                rowKey="message_id"
                columns={audioColumns}
                dataSource={audioRows}
                size="small"
                pagination={{ pageSize: 6 }}
                locale={compactTableLocale("暂无语音数据")}
                onRow={(record) => ({ onClick: () => setSelectedRecord(record) })}
              />
            </SectionCard>
          </Col>
        </Row>
      );
    }


    return (
      <Row gutter={[16, 16]}>
        <Col span={15}>
          <SectionCard title="实时风险走势">
            <ReactECharts
              key={`overview-trend-${focusView}`}
              option={overviewOption} style={{ height: 270 }} />
          </SectionCard>
        </Col>

        <Col span={9}>
          <SectionCard title="内容占比">
            <div style={{ marginBottom: 14 }}>
              {typeRatio.map((item) => {
                const total = Math.max(typeRatio.reduce((sum, current) => sum + current.value, 0), 1);
                const percent = Math.round((item.value / total) * 100);
                const color =
                  item.name === "语音" ? "#5470c6" : item.name === "图片" ? "#91cc75" : "#fac858";

                return (
                  <div key={item.name} className="ratio-row">
                    <div className="ratio-label">
                      <span>{item.name}</span>
                      <span>{item.value}</span>
                    </div>
                    <Progress percent={percent} showInfo={false} strokeColor={color} trailColor="rgba(255,255,255,0.08)" />
                  </div>
                );
              })}
            </div>
          </SectionCard>
        </Col>

        <Col span={24}>
          <SectionCard title="已封号数量及详情">
            <div style={{ marginBottom: 14 }}>
              <Statistic title="已封号数量" value={bannedUserTotal} valueStyle={{ color: "#ff4d4f" }} />
            </div>

            <Table
              dataSource={bannedUsers}
              rowKey="user_id"
              size="small"
              pagination={{ 
                pageSize: 10, 
                showSizeChanger: true,
                showTotal: (total) => `共 ${total} 条`
              }}
              locale={compactTableLocale("暂无封号详情")}
              columns={[
                {
                  title: "用户名",
                  dataIndex: "username",
                  render: (text: string, record: BackendBannedUser) => (
                    <Space>
                      <UserOutlined style={{ color: "#ff4d4f" }} />
                      <span>{text}</span>
                      <Tag color="error">已封号</Tag>
                    </Space>
                  )
                },
                {
                  title: "高风险次数",
                  dataIndex: "high_risk_count",
                  width: 120
                },
                {
                  title: "封禁时间",
                  dataIndex: "banned_at",
                  width: 200,
                  render: (value: string | null) => 
                    value 
                      ? dayjs(normalizeBackendTimestamp(value)).format("YYYY-MM-DD HH:mm:ss")
                      : "-"
                }
              ]}
            />
          </SectionCard>
        </Col>

        <Col span={24}>
          <SectionCard title="实时消息流">
            <LiveFeedTable messages={compactLiveFeed} onOpenDetail={() => undefined} />
          </SectionCard>
        </Col>
      </Row>
    );
  };

return (
  <div className="page-shell compact-shell">
    <DashboardHeader
      now={now}
      timeRange={filters.timeRange}
      autoRefresh={autoRefresh}
      lastRefresh={lastRefresh}
      onRangeChange={(value) => setFilters((current) => ({ ...current, timeRange: value }))}
      onRefresh={() => void manualRefresh()}
      onAutoRefreshChange={setAutoRefresh}
    />

    <Row gutter={[12, 12]} style={{ marginTop: 16 }}>
      <Col span={4}>
        <div className="metric-card compact-metric">
          <Statistic title="总消息数" value={totalMessageCount} />
        </div>
      </Col>
      <Col span={4}>
        <div className="metric-card compact-metric">
          <Statistic title="总风险命中" value={totalRiskCount} valueStyle={{ color: "#ff7a45" }} />
        </div>
      </Col>
      <Col span={4}>
        <div className="metric-card compact-metric">
          <Statistic title="总风险占比" value={totalRiskRatio} precision={1} suffix="%" />
        </div>
      </Col>
      <Col span={4}>
        <div className="metric-card compact-metric">
          <Statistic title="当前消息总数" value={currentMessageTotal} />
        </div>
      </Col>
      <Col span={4}>
        <div className="metric-card compact-metric">
          <Statistic title="风险命中" value={summary.risky} valueStyle={{ color: "#ff7a45" }} />
        </div>
      </Col>
      <Col span={4}>
        <div className="metric-card compact-metric">
          <Statistic title="风险占比" value={summary.ratio} precision={1} suffix="%" />
        </div>
      </Col>
    </Row>
      

    <div className="glass-panel workspace-toolbar">
      <Space wrap style={{ width: '100%', justifyContent: 'space-between' }}>
        <Segmented
          value={focusView}
          options={[
            { label: "总览", value: "all" },
            { label: "文字", value: "text" },
            { label: "图片", value: "image" },
            { label: "语音", value: "audio" }
          ]}
          onChange={(value) => setFocusView(value as FocusView)}
        />
        <Segmented
          value={filters.timeRange}
          options={[
            { label: "5分钟", value: "5m" },
            { label: "1小时", value: "1h" },
            { label: "24小时", value: "24h" }
          ]}
          onChange={(value) => setFilters((current) => ({ ...current, timeRange: value as "5m" | "1h" | "24h" }))}
        />
      </Space>
    </div>

    <div style={{ marginTop: 16 }}>{renderWorkspace()}</div>

    <DetailDrawer
      open={Boolean(selectedRecord)}
      record={selectedRecord}
      relatedRecords={relatedRecords}
      onClose={() => setSelectedRecord(undefined)}
    />
  </div>
);
}