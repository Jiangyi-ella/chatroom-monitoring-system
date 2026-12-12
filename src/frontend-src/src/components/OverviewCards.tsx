import { Alert, Col, Progress, Row, Statistic, Tag } from "antd";

interface OverviewCardsProps {
  total: number;
  pending: number;
  done: number;
  risky: number;
  ratio: number;
  alertLevel: string;
  onCategoryClick: (category: string) => void;
}

export function OverviewCards(props: OverviewCardsProps) {
  const levelColor = props.alertLevel === "高" ? "error" : props.alertLevel === "中" ? "warning" : "success";
  return (
    <div>
      <Row gutter={[16, 16]}>
        <Col span={4}><div className="metric-card"><Statistic title="总消息数" value={props.total} /></div></Col>
        <Col span={4}><div className="metric-card"><Statistic title="待审核数" value={props.pending} /></div></Col>
        <Col span={4}><div className="metric-card"><Statistic title="已审核数" value={props.done} /></div></Col>
        <Col span={4}><div className="metric-card metric-card-risk"><Statistic title="命中风险数" value={props.risky} valueStyle={{ color: "#ff7a45" }} /></div></Col>
        <Col span={4}>
          <div className="metric-card">
            <Statistic title="风险命中率" value={props.ratio} precision={1} suffix="%" />
            <Progress percent={Number(props.ratio.toFixed(1))} showInfo={false} strokeColor="#ff7a45" />
          </div>
        </Col>
        <Col span={4}><div className="metric-card"><Statistic title="当前告警级别" value={props.alertLevel} suffix="级" /><Tag color={levelColor}>{props.alertLevel}风险态势</Tag></div></Col>
      </Row>
      <Alert
        style={{ marginTop: 16 }}
        showIcon
        type={props.alertLevel === "高" ? "error" : props.alertLevel === "中" ? "warning" : "success"}
        message="综合风险联动"
        description={
          <span>
            点击风险类别触发全局筛选：
            <Tag color="red" onClick={() => props.onCategoryClick("色情")}>色情</Tag>
            <Tag color="orange" onClick={() => props.onCategoryClick("吸烟")}>吸烟</Tag>
            <Tag color="blue" onClick={() => props.onCategoryClick("武器存在")}>武器存在</Tag>
            <Tag color="volcano" onClick={() => props.onCategoryClick("暴力行为")}>暴力行为</Tag>
            <Tag color="magenta" onClick={() => props.onCategoryClick("辱骂类")}>辱骂类</Tag>
            <Tag color="gold" onClick={() => props.onCategoryClick("广告类")}>广告类</Tag>
          </span>
        }
      />
    </div>
  );
}
