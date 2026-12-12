// import { AudioOutlined, FileImageOutlined, FileTextOutlined } from "@ant-design/icons";
// import { Descriptions, Drawer, Empty, Image, Space, Steps, Tabs, Tag, Typography } from "antd";
// import type { UnifiedMessage } from "../types";
// import { formatTime, getCategoryColor, riskText, typeText } from "../utils";

// interface DetailDrawerProps {
//   open: boolean;
//   record?: UnifiedMessage;
//   relatedRecords: UnifiedMessage[];
//   onClose: () => void;
// }

// export function DetailDrawer({ open, record, relatedRecords, onClose }: DetailDrawerProps) {
//   const { Paragraph, Text, Title } = Typography;

//   if (!record) {
//     return <Drawer open={open} onClose={onClose} width={860} title="风险详情" />;
//   }

//   const tags = record.type === "text" ? record.categories : record.tags;

//   return (
//     <Drawer open={open} onClose={onClose} width={860} title={`风险详情 - ${record.message_id}`}>
//       <Descriptions column={2} bordered size="small">
//         <Descriptions.Item label="时间">{formatTime(record.timestamp)}</Descriptions.Item>
//         <Descriptions.Item label="用户 ID">{record.user_id}</Descriptions.Item>
//         <Descriptions.Item label="内容类型">{typeText(record.type)}</Descriptions.Item>
//         <Descriptions.Item label="风险等级">
//           <Tag color={record.risk_level === "high" ? "error" : record.risk_level === "medium" ? "warning" : "success"}>
//             {riskText(record.risk_level)}
//           </Tag>
//         </Descriptions.Item>
//         <Descriptions.Item label="综合风险分数">{record.risk_score.toFixed(2)}</Descriptions.Item>
//         <Descriptions.Item label="敏感标签">
//           <Space wrap>
//             {tags.map((tag) => (
//               <Tag key={tag} color={getCategoryColor(tag)}>{tag}</Tag>
//             ))}
//           </Space>
//         </Descriptions.Item>
//       </Descriptions>

//       <Tabs
//         style={{ marginTop: 20 }}
//         items={[
//           {
//             key: "overview",
//             label: "检测概览",
//             children: (
//               <div className="detail-block">
//                 {record.type === "text" && (
//                   <>
//                     <Title level={5}>原始文本</Title>
//                     <Paragraph className="detail-paragraph">{record.content}</Paragraph>
//                     <Paragraph>
//                       来源：<Tag>{record.source.toUpperCase()}</Tag>
//                       建议：<Text strong>{record.recommendation}</Text>
//                     </Paragraph>
//                   </>
//                 )}
//                 {record.type === "image" && (
//                   <>
//                     <Title level={5}>图片风险摘要</Title>
//                     <Paragraph>
//                       综合敏感标志：
//                       <Tag color={record.summary.sensitive ? "error" : "success"}>
//                         {record.summary.sensitive ? "命中" : "未命中"}
//                       </Tag>
//                       建议：<Text strong>{record.summary.recommendation}</Text>
//                     </Paragraph>
//                     <Paragraph>
//                       NSFW {record.detection.nsfw.score.toFixed(2)} / 武器 {record.detection.violence.weapon_count} / 人体 {record.detection.violence.person_count} / 香烟 {record.detection.smoking.cigarette_count}
//                     </Paragraph>
//                   </>
//                 )}
//                 {record.type === "audio" && (
//                   <>
//                     <Title level={5}>语音链路状态</Title>
//                     <Steps
//                       size="small"
//                       direction="vertical"
//                       items={record.pipeline.map((step) => ({
//                         title: step.step,
//                         description: step.note,
//                         status: step.status === "done" ? "finish" : step.status === "running" ? "process" : "wait"
//                       }))}
//                     />
//                   </>
//                 )}
//               </div>
//             )
//           },
//           {
//             key: "links",
//             label: "链路追溯",
//             children: (
//               <div className="detail-block">
//                 {relatedRecords.length === 0 ? (
//                   <Empty description="当前消息没有关联的上下游记录" />
//                 ) : (
//                   <div className="related-list">
//                     {relatedRecords.map((item) => (
//                       <div key={item.message_id} className="related-card">
//                         <Space align="center">
//                           {item.type === "audio" && <AudioOutlined />}
//                           {item.type === "image" && <FileImageOutlined />}
//                           {item.type === "text" && <FileTextOutlined />}
//                           <Text strong>{item.message_id}</Text>
//                           <Tag>{typeText(item.type)}</Tag>
//                         </Space>
//                         <div className="related-card-meta">
//                           <span>{formatTime(item.timestamp)}</span>
//                           <span>{riskText(item.risk_level)}</span>
//                         </div>
//                       </div>
//                     ))}
//                   </div>
//                 )}
//               </div>
//             )
//           },
//           {
//             key: "images",
//             label: "标注图预览",
//             children: (
//               <div className="detail-block">
//                 {record.type !== "image" ? (
//                   <Empty description="仅图片消息提供标注图预览" />
//                 ) : (
//                   <Space wrap size={[16, 16]}>
//                     <Image width={480} src={record.output_images.original} />
//                   </Space>
//                 )}
//               </div>
//             )
//           },
//           {
//             key: "json",
//             label: "原始 JSON",
//             children: <pre className="json-viewer">{JSON.stringify(record, null, 2)}</pre>
//           }
//         ]}
//       />
//     </Drawer>
//   );
// }


