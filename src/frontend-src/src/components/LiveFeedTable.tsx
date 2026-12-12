import { Space, Table, Tag } from "antd";
import type { ColumnsType } from "antd/es/table";
import type { UnifiedMessage } from "../types";
import { formatTime, getCategoryColor, riskText, typeText } from "../utils";

interface LiveFeedTableProps {
  messages: UnifiedMessage[];
}

export function LiveFeedTable({ messages }: LiveFeedTableProps) {
  const columns: ColumnsType<UnifiedMessage> = [
    { title: "时间", dataIndex: "timestamp", width: 120, render: (value: string) => formatTime(value) },
    { title: "用户", dataIndex: "user_id", width: 92 },
    { title: "类型", dataIndex: "type", width: 76, render: (value) => <Tag color="blue">{typeText(value)}</Tag> },
    {
      title: "风险等级",
      dataIndex: "risk_level",
      width: 88,
      render: (value) => <Tag color={value === "high" ? "error" : value === "medium" ? "warning" : "success"}>{riskText(value)}</Tag>
    },
    {
      title: "命中标签",
      width: 180,
      render: (_, record) => (
        <Space size={[4, 4]} wrap>
          {(record.type === "text" ? record.categories : record.tags).slice(0, 2).map((tag) => (
            <Tag key={tag} color={getCategoryColor(tag)}>
              {tag}
            </Tag>
          ))}
        </Space>
      )
},
    {
      title: "内容摘要",
      render: (_, record) => {
        if (record.type === "text") return <span className="line-clamp">{record.content}</span>;
        if (record.type === "image") return <span>NSFW {record.detection.nsfw.score.toFixed(2)} / 武器 {record.detection.violence.weapon_count}</span>;
        return <span>{record.audio_result.transcript_preview}</span>;
      }
    }
  ];

  return (
    <Table
      rowKey="message_id"
      columns={columns}
      dataSource={messages}
      size="small"
      pagination={{ pageSize: 6 }}
      rowClassName={(record) => (record.flag ? "risk-row" : "normal-row")}
    />
  );
}