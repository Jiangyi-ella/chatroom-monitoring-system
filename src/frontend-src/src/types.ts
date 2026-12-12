export type ContentType = "audio" | "image" | "text";
export type RiskLevel = "low" | "medium" | "high";
export type AuditStatus = "pending" | "reviewing" | "done";
export type TextSource = "chat" | "ocr" | "asr";

export interface BaseMessage {
  message_id: string;
  user_id: string;
  timestamp: string;
  type: ContentType;
  status: AuditStatus;
  risk_level: RiskLevel;
  risk_score: number;
  flag: boolean;
  tags: string[];
  chain_id?: string;
  context_message_ids?: string[];
  raw_json?: Record<string, unknown>;
}

export interface AudioMessage extends BaseMessage {
  type: "audio";
  audio_url: string;
  duration: number;
  audio_result: {
    risk_score: number;
    risk_level: RiskLevel;
    flag: boolean;
    confidence: number;
    transcript_preview: string;
  };
  derived_outputs: {
    image_message_id?: string;
    text_message_id?: string;
  };
  pipeline: Array<{
    step: string;
    status: "done" | "running" | "waiting";
    note: string;
  }>;
}

export interface ImageMessage extends BaseMessage {
  type: "image";
  image_url: string;
  output_images: {
    original: string;
    smoking_annotated: string;
    weapon_annotated: string;
    person_annotated: string;
  };
  detection: {
    nsfw: {
      score: number;
      flag: boolean;
    };
    violence: {
      weapon_count: number;
      person_count: number;
      center_distance_ratio: number;
      overlap_ratio: number;
      flag: boolean;
    };
    smoking: {
      cigarette_count: number;
      flag: boolean;
    };
  };
  summary: {
    sensitive: boolean;
    categories: string[];
    recommendation: string;
  };
  source: "upload" | "audio_waveform" | "ocr_screenshot";
}

export interface TextMessage extends BaseMessage {
  type: "text";
  source: TextSource;
  content: string;
  sensitive_words: string[];
  categories: string[];
  recommendation: string;
  source_ref?: string;
}

export type UnifiedMessage = AudioMessage | ImageMessage | TextMessage;

export interface FiltersState {
  timeRange: "5m" | "1h" | "24h";
  userId: string;
  contentTypes: ContentType[];
  categories: string[];
  riskLevels: RiskLevel[];
}
