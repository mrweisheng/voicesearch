#!/usr/bin/env python3
"""
实时语音识别API服务器
提供WebSocket接口，不包含HTTP文件服务
"""

import os
import sys
import json
import asyncio
import logging
import websockets
from datetime import datetime

# 加载环境变量（支持 .env 文件）
env_loaded = False
try:
    from dotenv import load_dotenv, find_dotenv
    dotenv_path = find_dotenv()
    load_dotenv(dotenv_path)
    env_loaded = True if dotenv_path else False
except Exception:
    # dotenv 非必需，如果未安装则跳过，期望在生产中通过系统环境变量提供
    pass

try:
    import dashscope
    from dashscope.audio.asr import Recognition, RecognitionCallback, RecognitionResult
except ImportError:
    print("缺少依赖包，请运行: pip install -r requirements_server.txt")
    sys.exit(1)

# 配置日志
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

# 阿里云API配置（从环境变量读取）
DASHSCOPE_API_KEY = os.getenv("DASHSCOPE_API_KEY", "")
if not DASHSCOPE_API_KEY:
    # 若不存在 .env 则自动创建
    try:
        project_root = os.path.dirname(__file__)
        env_path = os.path.join(project_root, ".env")
        if not os.path.exists(env_path):
            template = "DASHSCOPE_API_KEY=\nHOST=0.0.0.0\nPORT=8765\nASR_PATH=/asr\n"
            example_path = os.path.join(project_root, ".env.example")
            if os.path.exists(example_path):
                try:
                    with open(example_path, "r", encoding="utf-8") as f:
                        template = f.read()
                except Exception:
                    pass
            with open(env_path, "w", encoding="utf-8") as f:
                f.write(template)
            print("未检测到环境变量 DASHSCOPE_API_KEY，已自动创建 .env 文件，请填入 DASHSCOPE_API_KEY 后重试")
        else:
            print("未检测到环境变量 DASHSCOPE_API_KEY，请在 .env 中配置后重试")
    except Exception as e:
        print(f"环境变量初始化失败：{e}")
    sys.exit(1)
dashscope.api_key = DASHSCOPE_API_KEY

# 音频参数配置
SAMPLE_RATE = 16000  # 采样率 (Hz)
CHANNELS = 1         # 单声道
FORMAT = 'pcm'       # 音频格式

# 服务器配置（支持环境变量覆盖）
HOST = os.getenv("HOST", "0.0.0.0")    # 允许外部连接
PORT = int(os.getenv("PORT", "8765"))  # WebSocket端口

# WebSocket路径（仅接受该路径）
ASR_PATH = os.getenv("ASR_PATH", "/asr")

# 存储每个连接的识别器实例
client_recognizers = {}

# 存储每个客户端的事件循环
client_loops = {}

class WebSocketRecognitionCallback(RecognitionCallback):
    """WebSocket语音识别回调处理类"""
    
    def __init__(self, websocket, client_id):
        self.websocket = websocket
        self.client_id = client_id
        self.message_count = 0
        
    def on_open(self):
        """连接建立时调用"""
        logger.info(f"客户端 {self.client_id} 语音识别服务已连接")
        
    def on_close(self):
        """连接关闭时调用"""
        logger.info(f"客户端 {self.client_id} 语音识别服务已断开")
        
    def on_complete(self):
        """识别完成时调用"""
        logger.info(f"客户端 {self.client_id} 识别任务完成")
        
    def on_error(self, message):
        """发生错误时调用"""
        logger.error(f"客户端 {self.client_id} 识别错误: {message.message}")
        error_data = {
            "type": "error",
            "message": message.message,
            "timestamp": datetime.now().isoformat()
        }
        self.send_response_sync(error_data)
        
    def on_event(self, result):
        """收到识别结果时调用"""
        self.message_count += 1
        sentence = result.get_sentence()
        
        if 'text' in sentence and sentence['text'].strip():
            # 准备返回数据结构
            response_data = {
                "type": "recognition_result",
                "text": sentence['text'],
                "is_sentence_end": RecognitionResult.is_sentence_end(sentence),
                "request_id": result.get_request_id(),
                "timestamp": datetime.now().isoformat(),
                "message_id": self.message_count
            }
            
            # 直接在回调中发送结果，使用同步方式
            self.send_response_sync(response_data)
            
            # 记录句子结束信息
            if RecognitionResult.is_sentence_end(sentence):
                logger.info(f"客户端 {self.client_id} 句子结束 | 请求ID: {result.get_request_id()}")
    
    def send_response_sync(self, data):
        """同步发送响应到客户端"""
        try:
            # 将数据序列化为JSON
            message = json.dumps(data, ensure_ascii=False)
            
            # 使用保存的事件循环在事件循环中运行协程
            import asyncio
            try:
                loop = client_loops.get(self.client_id)
                if loop and not loop.is_closed():
                    future = asyncio.run_coroutine_threadsafe(
                        self.websocket.send(message), loop
                    )
                    # 等待结果，设置超时防止阻塞
                    future.result(timeout=1.0)
                else:
                    logger.error(f"无法发送结果到客户端 {self.client_id}: 事件循环不可用")
            except Exception as e:
                logger.error(f"发送结果失败: {e}")
        except Exception as e:
            logger.error(f"序列化响应失败: {e}")
    
    async def send_response(self, data):
        """异步发送响应到客户端"""
        try:
            await self.websocket.send(json.dumps(data, ensure_ascii=False))
        except websockets.exceptions.ConnectionClosed:
            logger.info(f"客户端 {self.client_id} 连接已关闭")
        except Exception as e:
            logger.error(f"发送响应失败: {e}")
    
    async def send_error(self, error_message):
        """发送错误信息到客户端"""
        error_data = {
            "type": "error",
            "message": error_message,
            "timestamp": datetime.now().isoformat()
        }
        await self.send_response(error_data)

