import { Badge, Button, Segmented, Space, Switch, Tag, Typography } from "antd";
import { ClockCircleOutlined, ReloadOutlined, ThunderboltOutlined } from "@ant-design/icons";

interface DashboardHeaderProps {
  now: string;
  timeRange: "5m" | "1h" | "24h";
  autoRefresh: boolean;
  lastRefresh: string;
  onRangeChange: (value: "5m" | "1h" | "24h") => void;
  onRefresh: () => void;
  onAutoRefreshChange: (checked: boolean) => void;
}

export function DashboardHeader(props: DashboardHeaderProps) {
  const { Title, Text } = Typography;
  return (
    <div className="dashboard-header glass-panel" style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'nowrap', gap: '24px' }}>
      <div style={{ flexShrink: 0 }}>
        <Space align="center" size={14}>
          <div className="signal-dot" />
          <Title level={2} style={{ margin: 0, whiteSpace: 'nowrap' }}>
            聊天室内容安全监控面板
          </Title>
          <Tag color="processing">实时风控大屏</Tag>
        </Space>
        <Space size={18} style={{ marginTop: 10 }}>
          <Text type="secondary">
            <ClockCircleOutlined /> 当前时间 {props.now}
          </Text>
          <Badge status="processing" text="在线状态：采集中" />
          <Text type="secondary">刷新状态：{props.lastRefresh}</Text>
        </Space>
      </div>
      <div style={{ flexShrink: 0, marginLeft: 'auto' }}>
        <Space align="center" size={16} style={{ flexWrap: 'nowrap' }}>
          <Space size={8} wrap={false}>
            <ThunderboltOutlined />
            <span style={{ whiteSpace: 'nowrap' }}>自动刷新</span>
            <Switch checked={props.autoRefresh} onChange={props.onAutoRefreshChange} />
          </Space>
          <Button type="primary" icon={<ReloadOutlined />} onClick={props.onRefresh}>
            刷新
          </Button>
        </Space>
      </div>
    </div>
  );
}