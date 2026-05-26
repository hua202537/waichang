#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
MQTT消息处理与干扰策略执行集成模块

功能：
1. 从MQTT接收目标数据
2. 解析并识别目标类型
3. 从配置文件加载干扰策略
4. 选择最近的干扰机
5. 执行对应的干扰控制命令
"""
import sys
import os
import json
from typing import Dict, List, Optional, Tuple
from dataclasses import dataclass

# 导入干扰策略模块
from radar_ctl.radar_controller import RadarStrategies
from app_paths import WRITABLE_DIR

@dataclass
class TargetInfo:
    """目标信息数据类"""
    id: int
    target_type: str
    location: List[float]  # [longitude, latitude, altitude]
    speed: float = 0.0
    heading: float = 0.0
    confidence: float = 1.0

@dataclass
class JammerInfo:
    """干扰机信息数据类"""
    id: str
    name: str
    jammer_type: str  # 'radar' or 'communication'
    location: List[float]
    status: str = "idle"
    power: float = 1.0
    azimuth: float = 0.0  # 方位角（机器当前朝向，实时更新）
    elevation: float = 0.0  # 俯仰角（机器当前朝向，实时更新）
    default_azimuth: float = 0.0  # 默认方位角（安装时的初始角度）
    default_elevation: float = 0.0  # 默认俯仰角（安装时的初始角度）

class JammingStrategyExecutor:
    """干扰策略执行器类"""
    
    def __init__(self):
        self.radar_strategies = RadarStrategies()
        self.jammers: List[JammerInfo] = []
        self.targets: List[TargetInfo] = []
        self.execution_history = []
    
    def add_jammer(self, jammer: JammerInfo):
        """添加干扰机"""
        self.jammers.append(jammer)
        print(f"添加干扰机: {jammer.name} ({jammer.jammer_type})")

    def save_jammers_to_config(self, config_file: str = None):
        """保存干扰机信息到配置文件"""
        if config_file is None:
            config_file = os.path.join(WRITABLE_DIR, 'jammers_config.json')
        
        try:
            # 准备配置数据
            config = {
                'jammers': []
            }
            
            for jammer in self.jammers:
                jammer_data = {
                    'id': jammer.id,
                    'name': jammer.name,
                    'type': jammer.jammer_type,
                    'ip': getattr(jammer, 'ip', ''),  # 兼容性：如果没有ip字段则设为空
                    'location': jammer.location,
                    'status': jammer.status,
                    'power': jammer.power,
                    'azimuth': jammer.azimuth,  # 实时角度（控制指令更新）
                    'elevation': jammer.elevation,  # 实时角度（控制指令更新）
                    'default_azimuth': getattr(jammer, 'default_azimuth', 0.0),  # 默认角度（安装时设置）
                    'default_elevation': getattr(jammer, 'default_elevation', 0.0)  # 默认角度（安装时设置）
                }
                config['jammers'].append(jammer_data)
            
            # 保存到文件
            with open(config_file, 'w', encoding='utf-8') as f:
                json.dump(config, f, ensure_ascii=False, indent=4)
            
            print(f"干扰机配置已保存到: {config_file}")
            return True
            
        except Exception as e:
            print(f"保存干扰机配置失败: {e}")
            return False

    def load_jammers_from_config(self, config_file: str = None):
        """从配置文件加载干扰机信息"""
        if config_file is None:
            config_file = os.path.join(WRITABLE_DIR, 'jammers_config.json')
        
        try:
            if os.path.exists(config_file):
                with open(config_file, 'r', encoding='utf-8') as f:
                    config = json.load(f)
                
                for jammer_data in config.get('jammers', []):
                    jammer = JammerInfo(
                        id=jammer_data['id'],
                        name=jammer_data['name'],
                        jammer_type=jammer_data['type'],
                        location=jammer_data['location'],
                        status=jammer_data.get('status', 'idle'),
                        power=jammer_data.get('power', 1.0),
                        azimuth=jammer_data.get('azimuth', 0.0),  # 加载实时角度
                        elevation=jammer_data.get('elevation', 0.0),  # 加载实时角度
                        default_azimuth=jammer_data.get('default_azimuth', 0.0),  # 加载默认角度
                        default_elevation=jammer_data.get('default_elevation', 0.0)  # 加载默认角度
                    )
                    self.add_jammer(jammer)
            else:
                print(f"干扰机配置文件不存在: {config_file}")
        except Exception as e:
            print(f"加载干扰机配置失败: {e}")
    
    def parse_mqtt_message(self, message_data: Dict) -> List[TargetInfo]:
        """解析MQTT消息，提取目标信息"""
        targets = []
        
        # 尝试从标准格式解析
        if 'targets' in message_data:
            for target_data in message_data['targets']:
                target = TargetInfo(
                    id=target_data.get('id', 0),
                    target_type=target_data.get('type', target_data.get('target_type', '其它')),
                    location=target_data.get('location', [0, 0, 0]),
                    speed=target_data.get('speed', 0),
                    heading=target_data.get('heading', 0),
                    confidence=target_data.get('confidence', 1.0)
                )
                targets.append(target)
        
        # 尝试从target_info数组解析
        elif 'target_info' in message_data:
            for target_data in message_data['target_info']:
                target = TargetInfo(
                    id=target_data.get('id', target_data.get('ID', 0)),
                    target_type=target_data.get('type', target_data.get('target_type', '其它')),
                    location=target_data.get('location', [0, 0, 0]),
                    speed=target_data.get('speed', 0),
                    heading=target_data.get('heading', 0),
                    confidence=target_data.get('confidence', 1.0)
                )
                targets.append(target)
        
        # 尝试从单目标格式解析
        elif 'id' in message_data:
            target = TargetInfo(
                id=message_data.get('id', 0),
                target_type=message_data.get('type', message_data.get('target_type', '其它')),
                location=message_data.get('location', [0, 0, 0]),
                speed=message_data.get('speed', 0),
                heading=message_data.get('heading', 0),
                confidence=message_data.get('confidence', 1.0)
            )
            targets.append(target)
        
        self.targets = targets
        return targets
    
    def process_targets(self) -> List[Dict]:
        """处理所有目标，选择干扰机并生成控制命令"""
        results = []
        
        for target in self.targets:
            print(f"\n处理目标: ID={target.id}, 类型={target.target_type}")
            
            # 1. 选择最近的干扰机
            jammer_dict = {
                'id': '',
                'name': '',
                'type': '',
                'location': []
            }
            
            best_jammer = self.radar_strategies.select_best_jammer(
                {'location': target.location},
                [{'id': j.id, 'name': j.name, 'type': j.jammer_type, 'location': j.location} 
                 for j in self.jammers]
            )
            
            if best_jammer:
                jammer_info = next((j for j in self.jammers if j.id == best_jammer['id']), None)
                if jammer_info:
                    jammer_dict = {
                        'id': jammer_info.id,
                        'name': jammer_info.name,
                        'type': jammer_info.jammer_type,
                        'location': jammer_info.location,
                        'azimuth': best_jammer.get('azimuth', 0.0),
                        'elevation': best_jammer.get('elevation', 0.0),
                        'distance': best_jammer.get('distance', 0.0)
                    }
                    
                    # 2. 获取干扰策略
                    strategy = self.radar_strategies.get_strategy_for_target(
                        target.target_type, 
                        jammer_info.jammer_type
                    )
                    
                    # 3. 选择干扰模式
                    mode_params = self.radar_strategies.select_jamming_mode(strategy)
                    
                    if mode_params:
                        result = {
                            'target_id': target.id,
                            'target_type': target.target_type,
                            'target_location': target.location,
                            'jammer': jammer_dict,
                            'mode': mode_params['mode'],
                            'params': mode_params['params'],
                            'strategy': strategy,
                            'azimuth': best_jammer.get('azimuth', 0.0),
                            'elevation': best_jammer.get('elevation', 0.0),
                            'distance': best_jammer.get('distance', 0.0)
                        }
                        results.append(result)
                        
                        print(f"  选择干扰机: {jammer_info.name} ({jammer_info.jammer_type})")
                        print(f"  方位角: {best_jammer.get('azimuth', 0.0):.2f}°, 俯仰角: {best_jammer.get('elevation', 0.0):.2f}°")
                        print(f"  距离: {best_jammer.get('distance', 0.0):.2f}m")
                        print(f"  干扰模式: {mode_params['mode']}")
                        print(f"  干扰参数: {mode_params['params']}")
                    else:
                        print(f"  未找到合适的干扰模式")
                else:
                    print(f"  未找到干扰机信息")
            else:
                print(f"  未找到可用的干扰机")
        
        self.execution_history.extend(results)
        return results
    
    def execute_all_commands(self, connect_devices: bool = False) -> List[Tuple[bool, str]]:
        """执行所有干扰控制命令"""
        results = []
        
        # 连接设备（如果需要）
        if connect_devices:
            success, msg = self.radar_strategies.connect()
            if not success:
                print(f"设备连接失败: {msg}")
                return [(False, msg)]
        
        # 执行每个目标的干扰命令
        for result in self.execution_history:
            print(f"\n执行目标 {result['target_id']} 的干扰控制:")
            print(f"  干扰机: {result['jammer']['name']}")
            print(f"  模式: {result['mode']}")
            
            # 调用雷达干扰策略执行
            success, msg = self.radar_strategies.execute_jamming_strategy(
                {'type': result['target_type'], 'location': result['target_location']},
                {'type': result['jammer']['type'], 'location': result['jammer']['location']}
            )
            
            results.append((success, msg))
            
            if success:
                print(f"  ✓ 干扰执行成功")
            else:
                print(f"  ✗ 干扰执行失败: {msg}")
        
        return results
    
    def generate_control_commands(self) -> List[Dict]:
        """生成干扰控制命令（不执行）"""
        commands = []
        
        for result in self.execution_history:
            command = {
                'target_id': result['target_id'],
                'target_type': result['target_type'],
                'jammer_id': result['jammer']['id'],
                'jammer_name': result['jammer']['name'],
                'jammer_type': result['jammer']['type'],
                'mode': result['mode'],
                'params': result['params'],
                'azimuth': result.get('azimuth', 0.0),
                'elevation': result.get('elevation', 0.0),
                'distance': result.get('distance', 0.0),
                'timestamp': None  # 可添加时间戳
            }
            commands.append(command)
        
        return commands
    
    def print_summary(self):
        """打印执行摘要"""
        print("\n" + "=" * 60)
        print("干扰策略执行摘要")
        print("=" * 60)
        print(f"已加载干扰机数量: {len(self.jammers)}")
        print(f"已处理目标数量: {len(self.targets)}")
        print(f"生成控制命令数量: {len(self.execution_history)}")
        
        if self.execution_history:
            print("\n各目标干扰策略:")
            for i, result in enumerate(self.execution_history, 1):
                print(f"  {i}. 目标 {result['target_id']} ({result['target_type']})")
                print(f"     干扰机: {result['jammer']['name']} ({result['jammer']['type']})")
                print(f"     方位角: {result.get('azimuth', 0.0):.2f}°, 俯仰角: {result.get('elevation', 0.0):.2f}°")
                print(f"     距离: {result.get('distance', 0.0):.2f}m")
                print(f"     模式: {result['mode']}")
                print(f"     参数: {result['params']}")
        
        print("=" * 60)


def demo():
    """演示集成功能"""
    print("\n" + "=" * 60)
    print("  MQTT消息处理与干扰策略执行 - 集成演示")
    print("=" * 60 + "\n")
    
    # 创建执行器
    executor = JammingStrategyExecutor()
    
    # 添加干扰机
    executor.add_jammer(JammerInfo(
        id="radar_jammer_1",
        name="雷达干扰机1号",
        jammer_type="radar",
        location=[112.8700, 28.3500, 0]
    ))
    
    executor.add_jammer(JammerInfo(
        id="comm_jammer_1",
        name="通信干扰机1号",
        jammer_type="communication",
        location=[112.8800, 28.3550, 0]
    ))
    
    # 模拟MQTT接收到的消息
    mqtt_message = {
        "topic": "pg_data_processor_finish",
        "payload": {
            "target_info": [
                {
                    "id": 10001,
                    "type": "四旋翼",
                    "location": [112.8756, 28.3534, 295.7317],
                    "speed": 30.5,
                    "heading": 180.0
                },
                {
                    "id": 10002,
                    "type": "战斗机",
                    "location": [112.8850, 28.3580, 8000.0],
                    "speed": 400.0,
                    "heading": 90.0
                },
                {
                    "id": 10003,
                    "type": "巡航导弹",
                    "location": [112.8900, 28.3620, 800.0],
                    "speed": 250.0,
                    "heading": 45.0
                }
            ]
        }
    }
    
    print("接收到的MQTT消息:")
    print(f"  Topic: {mqtt_message['topic']}")
    print(f"  目标数量: {len(mqtt_message['payload']['target_info'])}")
    
    # 解析消息
    print("\n解析MQTT消息...")
    targets = executor.parse_mqtt_message(mqtt_message['payload'])
    print(f"解析到 {len(targets)} 个目标")
    
    # 处理目标并生成控制命令
    print("\n处理目标并选择干扰机...")
    results = executor.process_targets()
    
    # 打印摘要
    executor.print_summary()
    
    # 生成控制命令（模拟）
    print("\n生成的干扰控制命令:")
    commands = executor.generate_control_commands()
    for cmd in commands:
        print(f"\n命令 {cmd['target_id']}:")
        print(f"  目标: {cmd['target_type']} (ID: {cmd['target_id']})")
        print(f"  干扰机: {cmd['jammer_name']} ({cmd['jammer_type']})")
        print(f"  模式: {cmd['mode']}")
        print(f"  参数: {cmd['params']}")
    
    return executor, commands


if __name__ == "__main__":
    executor, commands = demo()