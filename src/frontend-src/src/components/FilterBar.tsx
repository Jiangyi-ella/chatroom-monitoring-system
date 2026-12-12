import { Input, Select, Space, Tag } from "antd";
import type { FiltersState } from "../types";

interface FilterBarProps {
  filters: FiltersState;
  onChange: (next: FiltersState) => void;
}

const categoryOptions = ["色情", "吸烟", "武器存在", "暴力行为", "广告类", "辱骂类", "涉政类", "暴力类"];

export function FilterBar({ filters, onChange }: FilterBarProps) {
  return (
    <div className="filter-bar glass-panel">
      <Space wrap size={[12, 12]}>
        <Input
          allowClear
          placeholder="按用户 ID 筛选"
          value={filters.userId}
          style={{ width: 200 }}
          onChange={(event) => onChange({ ...filters, userId: event.target.value })}
        />
        <Select
          mode="multiple"
          allowClear
          style={{ width: 240 }}
          placeholder="按内容类型筛选"
          value={filters.contentTypes}
          onChange={(value) => onChange({ ...filters, contentTypes: value })}
          options={[
            { label: "语音", value: "audio" },
            { label: "图片", value: "image" },
            { label: "文字", value: "text" }
          ]}
        />
        <Select
          mode="multiple"
          allowClear
          style={{ width: 300 }}
          placeholder="按风险类别筛选"
          value={filters.categories}
          onChange={(value) => onChange({ ...filters, categories: value })}
          options={categoryOptions.map((value) => ({ label: value, value }))}
        />
        <Select
          mode="multiple"
          allowClear
          style={{ width: 220 }}
          placeholder="按风险等级筛选"
          value={filters.riskLevels}
          onChange={(value) => onChange({ ...filters, riskLevels: value })}
          options={[
            { label: "低风险", value: "low" },
            { label: "中风险", value: "medium" },
            { label: "高风险", value: "high" }
          ]}
        />
      </Space>
      <div className="filter-hints">
        {filters.categories.length === 0 && filters.contentTypes.length === 0 && !filters.userId && filters.riskLevels.length === 0 ? (
          <Tag color="default">当前未附加筛选，展示全部实时数据</Tag>
        ) : (
          <Tag color="processing">联动筛选已生效</Tag>
        )}
      </div>
    </div>
  );
}