async def handle_client(websocket, path):
    """处理客户端WebSocket连接"""
    client_id = f"{websocket.remote_address[0]}:{websocket.remote_address[1]}_{datetime.now().timestamp()}"
    logger.info(f"新客户端连接: {client_id}")
    # 路径校验（冗余校验，握手阶段已过滤不匹配路径）
    if path != ASR_PATH:
        try:
            await websocket.send(json.dumps({
                "type": "error",
                "message": f"无效的连接路径: {path}，请使用 {ASR_PATH}"
            }, ensure_ascii=False))
        except Exception:
            pass
        return
    
    # 获取当前事件循环并保存到全局，供回调使用
    try:
        loop = asyncio.get_running_loop()
        client_loops[client_id] = loop
    except Exception as e:
        logger.error(f"无法获取事件循环: {e}")
    
    # 初始化识别器
    callback = WebSocketRecognitionCallback(websocket, client_id)
    recognition = Recognition(
        model='paraformer-realtime-v2',
        format=FORMAT,
        sample_rate=SAMPLE_RATE,
        callback=callback
    )
    
    # 存储识别器实例
    client_recognizers[client_id] = recognition
    
    try:
        # 启动识别
        recognition.start()
        
        # 发送连接成功消息
        await websocket.send(json.dumps({
            "type": "connection_established",
            "client_id": client_id,
            "sample_rate": SAMPLE_RATE,
            "format": FORMAT,
            "channels": CHANNELS
        }, ensure_ascii=False))
        
        # 处理客户端消息
        async for message in websocket:
            try:
                # 解析消息
                data = json.loads(message)
                
                if data.get("type") == "audio_data":
                    # 处理音频数据
                    audio_data = data.get("data")
                    if audio_data:
                        # 将前端发送的Int16Array数据转换为bytes
                        # 需要将有符号整数转换为无符号字节
                        pcm_bytes = bytearray()
                        for sample in audio_data:
                            # 将16位有符号整数转换为两个8位无符号字节
                            # 使用小端字节序
                            pcm_bytes.append(sample & 0xFF)        # 低字节
                            pcm_bytes.append((sample >> 8) & 0xFF) # 高字节
                        recognition.send_audio_frame(bytes(pcm_bytes))
                        
                elif data.get("type") == "stop_recognition":
                    # 停止识别
                    logger.info(f"客户端 {client_id} 请求停止识别")
                    break
                    
                else:
                    # 未知消息类型
                    await websocket.send(json.dumps({
                        "type": "error",
                        "message": f"未知消息类型: {data.get('type')}"
                    }, ensure_ascii=False))
                    
            except json.JSONDecodeError:
                await websocket.send(json.dumps({
                    "type": "error",
                    "message": "无效的JSON格式"
                }, ensure_ascii=False))
            except Exception as e:
                logger.error(f"处理客户端消息失败: {e}")
                await websocket.send(json.dumps({
                    "type": "error",
                    "message": f"处理消息失败: {str(e)}"
                }, ensure_ascii=False))
                
    except websockets.exceptions.ConnectionClosed:
        logger.info(f"客户端 {client_id} 连接已断开")
    except Exception as e:
        logger.error(f"处理客户端 {client_id} 时发生错误: {e}")
    finally:
        # 清理资源
        if client_id in client_recognizers:
            recognition = client_recognizers[client_id]
            recognition.stop()
            del client_recognizers[client_id]
            logger.info(f"客户端 {client_id} 资源已清理")
        
        # 清理事件循环
        if client_id in client_loops:
            del client_loops[client_id]

async def main():
    """主函数"""
    logger.info(f"启动语音识别API服务器，监听 {HOST}:{PORT} 路径 {ASR_PATH}")
    logger.info("这是一个纯API服务器，不提供静态文件服务")
    logger.info("前端请单独部署并连接到此API")
    
    # 启动WebSocket服务器
    
    # 在握手阶段校验路径，仅允许 ASR_PATH
    def process_request(path, request_headers):
        if path != ASR_PATH:
            body = f"Not Found: path must be {ASR_PATH}\n".encode("utf-8")
            headers = [("Content-Type", "text/plain; charset=utf-8"), ("Content-Length", str(len(body)))]
            return 404, headers, body
        return None

    async with websockets.serve(handle_client, HOST, PORT, process_request=process_request):
        logger.info("API服务器已启动，等待客户端连接...")
        await asyncio.Future()  # 永远运行

if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.info("API服务器已停止")
    except Exception as e:
        logger.error(f"API服务器启动失败: {e}")