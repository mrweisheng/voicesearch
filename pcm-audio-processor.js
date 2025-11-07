// PCM音频处理器
class PCMAudioProcessor extends AudioWorkletProcessor {
  process(inputs, outputs, parameters) {
    // 获取输入音频
    const input = inputs[0];
    const inputChannel = input[0];
    
    if (inputChannel) {
      // 将Float32Array转换为Int16Array (PCM)
      const pcm = new Int16Array(inputChannel.length);
      for (let i = 0; i < inputChannel.length; i++) {
        // 将[-1, 1]范围的浮点数转换为[-32768, 32767]的整数
        pcm[i] = Math.max(-32768, Math.min(32767, inputChannel[i] * 32768));
      }
      
      // 将PCM数据发送回主线程
      // 服务器会将这些有符号整数正确转换为字节
      this.port.postMessage({
        type: 'audio_data',
        data: Array.from(pcm)
      });
    }
    
    // 返回true保持处理器运行
    return true;
  }
}

registerProcessor('pcm-audio-processor', PCMAudioProcessor);