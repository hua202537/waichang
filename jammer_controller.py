"""
干扰机控制器 - 业务逻辑层
负责处理所有干扰机相关的业务逻辑，与UI层分离
"""

import json
import logging
from datetime import datetime
from typing import List, Dict, Optional, Tuple
from dataclasses import dataclass

logger = logging.getLogger(__name__)

from app_paths import WRITABLE_DIR


@dataclass
class JammerOperationResult:
    """干扰机操作结果"""
    success: bool
    message: str
    data: Optional[dict] = None


class JammerController:
    """干扰机控制器 - 业务逻辑层"""
    
    def __init__(self, strategy_engine, connection_manager, mqtt_client):
        """
        初始化控制器
        
        Args:
            strategy_engine: 策略引擎实例
            connection_manager: 连接管理器实例
            mqtt_client: MQTT客户端实例
        """
        self.strategy_engine = strategy_engine
        self.connection_manager = connection_manager
        self.mqtt_client = mqtt_client
        # 可视化对接发布器（通过MQTT发出，不影响原控制链路）
        try:
            from viz_mqtt_publisher import VizMqttPublisher
            self.viz_publisher = VizMqttPublisher(mqtt_client)
            logger.info("[viz] VizMqttPublisher 初始化成功")
        except Exception as e:
            self.viz_publisher = None
            logger.warning(f"[viz] VizMqttPublisher 初始化失败: {str(e)}")
        
        # 系统状态
        self.is_system_running = False
        self.is_jamming_enabled = False
        
        # 统计数据
        self.data_received_count = 0
        self.command_sent_count = 0
        
        # 当前目标列表
        self.current_targets = []
        
        # 默认目标类型（无目标时使用）
        self.default_target_type = "四旋翼"
        
        # 干扰机分配模式: "closest"=一对一最近干扰机, "all"=所有满足条件的干扰机
        self.jammer_assignment_mode = "closest"
        
        logger.info("干扰机控制器初始化完成")
    
    def reload_jammer_config(self):
        """重新加载干扰机配置到strategy_engine"""
        try:
            # 从配置文件重新加载干扰机信息
            self.strategy_engine.init_default_jammers()
            logger.info("干扰机配置已重新加载")
        except Exception as e:
            logger.error(f"重新加载干扰机配置失败: {e}")

    def add_jammer(self, jammer_data: dict) -> JammerOperationResult:
        """
        添加干扰机
        
        Args:
            jammer_data: 干扰机数据字典
            
        Returns:
            JammerOperationResult: 操作结果
        """
        try:
            from strategy_engine import JammerPosition
            
            jammer = JammerPosition(
                jammer_id=jammer_data.get('jammer_id', ''),
                jammer_type=jammer_data.get('jammer_type', 'radar'),
                ip=jammer_data.get('ip', ''),
                jamming_mode=jammer_data.get('jamming_mode', 'suppress'),
                longitude=jammer_data.get('longitude', 0.0),
                latitude=jammer_data.get('latitude', 0.0),
                altitude=jammer_data.get('altitude', 0.0),
                azimuth=0.0,
                elevation=0.0,
                default_azimuth=jammer_data.get('default_azimuth', 0.0),
                default_elevation=jammer_data.get('default_elevation', 0.0),
                is_active=jammer_data.get('is_active', False)
            )
            
            if not jammer.jammer_id:
                return JammerOperationResult(False, "干扰机ID不能为空")
            
            if self.strategy_engine.add_jammer(jammer):
                # 如果是雷达类型干扰机且激活，建立后台连接
                if jammer.jammer_type == 'radar' and jammer.is_active:
                    self.connection_manager.connect_jammer(jammer.jammer_id)
                
                logger.info(f"干扰机 {jammer.jammer_id} 添加成功")
                return JammerOperationResult(True, f"干扰机 {jammer.jammer_id} 添加成功")
            else:
                return JammerOperationResult(False, f"干扰机 {jammer.jammer_id} 添加失败")
                
        except Exception as e:
            logger.error(f"添加干扰机失败: {str(e)}")
            return JammerOperationResult(False, f"添加干扰机失败: {str(e)}")
    
    def update_jammer(self, jammer_data: dict, old_jammer) -> JammerOperationResult:
        """
        更新干扰机
        
        Args:
            jammer_data: 新的干扰机数据
            old_jammer: 旧的干扰机对象
            
        Returns:
            JammerOperationResult: 操作结果
        """
        try:
            from strategy_engine import JammerPosition
            
            jammer = JammerPosition(
                jammer_id=jammer_data.get('jammer_id', old_jammer.jammer_id),
                jammer_type=jammer_data.get('jammer_type', old_jammer.jammer_type),
                ip=jammer_data.get('ip', old_jammer.ip),
                jamming_mode=jammer_data.get('jamming_mode', old_jammer.jamming_mode),
                longitude=jammer_data.get('longitude', old_jammer.longitude),
                latitude=jammer_data.get('latitude', old_jammer.latitude),
                altitude=jammer_data.get('altitude', old_jammer.altitude),
                azimuth=old_jammer.azimuth,
                elevation=old_jammer.elevation,
                default_azimuth=jammer_data.get('default_azimuth', old_jammer.default_azimuth),
                default_elevation=jammer_data.get('default_elevation', old_jammer.default_elevation),
                is_active=jammer_data.get('is_active', old_jammer.is_active)
            )
            
            if self.strategy_engine.update_jammer(jammer):
                # 处理雷达干扰机的连接状态
                if old_jammer.jammer_type == 'radar':
                    was_active = old_jammer.is_active
                    is_active = jammer.is_active
                    
                    if is_active and not was_active:
                        self.connection_manager.connect_jammer(jammer.jammer_id)
                    elif not is_active and was_active:
                        self.connection_manager.disconnect_jammer(jammer.jammer_id)
                
                logger.info(f"干扰机 {jammer.jammer_id} 更新成功")
                return JammerOperationResult(True, f"干扰机 {jammer.jammer_id} 更新成功")
            else:
                return JammerOperationResult(False, f"干扰机 {jammer.jammer_id} 更新失败")
                
        except Exception as e:
            logger.error(f"更新干扰机失败: {str(e)}")
            return JammerOperationResult(False, f"更新干扰机失败: {str(e)}")
    
    def remove_jammers(self, jammer_ids: List[str]) -> JammerOperationResult:
        """
        删除干扰机
        
        Args:
            jammer_ids: 要删除的干扰机ID列表
            
        Returns:
            JammerOperationResult: 操作结果
        """
        try:
            count = 0
            for jammer_id in jammer_ids:
                if self.strategy_engine.remove_jammer(jammer_id):
                    count += 1
                    logger.info(f"干扰机 {jammer_id} 已删除")
            
            if count > 0:
                return JammerOperationResult(True, f"已删除 {count} 个干扰机")
            else:
                return JammerOperationResult(False, "删除干扰机失败")
                
        except Exception as e:
            logger.error(f"删除干扰机失败: {str(e)}")
            return JammerOperationResult(False, f"删除干扰机失败: {str(e)}")
    
    def toggle_jammer_active(self, jammer_ids: List[str]) -> JammerOperationResult:
        """
        切换干扰机激活状态
        
        Args:
            jammer_ids: 要切换的干扰机ID列表
            
        Returns:
            JammerOperationResult: 操作结果
        """
        try:
            count = 0
            for jammer_id in jammer_ids:
                jammer = self.strategy_engine.get_jammer(jammer_id)
                if jammer:
                    new_state = not jammer.is_active
                    
                    # 确保连接管理器知道这个干扰机的类型和IP
                    if self.connection_manager:
                        self.connection_manager.set_jammer_type(jammer_id, jammer.jammer_type)
                        device_num = 1
                        try:
                            device_num = int(jammer_id.split('_')[-1])
                        except (ValueError, IndexError):
                            device_num = 1
                        self.connection_manager.set_device_info(jammer_id, device_num, jammer.ip)
                    
                    # 如果要激活，先尝试连接
                    if new_state:  # 要激活
                        if self.connection_manager:
                            # 先从配置文件读取最新的IP（不用旧的jammer对象）
                            import json
                            import os
                            jammers_config_path = os.path.join(WRITABLE_DIR, "jammers_config.json")
                            device_ip = jammer.ip or '172.16.10.32'  # 默认值
                            try:
                                if os.path.exists(jammers_config_path):
                                    with open(jammers_config_path, 'r', encoding='utf-8') as f:
                                        config = json.load(f)
                                        for jammer_cfg in config.get('jammers', []):
                                            if jammer_cfg.get('id') == jammer_id:
                                                device_ip = jammer_cfg.get('ip', device_ip)
                                                break
                            except Exception as e:
                                logger.warning(f"读取配置文件IP失败: {e}")
                            
                            # 先 ping 检测
                            from jammer_connection_manager import ping_host
                            if not ping_host(device_ip):
                                logger.warning(f"干扰机 {jammer_id} (IP: {device_ip}) 无法ping通，激活失败")
                                return JammerOperationResult(
                                    success=False,
                                    message=f"干扰机 {jammer_id} (IP: {device_ip}) 无法连接，请检查网络"
                                )
                            
                            # ping 通了，尝试连接
                            if not self.connection_manager.is_connected(jammer_id):
                                logger.info(f"干扰机 {jammer_id} 正在连接...")
                                if not self.connection_manager.connect_jammer(jammer_id):
                                    logger.warning(f"干扰机 {jammer_id} 连接失败")
                                    return JammerOperationResult(
                                        success=False,
                                        message=f"干扰机 {jammer_id} 连接失败"
                                    )
                                logger.info(f"干扰机 {jammer_id} 连接成功")
                    
                    self.strategy_engine.set_jammer_active(jammer_id, new_state)
                    
                    # 处理雷达干扰机的连接状态（通过全局连接管理器，按 jammer_id 维护独立连接）
                    if jammer.jammer_type == 'radar':
                        try:
                            # 明确告诉连接管理器这是雷达干扰机
                            if hasattr(self.connection_manager, "set_jammer_type"):
                                self.connection_manager.set_jammer_type(jammer_id, 'radar')
                            
                            # 从 jammer_id 推设备号（radar_1 -> 1，radar_2 -> 2），并使用配置中的 IP
                            try:
                                device_num = int(jammer_id.split('_')[-1])
                            except (ValueError, IndexError):
                                device_num = 1
                            device_ip = jammer.ip or '172.16.10.32'
                            
                            # 将设备信息写入连接管理器，这样每个 jammer_id 会绑定自己的 IP 和设备号
                            if hasattr(self.connection_manager, "set_device_info"):
                                self.connection_manager.set_device_info(jammer_id, device_num, device_ip)
                        except Exception as e:
                            logger.error(f"更新雷达干扰机 {jammer_id} 的设备信息失败: {e}")
                        
                        # 根据新状态建立或断开连接
                        if new_state:
                            self.connection_manager.connect_jammer(jammer_id)
                        else:
                            self.connection_manager.disconnect_jammer(jammer_id)
                    
                    count += 1
                    logger.info(f"干扰机 {jammer_id} 激活状态已切换为: {new_state}")
            
            if count > 0:
                return JammerOperationResult(True, f"已更新 {count} 个干扰机的激活状态")
            else:
                return JammerOperationResult(False, "更新激活状态失败")
                
        except Exception as e:
            logger.error(f"切换激活状态失败: {str(e)}")
            return JammerOperationResult(False, f"切换激活状态失败: {str(e)}")
    
    def connect_mqtt(self, broker: str, port: int) -> JammerOperationResult:
        """
        连接MQTT服务器
        
        Args:
            broker: MQTT服务器地址
            port: MQTT服务器端口
            
        Returns:
            JammerOperationResult: 操作结果
        """
        try:
            self.mqtt_client.set_config(broker, port)
            if self.mqtt_client.connect():
                logger.info(f"MQTT连接成功: {broker}:{port}")
                return JammerOperationResult(True, "MQTT连接成功")
            else:
                logger.error("MQTT连接失败")
                return JammerOperationResult(False, "MQTT连接失败")
                
        except Exception as e:
            logger.error(f"MQTT连接异常: {str(e)}")
            return JammerOperationResult(False, f"MQTT连接异常: {str(e)}")
    
    def disconnect_mqtt(self) -> JammerOperationResult:
        """
        断开MQTT连接
        
        Returns:
            JammerOperationResult: 操作结果
        """
        try:
            self.mqtt_client.disconnect()
            logger.info("MQTT已断开连接")
            return JammerOperationResult(True, "MQTT已断开连接")
            
        except Exception as e:
            logger.error(f"断开MQTT失败: {str(e)}")
            return JammerOperationResult(False, f"断开MQTT失败: {str(e)}")
    
    def start_system(self) -> JammerOperationResult:
        """
        启动系统
        
        Returns:
            JammerOperationResult: 操作结果
        """
        try:
            active_count = self.strategy_engine.get_active_jammer_count()
            if active_count == 0:
                return JammerOperationResult(False, "没有激活任何干扰机，请在干扰机配置中激活")
            
            if not self.mqtt_client.is_connected():
                return JammerOperationResult(False, "MQTT未连接，请先连接MQTT")
            
            self.is_system_running = True
            self.strategy_engine.start_jammers()
            logger.info(f"系统启动成功，{active_count}个干扰机已激活")
            return JammerOperationResult(True, f"系统启动成功，{active_count}个干扰机已激活", 
                                     {'active_count': active_count})
            
        except Exception as e:
            logger.error(f"启动系统失败: {str(e)}")
            return JammerOperationResult(False, f"启动系统失败: {str(e)}")
    
    def stop_system(self) -> JammerOperationResult:
        """
        停止系统
        
        Returns:
            JammerOperationResult: 操作结果
        """
        try:
            self.is_system_running = False
            self.strategy_engine.stop_jammers()
            logger.info("系统已停止")
            return JammerOperationResult(True, "系统已停止")
            
        except Exception as e:
            logger.error(f"停止系统失败: {str(e)}")
            return JammerOperationResult(False, f"停止系统失败: {str(e)}")
    
    def toggle_jamming(self, enable: bool) -> JammerOperationResult:
        """
        开启/关闭干扰
        
        Args:
            enable: True开启干扰，False关闭干扰
            
        Returns:
            JammerOperationResult: 操作结果
        """
        try:
            self.is_jamming_enabled = enable
            
            if enable:
                if self.strategy_engine.enable_jamming():
                    commands = self.strategy_engine.start_jamming_all(mqtt_client=self.mqtt_client)
                    for cmd in commands:
                        self._send_jamming_command(cmd)
                        self.command_sent_count += 1
                    
                    logger.info(f"干扰已开启，共 {len(commands)} 个干扰机启动")
                    return JammerOperationResult(True, f"干扰已开启，共 {len(commands)} 个干扰机启动")
                else:
                    return JammerOperationResult(False, "开启干扰失败")
            else:
                if self.strategy_engine.disable_jamming():
                    commands = self.strategy_engine.stop_jamming_all()
                    for cmd in commands:
                        self._send_jamming_command(cmd)
                        self.command_sent_count += 1
                    
                    logger.info(f"干扰已关闭，共 {len(commands)} 个干扰机停止")
                    return JammerOperationResult(True, f"干扰已关闭，共 {len(commands)} 个干扰机停止")
                else:
                    return JammerOperationResult(False, "关闭干扰失败")
                    
        except Exception as e:
            logger.error(f"切换干扰状态失败: {str(e)}")
            return JammerOperationResult(False, f"切换干扰状态失败: {str(e)}")
    
    def _send_jamming_command(self, command) -> bool:
        """
        发送干扰控制指令（内部方法）- 仅用于MQTT下发，实际硬件控制已在 generate_jamming_commands 中完成
        """
        try:
            from strategy_engine import ControlCommand
            jammer = self.strategy_engine.get_jammer(command.jammer_id)
            if not jammer:
                return False
            
            # 实际硬件控制已在 strategy_engine.generate_jamming_commands 中完成
            # 这里只负责 MQTT 通知（如需要）
            return True
        except Exception as e:
            logger.error(f"发送干扰指令失败: {str(e)}")
            return False
    
    def process_mqtt_message(self, message: str) -> JammerOperationResult:
        """
        处理MQTT消息
        
        Args:
            message: MQTT消息内容
            
        Returns:
            JammerOperationResult: 操作结果
        """
        try:
            # 解析JSON字符串
            if isinstance(message, str):
                try:
                    data = json.loads(message)
                except json.JSONDecodeError:
                    # 尝试清理特殊字符后解析
                    import re
                    cleaned_message = message.strip()
                    cleaned_message = cleaned_message.replace('\ufeff', '')
                    cleaned_message = cleaned_message.replace('\xa0', ' ')
                    cleaned_message = cleaned_message.replace('\x00', '')
                    cleaned_message = cleaned_message.replace('　', ' ')
                    cleaned_message = re.sub(r' +', ' ', cleaned_message)
                    data = json.loads(cleaned_message)
            else:
                data = message
            
            # 使用策略引擎处理数据
            result = self.strategy_engine.process_fusion_data("pg_data_processor_finish", json.dumps(data))
            
            if result['success']:
                self.data_received_count += 1
                eval_result = False  # 7b 转向控制结果，默认未处理
                
                # 处理目标信息
                if 'target_info' in data:
                    self.current_targets = []
                    for target in data['target_info']:
                        target_id = target.get('id', '未知')
                        target_type = target.get('type', '未知')
                        location = target.get('location', [0.0, 0.0, 0.0])
                        
                        # 创建目标对象
                        target_obj = type('Target', (), {})()
                        target_obj.target_id = target_id
                        target_obj.target_type = target_type
                        target_obj.location = type('Location', (), {
                            'longitude': location[0],
                            'latitude': location[1],
                            'altitude': location[2]
                        })()
                        self.current_targets.append(target_obj)
                        
                        # 自动控制干扰机：
                        # 1）针对特定目标类型，按封装策略执行干扰；（7a 阶段）
                        # 2）再根据 success_rate 条件判断哪些干扰机需要瞄准该目标并执行转向。
                        if self.is_system_running:
                            if self.is_jamming_enabled:
                                auto_result = self.strategy_engine.auto_control_jammer_by_target(
                                    target,
                                    connection_manager=self.connection_manager,
                                    mqtt_client=self.mqtt_client,
                                    assignment_mode=self.jammer_assignment_mode
                                )
                            
                            eval_result = self.strategy_engine.evaluate_success_rate_and_point_jammers(
                                target,
                                connection_manager=self.connection_manager,
                                mqtt_client=self.mqtt_client,
                                assignment_mode=self.jammer_assignment_mode
                            )
                            logger.info(f"[7b] evaluate_success_rate_and_point_jammers 返回: {eval_result}")
                
                # 生成并发送转向指令（仅当7b未处理时兜底）
                if self.is_system_running and not eval_result:
                    self._generate_and_send_steering_commands()

                # 给可视化推一次目标快照（按当前消息内容）
                if self.viz_publisher:
                    try:
                        ok = self.viz_publisher.publish_targets_snapshot(data.get("target_info", []))
                        if not ok:
                            logger.warning("[viz] targets_snapshot 发布失败（mqtt 未连接或 broker 拒绝）")
                    except Exception as e:
                        logger.warning(f"[viz] targets_snapshot 发布异常: {str(e)}")

                # 无目标数据：若系统运行中且开启干扰，用默认目标类型执行策略
                if 'target_info' not in data:
                    if self.is_system_running and self.is_jamming_enabled and self.default_target_type:
                        default_target = {
                            'type': self.default_target_type,
                            'id': 'default',
                            'location': [0.0, 0.0, 0.0],
                            'threat_value': 0.0
                        }
                        logger.info(f"[默认策略] 无目标数据，使用默认目标类型: {self.default_target_type}")
                        self.strategy_engine.auto_control_jammer_by_target(
                            default_target,
                            connection_manager=self.connection_manager,
                            mqtt_client=self.mqtt_client,
                            assignment_mode=self.jammer_assignment_mode
                        )

                return JammerOperationResult(True, "数据处理成功", {
                    'target_count': result['target_count'],
                    'data_count': self.data_received_count
                })
            else:
                return JammerOperationResult(False, f"数据处理失败: {result.get('error', '未知错误')}")
                
        except Exception as e:
            logger.error(f"处理MQTT消息异常: {str(e)}")
            return JammerOperationResult(False, f"处理MQTT消息异常: {str(e)}")
    
    def _generate_and_send_steering_commands(self):
        """
        生成并发送转向控制指令（内部方法）
        使用配置的瞄准策略，直接控制硬件
        转台控制不管干扰开启还是关闭都执行
        """
        try:
            # 直接调用，方法内部会使用配置的瞄准策略
            commands = self.strategy_engine.generate_steering_commands()
            
            for command in commands:
                jammer = self.strategy_engine.get_jammer(command.jammer_id)
                if jammer:
                    control_success = self.strategy_engine.apply_jammer_control(
                        jammer, 
                        command.azimuth, 
                        command.elevation, 
                        self.connection_manager
                    )
                    if not control_success:
                        logger.error(f"[转向] 控制失败: {command.jammer_id}")
                    else:
                        self.command_sent_count += 1
                        # 兜底转向链路：只要角度控制成功，就给可视化发送 steering 事件
                        if self.viz_publisher:
                            try:
                                target_id = None
                                target_location = None
                                if self.current_targets:
                                    first_target = self.current_targets[0]
                                    target_id = getattr(first_target, 'target_id', getattr(first_target, 'id', None))
                                    if hasattr(first_target, 'location'):
                                        target_location = {
                                            "lon": getattr(first_target.location, 'longitude', None),
                                            "lat": getattr(first_target.location, 'latitude', None),
                                            "alt": getattr(first_target.location, 'altitude', None),
                                        }

                                ok = self.viz_publisher.publish_steering_event(
                                    jammer_id=command.jammer_id,
                                    azimuth=float(command.azimuth),
                                    elevation=float(command.elevation),
                                    target_id=target_id,
                                    target_location=target_location,
                                    source="fallback_pointing",
                                    success=True,
                                )
                                if ok:
                                    logger.info(f"[viz] steering 已发布: jammer={command.jammer_id}, topic=viz_events_steering, source=fallback_pointing")
                                else:
                                    logger.warning(f"[viz] steering 发布失败: jammer={command.jammer_id}, topic=viz_events_steering（mqtt 未连接或 broker 拒绝）")
                            except Exception as e:
                                logger.warning(f"[viz] fallback steering 发送失败: {str(e)}")
                        else:
                            logger.warning("[viz] steering 未发送：viz_publisher 未初始化")
                
        except Exception as e:
            logger.error(f"生成转向指令失败: {str(e)}")
    
    def _send_steering_command(self, command) -> bool:
        """
        发送转向控制指令（内部方法）
        
        Args:
            command: 控制指令对象
            
        Returns:
            bool: 是否发送成功
        """
        try:
            topic = f"jammer_steering/{command.jammer_id}"
            payload = json.dumps({
                'jammer_id': command.jammer_id,
                'azimuth': command.azimuth,
                'elevation': command.elevation,
                'timestamp': command.timestamp
            }, ensure_ascii=False)
            
            if self.mqtt_client.publish(topic, payload):
                jammer = self.strategy_engine.get_jammer(command.jammer_id)
                if jammer:
                    jammer.azimuth = command.azimuth
                    jammer.elevation = command.elevation
                return True
            return False
            
        except Exception as e:
            logger.error(f"发送转向指令失败: {str(e)}")
            return False
    
    def get_all_jammers(self):
        """
        获取所有干扰机
        
        Returns:
            List: 干扰机列表
        """
        return self.strategy_engine.get_all_jammers()
    
    def get_jammer(self, jammer_id: str):
        """
        获取指定干扰机
        
        Args:
            jammer_id: 干扰机ID
            
        Returns:
            JammerPosition: 干扰机对象
        """
        return self.strategy_engine.get_jammer(jammer_id)
    
    def get_active_jammer_count(self) -> int:
        """
        获取激活的干扰机数量
        
        Returns:
            int: 激活的干扰机数量
        """
        return self.strategy_engine.get_active_jammer_count()
    
    def get_current_targets(self) -> List:
        """
        获取当前目标列表
        
        Returns:
            List: 目标列表
        """
        return self.current_targets
    
    def get_statistics(self) -> Dict:
        """
        获取系统统计信息
        
        Returns:
            Dict: 统计信息字典
        """
        return {
            'data_received_count': self.data_received_count,
            'command_sent_count': self.command_sent_count,
            'active_jammer_count': self.get_active_jammer_count(),
            'target_count': len(self.current_targets),
            'is_system_running': self.is_system_running,
            'is_jamming_enabled': self.is_jamming_enabled,
            'is_mqtt_connected': self.mqtt_client.is_connected()
        }
    
    def export_data(self, filename: str) -> JammerOperationResult:
        """
        导出数据
        
        Args:
            filename: 导出文件名
            
        Returns:
            JammerOperationResult: 操作结果
        """
        try:
            self.strategy_engine.export_data(filename)
            logger.info(f"数据已导出到: {filename}")
            return JammerOperationResult(True, f"数据已导出到: {filename}")
            
        except Exception as e:
            logger.error(f"导出数据失败: {str(e)}")
            return JammerOperationResult(False, f"导出数据失败: {str(e)}")
    
    def log_message(self, level: str, message: str) -> str:
        """
        格式化日志消息
        
        Args:
            level: 日志级别
            message: 日志消息
            
        Returns:
            str: 格式化后的日志消息
        """
        timestamp = datetime.now().strftime("%H:%M:%S")
        log_entry = f"[{timestamp}] [{level}] {message}"
        print(log_entry)
        return log_entry