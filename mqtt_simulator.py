#!/usr/bin/env python3
"""
MQTT数据模拟器
模拟发送融合数据到MQTT服务器
保持与原始数据相同的时间间隔
"""

import json
import time
import argparse
from datetime import datetime
import paho.mqtt.client as mqtt
import logging

# 配置日志
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

class MqttSimulator:
    def __init__(self, broker, port, username, password, json_file):
        """初始化MQTT模拟器
        
        Args:
            broker: MQTT服务器地址
            port: MQTT服务器端口
            username: MQTT用户名
            password: MQTT密码
            json_file: 包含融合数据的JSON文件路径
        """
        self.broker = broker
        self.port = port
        self.username = username
        self.password = password
        self.json_file = json_file
        self.client = None
        self.data = []
    
    def load_data(self):
        """加载JSON数据"""
        try:
            with open(self.json_file, 'r', encoding='utf-8') as f:
                data = json.load(f)
            self.data = data.get('fusion_data', [])
            logger.info(f"加载了 {len(self.data)} 条融合数据")
            return True
        except Exception as e:
            logger.error(f"加载数据失败: {e}")
            return False
    
    def connect(self):
        """连接到MQTT服务器"""
        try:
            self.client = mqtt.Client()
            self.client.username_pw_set(self.username, self.password)
            
            def on_connect(client, userdata, flags, rc):
                if rc == 0:
                    logger.info(f"成功连接到MQTT服务器: {self.broker}:{self.port}")
                else:
                    logger.error(f"连接MQTT服务器失败，错误码: {rc}")
            
            self.client.on_connect = on_connect
            self.client.connect(self.broker, self.port, 60)
            self.client.loop_start()
            time.sleep(2)  # 等待连接建立
            return True
        except Exception as e:
            logger.error(f"连接MQTT服务器失败: {e}")
            return False
    
    def disconnect(self):
        """断开MQTT连接"""
        if self.client:
            self.client.loop_stop()
            self.client.disconnect()
            logger.info("已断开MQTT连接")
    
    def calculate_time_intervals(self):
        """计算相邻数据点之间的时间间隔"""
        intervals = []
        for i in range(1, len(self.data)):
            prev_time = datetime.strptime(self.data[i-1]['timestamp'], '%Y-%m-%d %H:%M:%S')
            curr_time = datetime.strptime(self.data[i]['timestamp'], '%Y-%m-%d %H:%M:%S')
            interval = (curr_time - prev_time).total_seconds()
            intervals.append(interval)
        return intervals
    
    def simulate(self):
        """模拟发送MQTT消息"""
        if not self.data:
            logger.error("没有数据可发送")
            return False
        
        if not self.client:
            logger.error("未连接到MQTT服务器")
            return False
        
        # 计算时间间隔
        intervals = self.calculate_time_intervals()
        
        # 发送第一条消息
        first_data = self.data[0]
        topic = first_data['topic']
        message = json.dumps(first_data['data'], ensure_ascii=False)
        
        try:
            result = self.client.publish(topic, message, qos=1)
            if result.rc == mqtt.MQTT_ERR_SUCCESS:
                logger.info(f"发送消息成功: {first_data['timestamp']}, 目标数: {first_data['target_count']}")
            else:
                logger.error(f"发送消息失败: {result.rc}")
        except Exception as e:
            logger.error(f"发送消息异常: {e}")
        
        # 发送剩余消息，保持原始时间间隔
        for i, data in enumerate(self.data[1:], 1):
            # 等待时间间隔
            if i <= len(intervals):
                interval = intervals[i-1]
                logger.info(f"等待 {interval:.2f} 秒")
                time.sleep(interval)
            
            # 发送消息
            topic = data['topic']
            message = json.dumps(data['data'], ensure_ascii=False)
            
            try:
                result = self.client.publish(topic, message, qos=1)
                if result.rc == mqtt.MQTT_ERR_SUCCESS:
                    logger.info(f"发送消息成功: {data['timestamp']}, 目标数: {data['target_count']}")
                else:
                    logger.error(f"发送消息失败: {result.rc}")
            except Exception as e:
                logger.error(f"发送消息异常: {e}")
        
        logger.info("模拟发送完成")
        return True

def main():
    """主函数"""
    parser = argparse.ArgumentParser(description='MQTT融合数据模拟器')
    parser.add_argument('--broker', type=str, default='172.16.10.10', help='MQTT服务器地址')
    parser.add_argument('--port', type=int, default=1883, help='MQTT服务器端口')
    parser.add_argument('--username', type=str, default='1', help='MQTT用户名')
    parser.add_argument('--password', type=str, default='1', help='MQTT密码')
    parser.add_argument('--json-file', type=str, default='干扰机数据_20260415_181020.json', help='融合数据JSON文件路径')
    
    args = parser.parse_args()
    
    # 创建模拟器
    simulator = MqttSimulator(
        broker=args.broker,
        port=args.port,
        username=args.username,
        password=args.password,
        json_file=args.json_file
    )
    
    # 加载数据
    if not simulator.load_data():
        return
    
    # 连接MQTT服务器
    if not simulator.connect():
        return
    
    try:
        # 开始模拟
        simulator.simulate()
    finally:
        # 断开连接
        simulator.disconnect()

if __name__ == '__main__':
    main()
