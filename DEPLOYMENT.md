# 部署与 Nginx 反向代理指南

本文档说明将 WebSocket ASR 服务上线到生产环境的推荐做法，包括 `wss://` 终端与 Nginx 反向代理配置。

## 前提条件

- 已在服务器上运行 `api_server.py`，监听 `HOST:PORT`（默认 `0.0.0.0:8765`），路径为 `/asr`。
- 已配置环境变量或 `.env` 文件提供 `DASHSCOPE_API_KEY`。

## 基本 Nginx 配置（有路径）

将外部的 `wss://api.example.com/asr` 反代到内部 `ws://127.0.0.1:8765/asr`。

```nginx
server {
    listen 443 ssl http2;
    server_name api.example.com;

    # SSL 证书（示例）
    ssl_certificate     /etc/nginx/ssl/fullchain.pem;
    ssl_certificate_key /etc/nginx/ssl/privkey.pem;

    # WebSocket 关键配置
    location /asr {
        proxy_http_version 1.1;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection "Upgrade";
        proxy_set_header Host $host;

        proxy_read_timeout 86400;  # 长连接读取超时
        proxy_send_timeout 86400;

        proxy_pass http://127.0.0.1:8765/asr;
    }
}
```

说明：
- `Upgrade` 与 `Connection` 头是 WebSocket 升级所必需。
- 建议将 `proxy_read_timeout` 设置较大，以容纳长时间的识别会话。

## 替代方案（无路径）

如果后端不校验路径（或将路径映射为别名），也可在 Nginx 层做路径到端口的映射：

```nginx
location /ws {
    proxy_http_version 1.1;
    proxy_set_header Upgrade $http_upgrade;
    proxy_set_header Connection "Upgrade";
    proxy_set_header Host $host;

    proxy_pass http://127.0.0.1:8765;  # 后端根路径
}
```

客户端连接 `wss://api.example.com/ws`，后端仍监听根路径。当前服务端已启用 `/asr` 校验，推荐使用上一节的“有路径”方案。

## HTTP → HTTPS 重定向（可选）

```nginx
server {
    listen 80;
    server_name api.example.com;
    return 301 https://$host$request_uri;
}
```

## 运行与守护

可通过进程管理器（如 `systemd`、`supervisord`、Docker）托管服务进程。示例 `systemd` 单元：

```ini
[Unit]
Description=ASR WebSocket API
After=network.target

[Service]
WorkingDirectory=/opt/voicesearch
Environment=DASHSCOPE_API_KEY=***
ExecStart=/usr/bin/python3 api_server.py
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
```

## 安全与性能建议

- 强制使用 `wss://`，并限制来源（防止滥用）。
- 在网关层实施速率限制与访问控制（按路径 `/asr`）。
- 观察与日志：按路径分流日志，监控 QPS、延迟、错误率。
- 资源与超时：合理设置线程/协程数与超时，避免长时间空闲连接占用资源。