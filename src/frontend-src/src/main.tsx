import React from "react";
import ReactDOM from "react-dom/client";
import { App as AntApp, ConfigProvider, theme } from "antd";
import zhCN from "antd/locale/zh_CN";
import App from "./App";
import "./styles.css";

ReactDOM.createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
    <ConfigProvider
      locale={zhCN}
      theme={{
        algorithm: theme.darkAlgorithm,
        token: {
          colorPrimary: "#19c37d",
          colorInfo: "#25b3ff",
          colorSuccess: "#19c37d",
          colorWarning: "#ffb020",
          colorError: "#ff5f56",
          colorBgBase: "#07111f",
          colorTextBase: "#d7e2f0",
          borderRadius: 14,
          fontFamily:
            "'Segoe UI', 'PingFang SC', 'Microsoft YaHei', sans-serif"
        }
      }}
    >
      <AntApp>
        <App />
      </AntApp>
    </ConfigProvider>
  </React.StrictMode>
);
