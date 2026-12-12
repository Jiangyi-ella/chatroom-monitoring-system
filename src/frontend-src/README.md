# 监控面板源码（React + TypeScript）

这里是对应监控面板的 React 源码，构建产物在 `../frontend/`（后端直接挂 `app/` 下的静态目录）。

组件构成：

| 文件 | 作用 |
| --- | --- |
| `src/App.tsx` | 主容器：总览 / 文字 / 图片 / 语音四个视图切换 |
| `src/components/OverviewCards.tsx` | 顶部总量、命中量、命中占比卡片 |
| `src/components/LiveFeedTable.tsx` | 实时消息流表格（分页、风险标签） |
| `src/components/FilterBar.tsx` | 时间窗与筛选条 |
| `src/components/DetailDrawer.tsx` | 命中明细抽屉 |
| `src/components/SectionCard.tsx` / `DashboardHeader.tsx` | 通用卡片与页头 |
| `src/mockData.ts` | 面板离线演示数据 |
| `src/styles.css` | 深色主题样式 |

```bash
npm install
npm run build      # 产物在 dist/，复制到 ../frontend/ 即被后端挂载
```

> 说明：`index.html`、`vite.config.ts`、`tsconfig.json` 是为让源码可直接构建而补的最小脚手架；页面效果与线上产物以 `../frontend/` 为准。
