#!/usr/bin/env python3
import asyncio
import logging
from amqtt.broker import Broker
from amqtt.mqtt.protocol import MQTTProtocolHandler

# 配置日志
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# 自定义协议处理器，更宽松地处理MQTT 5.0
class CustomMQTTProtocolHandler(MQTTProtocolHandler):
    async def handle_connection(self):
        try:
            await super().handle_connection()
        except Exception as e:
            logger.warning(f"协议处理错误: {e}")
            # 尝试降级到MQTT 3.1.1
            try:
                # 发送不支持MQTT 5.0的响应
                await self.send_connack(0x00, 0x00)
            except:
                pass

config = {
    'listeners': {
        'default': {
            'type': 'tcp',
            'bind': '0.0.0.0:1883',
            'max_connections': 10000,
        },
        'ws': {
            'type': 'ws',
            'bind': '0.0.0.0:8083',
            'max_connections': 10000,
        }
    },
    'auth': {
        'allow-anonymous': True,
    },
    'topic-check': {
        'enabled': False,
    },
    # 修改MQTT配置以接受更多协议版本
    'mqtt': {
        'max_packet_size': 268435455,
        'maximum_qos': 2,
        'retain_available': True,
        'shared_subscription': True,
        'wildcard_subscription': True,
        'subscription_identifier': False,  # MQTT 5.0功能，设为False
    },
    # 插件配置
    'plugins': ['event_logger'],
}

async def broker_coro():
    broker = Broker(config)
    
    # 注册自定义协议处理器
    broker._protocols['mqtt'] = CustomMQTTProtocolHandler
    
    await broker.start()
    
    print("=" * 50)
    print("✅ MQTT服务器已启动")
    print("📡 TCP端口: 1883")
    print("🌐 WebSocket端口: 8083")
    print("📝 支持的协议: MQTT 3.1, 3.1.1")
    print("=" * 50)
    print("连接提示:")
    print("1. 使用MQTTX时，请设置MQTT Version为3.1.1")
    print("2. Clean Session: 勾选")
    print("3. 主机地址: localhost")
    print("=" * 50)
    
    # 保持运行
    while True:
        await asyncio.sleep(1)

if __name__ == "__main__":
    # 减少不必要的日志
    logging.getLogger('amqtt.broker').setLevel(logging.WARNING)
    logging.getLogger('transitions').setLevel(logging.WARNING)
    
    try:
        asyncio.run(broker_coro())
    except KeyboardInterrupt:
        print("\n👋 服务器已停止")