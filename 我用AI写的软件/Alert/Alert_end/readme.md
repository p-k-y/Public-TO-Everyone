
基于 Playwright + Tkinter 的告警大盘轮询工具。

## 结构

```
monitor_alert/
├── main.py            # 入口
├── core/              # 业务层
│   ├── config.py      # 路径 / 配置读写
│   ├── alert.py       # Alert 模型 + 指纹 + 格式化
│   ├── monitor.py     # 浏览器抓取 + 状态机
│   └── services.py    # 响铃 + Excel 导出
└── ui/                # 界面层
    ├── dialogs.py     # 导出弹窗
    └── main_window.py # 主窗口