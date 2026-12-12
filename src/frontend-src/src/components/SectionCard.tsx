import { Typography } from "antd";
import type { ReactNode } from "react";

interface SectionCardProps {
  title: string;
  extra?: ReactNode;
  children: ReactNode;
}

export function SectionCard({ title, extra, children }: SectionCardProps) {
  const { Title } = Typography;
  return (
    <div className="glass-panel section-card">
      <div className="section-card-header">
        <Title level={4} style={{ margin: 0 }}>{title}</Title>
        {extra}
      </div>
      {children}
    </div>
  );
}