import { AudioOutlined, FileImageOutlined, FileTextOutlined } from "@ant-design/icons";
import { Descriptions, Drawer, Empty, Image, Space, Steps, Tabs, Tag, Typography } from "antd";
import type { UnifiedMessage } from "../types";
import { formatTime, getCategoryColor, riskText, typeText } from "../utils";

interface DetailDrawerProps {
  open: boolean;
  record?: UnifiedMessage;
  relatedRecords: UnifiedMessage[];
  onClose: () => void;
}

export function DetailDrawer({ open, record, relatedRecords, onClose }: DetailDrawerProps) {
  const { Paragraph, Text, Title } = Typography;

  if (!record) {
    return <Drawer open={open} onClose={onClose} width={860} title="风险详情" />;
  }

  const tags = record.type === "text" ? record.categories : record.tags;

  return (
    <Drawer open={open} onClose={onClose} width={860} title={`风险详情 - ${record.message_id}`}>
      <Descriptions column={2} bordered size="small">
        <Descriptions.Item label="时间">{formatTime(record.timestamp)}</Descriptions.Item>
        <Descriptions.Item label="用户 ID">{record.user_id}</Descriptions.Item>
        <Descriptions.Item label="内容类型">{typeText(record.type)}</Descriptions.Item>
        <Descriptions.Item label="风险等级">
          <Tag color={record.risk_level === "high" ? "error" : record.risk_level === "medium" ? "warning" : "success"}>
            {riskText(record.risk_level)}
          </Tag>
        </Descriptions.Item>
        <Descriptions.Item label="综合风险分数">{record.risk_score.toFixed(2)}</Descriptions.Item>
        <Descriptions.Item label="敏感标签">
          <Space wrap>
            {tags.map((tag) => (
              <Tag key={tag} color={getCategoryColor(tag)}>{tag}</Tag>
            ))}
          </Space>
        </Descriptions.Item>
      </Descriptions>

      <Tabs
        style={{ marginTop: 20 }}
        items={[
          {
            key: "overview",
            label: "检测概览",
            children: (
              <div className="detail-block">
                {record.type === "text" && (
                  <>
                    <Title level={5}>原始文本</Title>
                    <Paragraph className="detail-paragraph">{record.content}</Paragraph>
                    <Paragraph>
                      来源：<Tag>{record.source.toUpperCase()}</Tag>
                      建议：<Text strong>{record.recommendation}</Text>
                    </Paragraph>
                  </>
                )}
                {record.type === "image" && (
                  <>
                    <Title level={5}>图片风险摘要</Title>
                    <Paragraph>
                      综合敏感标志：
                      <Tag color={record.summary.sensitive ? "error" : "success"}>
                        {record.summary.sensitive ? "命中" : "未命中"}
                      </Tag>
                      建议：<Text strong>{record.summary.recommendation}</Text>
                    </Paragraph>
                    <Paragraph>
                      NSFW {record.detection.nsfw.score.toFixed(2)} / 武器 {record.detection.violence.weapon_count} / 人体 {record.detection.violence.person_count} / 香烟 {record.detection.smoking.cigarette_count}
                    </Paragraph>
                  </>
                )}
                {record.type === "audio" && (
                  <>
                    <Title level={5}>语音链路状态</Title>
                    <Steps
                      size="small"
                      direction="vertical"
                      items={record.pipeline.map((step) => ({
                        title: step.step,
                        description: step.note,
                        status: step.status === "done" ? "finish" : step.status === "running" ? "process" : "wait"
                      }))}
                    />
                  </>
                )}
              </div>
            )
          },
          // 链路追溯标签页已删除
          {
            key: "images",
            label: "标注图预览",
            children: (
              <div className="detail-block">
                {record.type !== "image" ? (
                  <Empty description="仅图片消息提供标注图预览" />
                ) : (
                  <Space wrap size={[16, 16]}>
                    <Image width={480} src={record.output_images.original} />
                  </Space>
                )}
              </div>
            )
          },
          {
            key: "json",
            label: "原始 JSON",
            children: <pre className="json-viewer">{JSON.stringify(record, null, 2)}</pre>
          }
        ]}
      />
    </Drawer>
  );
}