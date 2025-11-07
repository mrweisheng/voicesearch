# 实时语音识别后端（WebSocket ASR）

基于阿里云百炼通义语音识别的实时后端服务，提供纯 WebSocket 接口，便于第三方系统直接接入。当前仓库包含一个用于本地验证的前端测试页面，但不是上线必需。

## 功能特性

- 实时语音识别：流式将音频帧转换为文字结果（部分/最终）。
- 纯后端服务：仅提供 WebSocket 接口，无静态 HTTP 服务。
- 路径路由：WebSocket 连接路径为 `/asr`，便于后续扩展其他能力。
- 多客户端：支持并发连接，每连接独立识别器实例。

## 目录结构

```
voicesearch/
├── api_server.py             # 后端 WebSocket API 服务器
├── requirements_server.txt   # 后端依赖
├── index.html                # 本地测试页面（非必须）
├── pcm-audio-processor.js    # 测试页面的 AudioWorklet 处理器
├── API.md                    # 第三方接入的 API 文档
├── DEPLOYMENT.md             # 部署与 Nginx 反向代理指南
├── .env.example              # 环境变量示例文件
├── LICENSE
└── README.md
```

## 环境变量

通过系统环境或 `.env` 文件提供配置：

- `DASHSCOPE_API_KEY`（必需）：阿里云百炼 API 密钥。
- `HOST`（可选，默认 `0.0.0.0`）：服务监听地址。
- `PORT`（可选，默认 `8765`）：WebSocket 端口。
- `ASR_PATH`（可选，默认 `/asr`）：WebSocket 连接路径。

使用 `.env`：复制 `.env.example` 到 `.env` 并填入实际密钥。

## 安装与运行

```bash
pip install -r requirements_server.txt

# 在项目根目录创建并填充 .env
cp .env.example .env  # Windows 可直接新建 .env 并参考示例

# 启动服务
python api_server.py
```

启动成功后，服务在 `ws://<HOST>:<PORT>/asr` 提供 WebSocket 接口（生产建议使用 `wss://`）。

## 测试页面（可选）

`index.html` 仅用于本地快速验证功能：
- 打开 HTML 文件（或通过本地静态服务器）
- 浏览器会连接 `ws://localhost:8765/asr`
- 点击“开始识别”，允许麦克风权限后说话，界面会显示识别结果

## API 文档

第三方接入请参阅 [API.md](API.md)，包含：
- 连接方式与握手说明
- 消息格式（请求/响应）与字段定义
- 音频编码要求（PCM 16-bit, 16kHz, mono, little-endian）
- 错误处理与重试建议
- 多语言接入示例

## 部署指南

生产环境部署与 Nginx 反向代理配置参考 [DEPLOYMENT.md](DEPLOYMENT.md)：
- `wss://` 终端与证书配置
- 路径 `/asr` 的反向代理示例
- 超时、缓冲、连接升级头等关键参数

## 故障排除

- WebSocket 连接失败：检查服务是否启动、防火墙与端口占用、Nginx 配置是否正确传递升级头。
- 识别不准确：确保采样率 16kHz、单声道、输入音量合适，网络延迟稳定。
- 循环使用异常：查看服务端日志与客户端控制台错误信息。

## 技术栈

- 后端：Python、websockets、阿里云百炼 dashscope API
- 前端测试：HTML5、JavaScript、Web Audio API、AudioWorklet（仅用于本地验证）
- 音频：PCM 16-bit、16kHz、单声道、小端序

## 安全

- 切勿将 API 密钥硬编码进代码或提交到版本库。
- 使用环境变量或秘密管理服务（如 KMS/Secrets Manager）管理密钥。
- 生产环境强制使用 `wss://` 并限制来源与速率。