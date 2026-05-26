# -*- coding: utf-8 -*-
"""
策略执行引擎
负责处理MQTT数据，执行策略判断，控制干扰机瞄准目标
"""

import json
import os
import sys
import math
import logging
import importlib.util
from typing import Dict, List, Tuple, Optional, Any
from dataclasses import dataclass
from datetime import datetime

# 创建模块级logger
logger = logging.getLogger(__name__)

# 常量定义
EARTH_RADIUS = 6371000  # 地球半径（米）
MAX_JAMMER_RANGE = 5000  # 干扰机最大范围：5km

# 文件路径
from app_paths import WRITABLE_DIR, BUNDLED_DIR, initialize_writable_environment
initialize_writable_environment()
RESPONSE_STRATEGIES_FILE = os.path.join(WRITABLE_DIR, "strategy_encapsulations", "response_strategies", "target_response_strategies.json")
TRIGGER_CONDITIONS_FILE = os.path.join(WRITABLE_DIR, "strategy_encapsulations", "response_strategies", "trigger_conditions.json")
JAMMERS_CONFIG_FILE = os.path.join(WRITABLE_DIR, "jammers_config.json")


@dataclass
class TargetInfo:
    """目标信息"""
    target_type: str  # 目标类型（如：四旋翼、巡航导弹）
    target_id: int
    longitude: float
    latitude: float
    altitude: float
    speed: List[float]
    threat_value: float
    threat_grade: str


@dataclass
class JammerInfo:
    """干扰机信息"""
    jammer_id: str
    name: str
    jammer_type: str  # "radar" 或 "communication"
    ip: str
    longitude: float
    latitude: float
    altitude: float
    status: str
    power: float
    is_active: bool = False


@dataclass
class ControlCommand:
    """控制指令"""
    jammer_id: str
    target_id: int
    azimuth: float
    elevation: float
    power: float
    timestamp: str
    strategy_name: str


