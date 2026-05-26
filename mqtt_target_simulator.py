#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
MQTT目标模拟器 - 发送pg_data_processor_finish消息
功能：生成多个目标数据并通过MQTT发送，用于测试瞄准策略
"""

import json
import time
import math
import paho.mqtt.client as mqtt
from datetime import datetime

# ==================== 配置 ====================
MQTT_BROKER = "127.0.0.1"
MQTT_PORT = 1883
MQTT_USERNAME = "1"
MQTT_PASSWORD = "1"
MQTT_TOPIC = "pg_data_processor_finish"
PUBLISH_INTERVAL = 1  # 发送间隔(秒)

# 干扰机位置
JAMMER_LON = 113.89523  # 经度
JAMMER_LAT = (22.223115+22.26)/2   # 纬度
JAMMER_ALT = 500.0        # 高度(米)

# 目标旋转参数
ROTATION_RADIUS_START = 3000.0  # 起始半径3km
ROTATION_RADIUS_END = 100.0     # 结束半径100m
ROTATION_RADIUS_SPEED = 10.0    # 半径收缩速度 (米/秒)
START_ALTITUDE = 500.0          # 起始高度500m
ROTATION_SPEED = 1           # 旋转速度(度/秒)
TARGET_ID_BASE = 10001          # 目标ID起始值

# 多目标测试配置
MULTI_TARGET_MODE = True  # 是否启用多目标模式
TARGET_COUNT = 1  # 目标数量
TARGET_SPACING = 500.0  # 目标间距(米)，用于测试合并距离

# ==================== MQTT客户端 ====================
class TargetSimulatorMQTT:
    def __init__(self):
        self.client = mqtt.Client()
        self.client.username_pw_set(MQTT_USERNAME, MQTT_PASSWORD)
        self.client.on_connect = self._on_connect
        self.client.on_publish = self._on_publish
        self.angle = 0.0  # 当前角度
        self.current_radius = ROTATION_RADIUS_START  # 当前旋转半径
        self.start_radius = ROTATION_RADIUS_START    # 起始半径
        self.end_radius = ROTATION_RADIUS_END        # 结束半径
        self.radius_speed = ROTATION_RADIUS_SPEED    # 半径收缩速度
        self.is_completed = False                    # 是否已完成收缩
    
    def _on_connect(self, client, userdata, flags, rc):
        if rc == 0:
            print(f"✅ MQTT连接成功: {MQTT_BROKER}:{MQTT_PORT}")
        else:
            print(f"❌ MQTT连接失败，错误码: {rc}")
    
    def _on_publish(self, client, userdata, mid):
        print(f"📤 消息发布成功，ID: {mid}")
    
    def connect(self):
        try:
            self.client.connect(MQTT_BROKER, MQTT_PORT, 60)
            self.client.loop_start()
            time.sleep(0.5)  # 等待连接
            return True
        except Exception as e:
            print(f"❌ 连接错误: {e}")
            return False
    
    def disconnect(self):
        self.client.loop_stop()
        self.client.disconnect()
        print("🔌 已断开MQTT连接")
    
    def calculate_target_position(self, angle_deg: float, offset_index: int = 0) -> dict:
        """根据角度计算目标位置
        
        参数:
            angle_deg: 角度(度)，0度为正北，顺时针增加
            offset_index: 目标偏移索引（用于多目标模式）
        返回:
            目标位置信息字典
        """
        # 角度转弧度
        angle_rad = math.radians(angle_deg)
        
        # 计算偏离距离 (北方向为Y轴正向)
        # dx = 半径 * sin(角度)  (东西方向偏移)
        # dy = 半径 * cos(角度)  (南北方向偏移)
        dx = self.current_radius * math.sin(angle_rad)
        dy = self.current_radius * math.cos(angle_rad)
        
        # 多目标模式：在基础位置上添加偏移
        if MULTI_TARGET_MODE and offset_index > 0:
            # 在垂直于主方向的方向上添加偏移
            offset_angle_rad = math.radians(angle_deg + 90)
            dx += TARGET_SPACING * offset_index * math.sin(offset_angle_rad)
            dy += TARGET_SPACING * offset_index * math.cos(offset_angle_rad)
        
        # 地球半径(米)
        earth_radius = 6371000
        
        # 经纬度偏移计算
        dlon = dx / (earth_radius * math.cos(math.radians(JAMMER_LAT)) * math.pi / 180)
        dlat = dy / (earth_radius * math.pi / 180)
        
        target_lon = JAMMER_LON + dlon
        target_lat = JAMMER_LAT + dlat
        target_alt = START_ALTITUDE
        
        # 计算速度方向 (切线方向，垂直于半径)
        # 顺时针旋转时，速度方向为角度+90度
        velocity_angle = angle_deg + 90
        velocity_angle_rad = math.radians(velocity_angle)
        
        # 速度大小 (假设50m/s)
        speed = 50.0
        vx = speed * math.sin(velocity_angle_rad)
        vy = speed * math.cos(velocity_angle_rad)
        
        return {
            "lon": target_lon,
            "lat": target_lat,
            "alt": target_alt,
            "vx": vx,
            "vy": vy
        }
    
    def update_radius(self, delta_time: float):
        """更新旋转半径（逐渐收缩）
        
        参数:
            delta_time: 时间增量(秒)
        """
        if self.current_radius > self.end_radius:
            # 收缩半径
            self.current_radius -= self.radius_speed * delta_time
            # 确保不低于最小半径
            if self.current_radius < self.end_radius:
                self.current_radius = self.end_radius
                self.is_completed = True
    
    def update_angle(self, delta_time: float):
        """更新角度
        
        参数:
            delta_time: 时间增量(秒)
        """
        # 角度增量 = 速度 * 时间
        self.angle += ROTATION_SPEED * delta_time
        # 归一化到0-360
        self.angle = self.angle % 360.0
    
    def build_message(self) -> dict:
        """构建MQTT消息（支持多目标模式）"""
        # 更新时间戳
        current_timestamp = int(time.time())
        
        target_info_list = []
        
        if MULTI_TARGET_MODE:
            # 多目标模式：生成多个目标
            for i in range(TARGET_COUNT):
                pos = self.calculate_target_position(self.angle, offset_index=i)
                target_info_list.append({
                    "type": "四旋翼",
                    "class": "",
                    "id": TARGET_ID_BASE + i,
                    "location": [
                        round(pos["lon"], 14),
                        round(pos["lat"], 14),
                        round(pos["alt"], 6)
                    ],
                    "speed": [
                        round(pos["vx"], 1),
                        round(pos["vy"], 1),
                        0.0
                    ],
                    "acceleration": [],
                    "threat_value": 0.0,
                    "threat_grade": "",
                    "function": "",
                    "features": ""
                })
        else:
            # 单目标模式：只生成一个目标
            pos = self.calculate_target_position(self.angle)
            target_info_list.append({
                "type": "四旋翼",
                "class": "",
                "id": TARGET_ID_BASE,
                "location": [
                    round(pos["lon"], 14),
                    round(pos["lat"], 14),
                    round(pos["alt"], 6)
                ],
                "speed": [
                    round(pos["vx"], 1),
                    round(pos["vy"], 1),
                    0.0
                ],
                "acceleration": [],
                "threat_value": 0.0,
                "threat_grade": "",
                "function": "",
                "features": ""
            })
        
        message = {
            "time": current_timestamp,
            "sensor_type": "AA00",
            "sensor_list": [
                "AA01-0",
                "AA01-1"
            ],
            "sensor_group_id": 1,
            "target_number": len(target_info_list),
            "target_info": target_info_list
        }
        
        return message
    
    def publish_target(self) -> bool:
        """发布目标消息"""
        message = self.build_message()
        
        try:
            payload = json.dumps(message, ensure_ascii=False)
            result = self.client.publish(MQTT_TOPIC, payload, qos=1)
            
            if result.rc == mqtt.MQTT_ERR_SUCCESS:
                # 打印详细信息
                if MULTI_TARGET_MODE:
                    print(f"📍 [{datetime.now().strftime('%H:%M:%S')}] "
                          f"角度: {self.angle:.1f}° | "
                          f"目标数量: {TARGET_COUNT} | "
                          f"目标间距: {TARGET_SPACING}m")
                    for i in range(TARGET_COUNT):
                        pos = self.calculate_target_position(self.angle, offset_index=i)
                        print(f"   目标{i+1}: ({pos['lon']:.6f}, {pos['lat']:.6f}, {pos['alt']:.1f}m)")
                else:
                    pos = self.calculate_target_position(self.angle)
                    print(f"📍 [{datetime.now().strftime('%H:%M:%S')}] "
                          f"角度: {self.angle:.1f}° | "
                          f"位置: ({pos['lon']:.6f}, {pos['lat']:.6f}, {pos['alt']:.1f}m) | "
                          f"速度: ({pos['vx']:.1f}, {pos['vy']:.1f}) m/s")
                return True
            else:
                print(f"❌ 发布失败，错误码: {result.rc}")
                return False
                
        except Exception as e:
            print(f"❌ 发布异常: {e}")
            return False


def main():
    print("=" * 60)
    print("🚀 MQTT目标模拟器启动")
    print("=" * 60)
    print(f"📡 MQTT服务器: {MQTT_BROKER}:{MQTT_PORT}")
    print(f"📤 发布主题: {MQTT_TOPIC}")
    print(f"🎯 干扰机位置: ({JAMMER_LON}, {JAMMER_LAT}, {JAMMER_ALT}m)")
    print(f"🔄 收缩范围: {ROTATION_RADIUS_START}m → {ROTATION_RADIUS_END}m | 起始高度: {START_ALTITUDE}m")
    print(f"⚡ 收缩速度: {ROTATION_RADIUS_SPEED}m/s | 旋转速度: {ROTATION_SPEED}°/s")
    print(f"⏱️  发送间隔: {PUBLISH_INTERVAL}s")
    if MULTI_TARGET_MODE:
        print(f"🎯 多目标模式: 启用 | 目标数量: {TARGET_COUNT} | 目标间距: {TARGET_SPACING}m")
        print(f"   用于测试瞄准策略:")
        print(f"   - 一对一瞄准: 选择最近的目标")
        print(f"   - 多目标同时瞄准: 合并距离 < {TARGET_SPACING}m 的目标")
        print(f"   - 就近瞄准: 选择距离最近的目标")
    else:
        print(f"🎯 单目标模式: 启用")
    print("=" * 60)
    
    # 创建模拟器
    simulator = TargetSimulatorMQTT()
    
    # 连接MQTT
    if not simulator.connect():
        return
    
    print("\n📊 开始发送目标数据 (按 Ctrl+C 停止)...\n")
    
    try:
        last_time = time.time()
        while True:
            current_time = time.time()
            delta_time = current_time - last_time
            
            # 更新半径（收缩）
            if not simulator.is_completed:
                simulator.update_radius(delta_time)
            
            # 发布目标
            simulator.publish_target()
            
            # 更新角度
            simulator.update_angle(delta_time)
            last_time = current_time
            
            # 等待发送间隔
            time.sleep(PUBLISH_INTERVAL)
            
    except KeyboardInterrupt:
        print("\n\n⏹️  用户中断，正在停止...")
    finally:
        simulator.disconnect()
        print("✅ 程序已退出")


if __name__ == "__main__":
    main()