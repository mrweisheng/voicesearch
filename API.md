# WebSocket ASR API 文档

本服务提供实时语音识别（ASR）WebSocket 接口。第三方客户端可通过标准 WebSocket 协议发送音频帧并接收识别结果。

## 连接信息

- URL：`ws://<host>:<port>/asr`（生产建议使用 `wss://`）
- 协议：WebSocket（HTTP/1.1 升级），纯文本 JSON 消息
- 路径：仅接受 `/asr`，其他路径在握手阶段返回 `404 Not Found`
- 鉴权：客户端无需提供密钥；服务端使用阿里云供应商密钥（通过环境变量）

## 音频要求

- 格式：PCM 有符号整数 16-bit
- 采样率：16 kHz（单通道）
- 通道：单声道（`channels = 1`）
- 字节序：小端（little-endian）
- 传输：以 JSON 发送 `Int16` 数组（见下文消息格式）

建议将音频按 20–40ms 帧（约 320–640 采样点）发送，以平衡延迟与负载。

## 消息格式

所有消息为 JSON 文本帧，带 `type` 字段。示例如下。

### 客户端 → 服务端

- 发送音频帧

```json
{
  "type": "audio_data",
  "data": [ /* Int16 数组，例如 [-123, 456, ...] */ ]
}
```

字段说明：
- `data`：`Int16` 数组（JavaScript 侧可传 `Int16Array` 转普通数组），对应 PCM 采样值。

- 停止识别

```json
{
  "type": "stop_recognition"
}
```

说明：服务端收到后结束本连接上的识别会话并清理资源。

### 服务端 → 客户端

- 连接建立成功

```json
{
  "type": "connection_established",
  "client_id": "<string>",
  "sample_rate": 16000,
  "format": "pcm",
  "channels": 1
}
```

- 识别结果事件（流式）

```json
{
  "type": "recognition_result",
  "text": "识别出的文本",
  "is_sentence_end": true,
  "request_id": "<string>",
  "timestamp": "2025-01-01T12:00:00.000Z",
  "message_id": 42
}
```

字段说明：
- `text`：识别文本。
- `is_sentence_end`：句子结束标记（`true` 表示该片段为一个完整句子结束）。
- `request_id`：底层识别请求 ID（用于排障与追踪）。
- `timestamp`：事件时间戳（ISO 8601）。
- `message_id`：本连接上的消息序号，从 1 递增。

- 错误消息

```json
{
  "type": "error",
  "message": "错误描述",
  "timestamp": "2025-01-01T12:00:00.000Z"
}
```

## 交互流程

1. 客户端连接 `ws(s)://<host>:<port>/asr`。
2. 服务端返回 `connection_established`。
3. 客户端持续发送 `audio_data` 帧。
4. 服务端流式返回 `recognition_result`（可能多次，部分/最终）。
5. 客户端在需要时发送 `stop_recognition`，服务端清理并关闭连接（或客户端主动关闭连接）。

## 错误与重试

- 握手阶段：非 `/asr` 路径返回 `404 Not Found`。
- 连接错误：服务端以 `error` 消息返回错误描述，并可能随后关闭连接。
- 建议在网络异常时指数退避重连；请避免高频重连导致速率限制。

## 接入示例

### JavaScript（浏览器）

```js
const ws = new WebSocket('wss://api.example.com/asr');
ws.onmessage = (e) => {
  const msg = JSON.parse(e.data);
  if (msg.type === 'recognition_result') {
    console.log(msg.text, msg.is_sentence_end);
  }
};

// 发送 Int16 PCM 帧
function sendPcmFrame(int16Array) {
  ws.send(JSON.stringify({ type: 'audio_data', data: Array.from(int16Array) }));
}

// 停止
ws.send(JSON.stringify({ type: 'stop_recognition' }));
```

### Python（示意）

```python
import asyncio, json, websockets

async def run():
    async with websockets.connect('wss://api.example.com/asr') as ws:
        # 发送一帧音频（示意）
        frame = [0, 1, -2, 3]  # 替换为实际 Int16 PCM
        await ws.send(json.dumps({ 'type': 'audio_data', 'data': frame }))

        # 接收结果
        async for message in ws:
            data = json.loads(message)
            if data.get('type') == 'recognition_result':
                print(data['text'])

        # 停止识别
        await ws.send(json.dumps({ 'type': 'stop_recognition' }))

asyncio.run(run())
```

## 限制与建议

- 控制每帧大小与发送速率，避免拥塞与过高延迟。
- 使用 `wss://` 与合理的超时/重试策略以提升稳定性。
- 客户端不需携带供应商密钥；如需二次鉴权，请在网关层（Nginx/API Gateway）实现。