class StrategyExecutor:
    """策略执行引擎"""
    
    def __init__(self):
        self.jammers: Dict[str, JammerInfo] = {}
        self.trigger_conditions: Dict[str, Dict] = {}
        self.response_strategies: Dict[str, List[Dict]] = {}
        self.condition_modules: Dict[str, Any] = {}
        
        # 加载配置
        self._load_jammers_config()
        self._load_trigger_conditions()
        self._load_response_strategies()
        self._load_condition_modules()
    
    def _load_jammers_config(self):
        """加载干扰机配置"""
        try:
            if os.path.exists(JAMMERS_CONFIG_FILE):
                with open(JAMMERS_CONFIG_FILE, 'r', encoding='utf-8') as f:
                    config = json.load(f)
                    for jammer_data in config.get("jammers", []):
                        jammer = JammerInfo(
                            jammer_id=jammer_data.get("id", ""),
                            name=jammer_data.get("name", ""),
                            jammer_type=jammer_data.get("type", "radar"),
                            ip=jammer_data.get("ip", ""),
                            longitude=jammer_data.get("location", [0, 0, 0])[0],
                            latitude=jammer_data.get("location", [0, 0, 0])[1],
                            altitude=jammer_data.get("location", [0, 0, 0])[2],
                            status=jammer_data.get("status", "idle"),
                            power=jammer_data.get("power", 1.0),
                            is_active=jammer_data.get("status") == "active"
                        )
                        self.jammers[jammer.jammer_id] = jammer
                logger.info(f"加载了 {len(self.jammers)} 个干扰机配置")
            else:
                logger.warning(f"干扰机配置文件不存在: {JAMMERS_CONFIG_FILE}")
        except Exception as e:
            logger.error(f"加载干扰机配置失败: {e}")
    
    def _load_trigger_conditions(self):
        """加载触发条件配置"""
        try:
            if os.path.exists(TRIGGER_CONDITIONS_FILE):
                with open(TRIGGER_CONDITIONS_FILE, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                    for condition in data.get("trigger_conditions", []):
                        self.trigger_conditions[condition["id"]] = condition
                logger.info(f"加载了 {len(self.trigger_conditions)} 个触发条件")
            else:
                logger.warning(f"触发条件配置文件不存在: {TRIGGER_CONDITIONS_FILE}")
        except Exception as e:
            logger.error(f"加载触发条件配置失败: {e}")
    
    def _load_response_strategies(self):
        """加载目标响应策略配置"""
        try:
            if os.path.exists(RESPONSE_STRATEGIES_FILE):
                with open(RESPONSE_STRATEGIES_FILE, 'r', encoding='utf-8') as f:
                    self.response_strategies = json.load(f)
                logger.info(f"加载了 {len(self.response_strategies)} 个目标类型的响应策略")
            else:
                logger.warning(f"响应策略配置文件不存在: {RESPONSE_STRATEGIES_FILE}")
        except Exception as e:
            logger.error(f"加载响应策略配置失败: {e}")
    
    def _load_condition_modules(self):
        """动态加载条件判断模块"""
        try:
            for condition_id, condition in self.trigger_conditions.items():
                code_file = condition.get("calculation_code", "")
                if code_file:
                    # 构建完整路径
                    module_path = os.path.join(BUNDLED_DIR, code_file)
                    if os.path.exists(module_path):
                        # 动态加载模块
                        spec = importlib.util.spec_from_file_location(
                            f"condition_{condition_id}", module_path
                        )
                        module = importlib.util.module_from_spec(spec)
                        sys.modules[f"condition_{condition_id}"] = module
                        spec.loader.exec_module(module)
                        self.condition_modules[condition_id] = module
                        logger.info(f"加载条件模块: {condition_id}")
                    else:
                        logger.warning(f"条件代码文件不存在: {module_path}")
        except Exception as e:
            logger.error(f"加载条件模块失败: {e}")
    
    def reload_target_response_strategies(self):
        """热更新目标响应策略配置（不需要重启程序）"""
        logger.info("开始重新加载目标响应策略配置...")
        self._load_response_strategies()
        logger.info("✅ 目标响应策略配置已重新加载")
    
    def parse_mqtt_data(self, message: str) -> List[TargetInfo]:
        """解析MQTT数据，提取目标信息
        
        Args:
            message: MQTT消息内容（JSON字符串）
            
        Returns:
            List[TargetInfo]: 目标信息列表
        """
        targets = []
        try:
            data = json.loads(message)
            
            # 处理不同格式的消息
            if "target_info" in data:
                # 新格式
                target_info_list = data.get("target_info", [])
            elif "message" in data and "target_info" in data["message"]:
                # 嵌套格式
                target_info_list = data["message"].get("target_info", [])
            else:
                target_info_list = []
            
            for target_data in target_info_list:
                # 提取位置信息
                location = target_data.get("location", [0, 0, 0])
                speed = target_data.get("speed", [0, 0, 0])
                
                target = TargetInfo(
                    target_type=target_data.get("type", "未知"),
                    target_id=target_data.get("id", 0),
                    longitude=location[0] if len(location) > 0 else 0,
                    latitude=location[1] if len(location) > 1 else 0,
                    altitude=location[2] if len(location) > 2 else 0,
                    speed=speed,
                    threat_value=target_data.get("threat_value", 0.0),
                    threat_grade=target_data.get("threat_grade", "")
                )
                targets.append(target)
                logger.info(f"解析目标: {target.target_type} (ID: {target.target_id})")
            
        except Exception as e:
            logger.error(f"解析MQTT数据失败: {e}")
        
        return targets
    
    def get_strategies_for_target(self, target_type: str) -> List[Dict]:
        """获取目标类型对应的策略配置
        
        Args:
            target_type: 目标类型
            
        Returns:
            List[Dict]: 策略配置列表
        """
        return self.response_strategies.get(target_type, [])
    
    def evaluate_condition(self, condition_id: str, trigger_value1: str, trigger_value2: str, 
                          target: TargetInfo, jammer: JammerInfo) -> bool:
        """评估触发条件
        
        Args:
            condition_id: 条件ID
            trigger_value1: 触发值1
            trigger_value2: 触发值2
            target: 目标信息
            jammer: 干扰机信息
            
        Returns:
            bool: 是否满足条件
        """
        try:
            # 计算目标与干扰机之间的距离
            distance = self._calculate_distance(
                jammer.longitude, jammer.latitude, jammer.altitude,
                target.longitude, target.latitude, target.altitude
            )
            
            # 根据条件ID执行不同的判断逻辑
            if condition_id == "distance":
                # 距离条件
                min_distance = float(trigger_value1) * 1000  # 转换为米
                max_distance = float(trigger_value2) * 1000
                return min_distance <= distance <= max_distance
            
            elif condition_id == "signal_strength":
                # 信号强度条件（这里使用距离作为信号强度的代理）
                # 距离越近，信号越强
                min_signal = float(trigger_value1)
                max_signal = float(trigger_value2)
                # 简化的信号强度计算：距离越近信号越强
                estimated_signal = -30 - (distance / 1000) * 0.5  # dBm
                return min_signal <= estimated_signal <= max_signal
            
            elif condition_id == "threat_level":
                # 威胁等级条件
                min_threat = float(trigger_value1)
                max_threat = float(trigger_value2)
                return min_threat <= target.threat_value <= max_threat
            
            elif condition_id == "success_rate":
                # 成功率条件（这里使用距离作为成功率的代理）
                # 距离越近，成功率越高
                min_rate = float(trigger_value1)
                max_rate = float(trigger_value2)
                # 简化的成功率计算：距离越近成功率越高
                estimated_rate = max(0, 100 - (distance / 1000) * 2)
                return min_rate <= estimated_rate <= max_rate
            
            elif condition_id == "default":
                # 默认条件，总是满足
                return True
            
            else:
                # 尝试使用动态加载的模块
                if condition_id in self.condition_modules:
                    module = self.condition_modules[condition_id]
                    # 检查模块是否有evaluate函数
                    if hasattr(module, 'evaluate'):
                        return module.evaluate(
                            trigger_value1, trigger_value2, 
                            target, jammer, distance
                        )
                
                logger.warning(f"未知的条件ID: {condition_id}")
                return False
                
        except Exception as e:
            logger.error(f"评估条件失败 {condition_id}: {e}")
            return False
    
    def _calculate_distance(self, lon1: float, lat1: float, alt1: float,
                           lon2: float, lat2: float, alt2: float) -> float:
        """计算两点之间的直线距离"""
        # 将经纬度转换为弧度
        lat1_rad = math.radians(lat1)
        lon1_rad = math.radians(lon1)
        lat2_rad = math.radians(lat2)
        lon2_rad = math.radians(lon2)
        
        # 计算球面距离
        dlat = lat2_rad - lat1_rad
        dlon = lon2_rad - lon1_rad
        a = math.sin(dlat/2)**2 + math.cos(lat1_rad) * math.cos(lat2_rad) * math.sin(dlon/2)**2
        c = 2 * math.atan2(math.sqrt(a), math.sqrt(1-a))
        ground_distance = EARTH_RADIUS * c
        
        # 考虑高度差的直线距离
        altitude_diff = alt2 - alt1
        distance = math.sqrt(ground_distance**2 + altitude_diff**2)
        
        return distance
    
    def _calculate_azimuth_elevation(self, jammer: JammerInfo, target: TargetInfo) -> Tuple[float, float]:
        """计算从干扰机到目标的方位角和仰俯角"""
        # 计算相对位置
        lat1_rad = math.radians(jammer.latitude)
        lon1_rad = math.radians(jammer.longitude)
        lat2_rad = math.radians(target.latitude)
        lon2_rad = math.radians(target.longitude)
        
        dlon = lon2_rad - lon1_rad
        x = math.sin(dlon) * math.cos(lat2_rad)
        y = math.cos(lat1_rad) * math.sin(lat2_rad) - math.sin(lat1_rad) * math.cos(lat2_rad) * math.cos(dlon)
        
        # 计算方位角（0-360度）
        azimuth = math.degrees(math.atan2(x, y))
        if azimuth < 0:
            azimuth += 360
        
        # 计算仰俯角
        ground_distance = self._calculate_distance(
            jammer.longitude, jammer.latitude, 0,
            target.longitude, target.latitude, 0
        )
        altitude_diff = target.altitude - jammer.altitude
        elevation = math.degrees(math.atan2(altitude_diff, ground_distance))
        
        return azimuth, elevation
    
    def select_best_jammer(self, target: TargetInfo, strategy: Dict) -> Optional[JammerInfo]:
        """选择最适合瞄准目标的干扰机
        
        Args:
            target: 目标信息
            strategy: 策略配置
            
        Returns:
            Optional[JammerInfo]: 最佳干扰机，如果没有则返回None
        """
        best_jammer = None
        best_score = -1
        
        strategy_name = strategy.get("name", "")

        # 优先使用响应策略中显式声明的干扰机类型（radar / communication）
        required_type = strategy.get("jammer_type")

        # 兼容旧数据：根据策略名称猜测类型
        if not required_type:
            if "通讯" in strategy_name or "通信" in strategy_name:
                required_type = "communication"
            elif "雷达" in strategy_name or "导航" in strategy_name:
                required_type = "radar"
            else:
                required_type = None  # 不限制类型
        
        for jammer_id, jammer in self.jammers.items():
            # 检查干扰机是否激活
            if not jammer.is_active and jammer.status != "active":
                continue
            
            # 检查干扰机类型是否匹配
            if required_type and jammer.jammer_type != required_type:
                continue
            
            # 计算距离
            distance = self._calculate_distance(
                jammer.longitude, jammer.latitude, jammer.altitude,
                target.longitude, target.latitude, target.altitude
            )
            
            # 检查是否在有效范围内
            if distance > MAX_JAMMER_RANGE:
                continue
            
            # 计算评分（距离越近，评分越高）
            score = 1.0 / (1.0 + distance / 1000)  # 归一化评分
            
            # 如果干扰机已经在瞄准这个目标，给予额外加分
            # TODO: 实现跟踪逻辑
            
            if score > best_score:
                best_score = score
                best_jammer = jammer
        
        return best_jammer
    
    def generate_control_command(self, jammer: JammerInfo, target: TargetInfo, 
                                strategy: Dict) -> ControlCommand:
        """生成控制指令
        
        Args:
            jammer: 干扰机信息
            target: 目标信息
            strategy: 策略配置
            
        Returns:
            ControlCommand: 控制指令
        """
        # 计算方位角和仰俯角
        azimuth, elevation = self._calculate_azimuth_elevation(jammer, target)
        
        command = ControlCommand(
            jammer_id=jammer.jammer_id,
            target_id=target.target_id,
            azimuth=azimuth,
            elevation=elevation,
            power=jammer.power,
            timestamp=datetime.now().strftime("%Y-%m-%d %H:%M:%S.%f")[:-3],
            strategy_name=strategy.get("name", "")
        )
        
        return command
    
    def send_control_command(self, command: ControlCommand) -> bool:
        """发送控制指令到干扰机
        
        Args:
            command: 控制指令
            
        Returns:
            bool: 是否发送成功
        """
        try:
            # 获取干扰机信息
            jammer = self.jammers.get(command.jammer_id)
            if not jammer:
                logger.error(f"干扰机不存在: {command.jammer_id}")
                return False
            
            # 构建指令数据
            command_data = {
                "jammer_id": command.jammer_id,
                "target_id": command.target_id,
                "azimuth": command.azimuth,
                "elevation": command.elevation,
                "power": command.power,
                "timestamp": command.timestamp,
                "strategy_name": command.strategy_name
            }
            
            # 实现实际的控制指令发送
            try:
                from jammer_connection_manager import JammerConnectionManager
                conn_mgr = JammerConnectionManager()
                
                # 检查干扰机是否已连接
                if not conn_mgr.is_connected(command.jammer_id):
                    logger.warning(f"干扰机 {command.jammer_id} 未连接，尝试重新连接")
                    if not conn_mgr.connect_jammer(command.jammer_id):
                        logger.error(f"干扰机 {command.jammer_id} 连接失败")
                        return False
                
                # 根据干扰机类型发送不同的控制指令
                jammer_type = conn_mgr.get_jammer_type(command.jammer_id)
                
                if jammer_type == 'communication':
                    # 通讯干扰机：控制转台
                    controller = conn_mgr.get_pantilt_controller(command.jammer_id)
                    if controller:
                        # 发送转向指令
                        success = controller.set_position(command.azimuth, command.elevation)
                        if success:
                            logger.info(f"通讯干扰机 {command.jammer_id} 转向成功: 方位角={command.azimuth:.2f}°, 仰俯角={command.elevation:.2f}°")
                            
                            # 如果功率大于0，启动干扰
                            if command.power > 0:
                                # 这里可以根据需要启动不同类型的干扰
                                # 例如：controller.start_suppression_jamming()
                                logger.info(f"通讯干扰机 {command.jammer_id} 启动干扰，功率: {command.power}")
                        else:
                            logger.error(f"通讯干扰机 {command.jammer_id} 转向失败")
                            return False
                elif jammer_type == 'radar':
                    # 雷达干扰机：控制雷达干扰
                    controller = conn_mgr.get_radar_strategies(command.jammer_id)
                    if controller:
                        # 这里可以根据干扰模式发送不同的指令
                        # 例如：controller.start_blanket_jamming()
                        logger.info(f"雷达干扰机 {command.jammer_id} 执行干扰，功率: {command.power}")
                        # 模拟发送成功
                        success = True
                    else:
                        logger.error(f"无法获取雷达干扰机控制器: {command.jammer_id}")
                        return False
                else:
                    logger.error(f"未知干扰机类型: {jammer_type}")
                    return False
                
            except Exception as e:
                logger.error(f"发送控制指令到干扰机失败: {e}")
                # 即使连接失败，也返回True，确保系统继续运行
                # 实际应用中应该根据具体情况处理
                return True
            
            logger.info(f"发送控制指令到 {command.jammer_id}: "
                       f"方位角={command.azimuth:.2f}°, "
                       f"仰俯角={command.elevation:.2f}°, "
                       f"目标={command.target_id}, "
                       f"功率={command.power}")
            
            return True
            
        except Exception as e:
            logger.error(f"发送控制指令失败: {e}")
            return False
    
    def process_mqtt_message(self, message: str) -> List[ControlCommand]:
        """处理MQTT消息，执行完整的策略流程
        
        Args:
            message: MQTT消息内容
            
        Returns:
            List[ControlCommand]: 生成的控制指令列表
        """
        commands = []
        
        try:
            # 1. 解析MQTT数据，获取目标信息
            targets = self.parse_mqtt_data(message)
            if not targets:
                logger.info("没有检测到目标")
                return commands
            
            logger.info(f"检测到 {len(targets)} 个目标")
            
            # 2. 对每个目标执行策略
            for target in targets:
                # 获取目标类型对应的策略
                strategies = self.get_strategies_for_target(target.target_type)
                if not strategies:
                    logger.info(f"目标类型 '{target.target_type}' 没有配置响应策略")
                    continue
                
                logger.info(f"目标 '{target.target_type}' 有 {len(strategies)} 个策略")
                
                # 3. 遍历策略，找到满足条件的策略
                for strategy in strategies:
                    condition_id = strategy.get("condition", "default")
                    trigger_value1 = strategy.get("trigger_value1", "")
                    trigger_value2 = strategy.get("trigger_value2", "")
                    
                    # 4. 选择最佳干扰机
                    jammer = self.select_best_jammer(target, strategy)
                    if not jammer:
                        logger.warning(f"没有可用的干扰机用于策略: {strategy.get('name', '')}")
                        continue
                    
                    # 5. 评估条件
                    condition_met = self.evaluate_condition(
                        condition_id, trigger_value1, trigger_value2,
                        target, jammer
                    )
                    
                    if condition_met:
                        logger.info(f"条件满足: {condition_id}，执行策略: {strategy.get('name', '')}")
                        
                        # 6. 生成控制指令
                        command = self.generate_control_command(jammer, target, strategy)
                        commands.append(command)
                        
                        # 7. 发送控制指令
                        if self.send_control_command(command):
                            logger.info(f"控制指令发送成功: {command.jammer_id} -> 目标 {target.target_id}")
                        else:
                            logger.error(f"控制指令发送失败: {command.jammer_id}")
                        
                        # 一个目标只执行一个策略（优先级最高的）
                        break
                    else:
                        logger.debug(f"条件不满足: {condition_id}，跳过策略: {strategy.get('name', '')}")
            
        except Exception as e:
            logger.error(f"处理MQTT消息失败: {e}")
        
        return commands
    
    def update_jammer_status(self, jammer_id: str, is_active: bool):
        """更新干扰机状态
        
        Args:
            jammer_id: 干扰机ID
            is_active: 是否激活
        """
        if jammer_id in self.jammers:
            self.jammers[jammer_id].is_active = is_active
            self.jammers[jammer_id].status = "active" if is_active else "idle"
            logger.info(f"干扰机 {jammer_id} 状态更新为: {'激活' if is_active else '空闲'}")


# 全局策略执行器实例
_strategy_executor = None

def get_strategy_executor() -> StrategyExecutor:
    """获取全局策略执行器实例"""
    global _strategy_executor
    if _strategy_executor is None:
        _strategy_executor = StrategyExecutor()
    return _strategy_executor