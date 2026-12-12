import dayjs from "dayjs";
import type { AudioMessage, ContentType, FiltersState, ImageMessage, RiskLevel, TextMessage, UnifiedMessage } from "./types";

const RANGE_MINUTES: Record<FiltersState["timeRange"], number> = {
  "5m": 5,
  "1h": 60,
  "24h": 1440
};

const CATEGORY_COLORS: Record<string, string> = {
  色情: "#ff5f56",
  吸烟: "#ffb020",
  武器存在: "#25b3ff",
  暴力行为: "#ff7a45",
  广告类: "#ffb020",
  辱骂类: "#ff5f56",
  涉政类: "#9b8cff",
  暴力类: "#ff7a45",
  伪造语音: "#ff5f56",
  转写违规: "#ffb020"
};

export function getCategoryColor(category: string): string {
  return CATEGORY_COLORS[category] ?? "#19c37d";
}

export function riskText(level: RiskLevel): string {
  return level === "high" ? "高风险" : level === "medium" ? "中风险" : "低风险";
}

export function typeText(type: ContentType): string {
  return type === "audio" ? "语音" : type === "image" ? "图片" : "文字";
}

export function statusText(status: UnifiedMessage["status"]): string {
  return status === "pending" ? "待审核" : status === "reviewing" ? "审核中" : "已审核";
}

export function filterMessages(messages: UnifiedMessage[], filters: FiltersState): UnifiedMessage[] {
  const start = dayjs().subtract(RANGE_MINUTES[filters.timeRange], "minute");
  return messages.filter((message) => {
    const inRange = dayjs(message.timestamp).isAfter(start);
    const userMatch = !filters.userId || message.user_id.toLowerCase().includes(filters.userId.toLowerCase());
    const typeMatch = filters.contentTypes.length === 0 || filters.contentTypes.includes(message.type);
    const riskMatch = filters.riskLevels.length === 0 || filters.riskLevels.includes(message.risk_level);
    const categoryPool = message.type === "text" ? message.categories : message.tags;
    const categoryMatch =
      filters.categories.length === 0 ||
      filters.categories.some((category) => categoryPool.includes(category));
    return inRange && userMatch && typeMatch && riskMatch && categoryMatch;
  });
}

export function summarize(messages: UnifiedMessage[]) {
  const total = messages.length;
  const done = messages.filter((item) => item.status === "done").length;
  const pending = messages.filter((item) => item.status !== "done").length;
  const risky = messages.filter((item) => item.flag).length;
  const ratio = total === 0 ? 0 : (risky / total) * 100;
  const alertLevel = risky > 12 ? "高" : risky > 6 ? "中" : "低";
  return {
    total,
    done,
    pending,
    risky,
    ratio,
    alertLevel,
    typeCount: {
      audio: messages.filter((item) => item.type === "audio").length,
      image: messages.filter((item) => item.type === "image").length,
      text: messages.filter((item) => item.type === "text").length
    }
  };
}

export function buildTrend(messages: UnifiedMessage[], type?: ContentType) {
  const buckets = Array.from({ length: 12 }).map((_, index) => ({
    label: dayjs().subtract((11 - index) * 5, "minute").format("HH:mm"),
    total: 0,
    risky: 0
  }));
  messages.forEach((message) => {
    if (type && message.type !== type) return;
    const diff = dayjs().diff(dayjs(message.timestamp), "minute");
    if (diff < 0 || diff > 60) return;
    const bucket = buckets[11 - Math.floor(diff / 5)];
    if (!bucket) return;
    bucket.total += 1;
    if (message.flag) bucket.risky += 1;
  });
  return buckets;
}

export function buildTypeRatio(messages: UnifiedMessage[]) {
  const summary = summarize(messages);
  return [
    { name: "语音", value: summary.typeCount.audio },
    { name: "图片", value: summary.typeCount.image },
    { name: "文字", value: summary.typeCount.text }
  ];
}

export function getAudioMessages(messages: UnifiedMessage[]): AudioMessage[] {
  return messages.filter((item): item is AudioMessage => item.type === "audio");
}

export function getImageMessages(messages: UnifiedMessage[]): ImageMessage[] {
  return messages.filter((item): item is ImageMessage => item.type === "image");
}

export function getTextMessages(messages: UnifiedMessage[]): TextMessage[] {
  return messages.filter((item): item is TextMessage => item.type === "text");
}

export function average(values: number[]): number {
  return values.length === 0 ? 0 : values.reduce((sum, value) => sum + value, 0) / values.length;
}

export function formatTime(timestamp: string): string {
  return dayjs(timestamp).format("MM-DD HH:mm:ss");
}
