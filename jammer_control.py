#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
雷达干扰机控制程序
根据雷达干扰机开发文档编写，用于实时控制干扰机的方位、俯仰、干扰类型、频率等参数

设计说明:
- 雷达干扰机: 使用 RadarStrategies 类（SignalEdgeAPI）
- 通导干扰机: 使用 PanTiltController 类（Pelco-D协议）
"""

import json
import time
import threading
from datetime import datetime
from typing import Dict, Union
import logging

# 导入项目模块
from strategy_engine import StrategyEngine, JammerPosition, ControlCommand
from radar_ctl.radar_controller import RadarStrategies
from comm_nav_ctl.PanTiltController import PanTiltController

# 配置日志
class SafeStreamHandler(logging.StreamHandler):
    """安全流处理器，处理编码问题"""
    def __init__(self, stream=None):
        super().__init__(stream)
        if hasattr(stream, 'reconfigure'):
            try:
                stream.reconfigure(encoding='utf-8', errors='replace')
            except:
                pass
    
    def emit(self, record):
        try:
            super().emit(record)
        except Exception:
            pass  # 静默处理编码错误

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('jammer_control.log', encoding='utf-8'),
        SafeStreamHandler()
    ]
)
logger = logging.getLogger(__name__)


class RadarJammerController:
    """雷达干扰机控制器 - 使用SignalEdgeAPI"""
    
    def __init__(self, jammer: JammerPosition):
        """
        初始化雷达干扰机控制器
        
        参数:
            jammer: 干扰机配置信息
        """
        self.jammer = jammer
        self.device_name = "SRP-4800"
        self.radar_strategies = None
        self.is_connected = False
        
    def connect(self) -> bool:
        """连接雷达干扰机"""
        try:
            self.radar_strategies = RadarStrategies(
                device_name=self.device_name,
                device_ip=self.jammer.ip
            )
            
            success, msg = self.radar_strategies.connect()
            if success:
                self.is_connected = True
                logger.info(f"✅ 雷达干扰机 {self.jammer.jammer_id} 连接成功 ({self.jammer.ip})")
                return True
            else:
                logger.error(f"❌ 雷达干扰机 {self.jammer.jammer_id} 连接失败: {msg}")
                return False
        except Exception as e:
            logger.error(f"❌ 雷达干扰机 {self.jammer.jammer_id} 连接异常: {e}")
            return False
    
    def disconnect(self):
        """断开雷达干扰机连接"""
        if self.radar_strategies and self.is_connected:
            self.radar_strategies.disconnect()
            self.is_connected = False
            logger.info(f"🔌 雷达干扰机 {self.jammer.jammer_id} 已断开连接")
    
    def set_position(self, azimuth: float, elevation: float) -> bool:
        """设置转台角度
        
        参数:
            azimuth: 方位角（度）
            elevation: 俯仰角（度）
        """
        if not self.is_connected or not self.radar_strategies:
            logger.warning(f"雷达干扰机 {self.jammer.jammer_id} 未连接")
            return False
        
        try:
            # 雷达干扰机通过SignalEdgeAPI控制转台
            # 转换仰俯角（显示角度和实际角度的定义不同）
            actual_elevation = 90 - elevation
            
            # 使用SignalEdgeAPI控制转台
            self.radar_strategies.api.device_attribute_write(
                0, "PanTiltWorkStatus", f"Azimuth-{azimuth}-Elevation-{actual_elevation}"
            )
            
            logger.info(f"🎯 雷达干扰机 {self.jammer.jammer_id} 角度设置: 方位角={azimuth}°, 俯仰角={elevation}°")
            return True
        except Exception as e:
            logger.error(f"❌ 设置雷达干扰机 {self.jammer.jammer_id} 角度失败: {e}")
            return False
    
    def start_jamming(self, mode: str = "suppress", **params) -> bool:
        """启动干扰
        
        参数:
            mode: 干扰模式 (suppress, deception, noise, normal)
            **params: 干扰参数
        """
        if not self.is_connected or not self.radar_strategies:
            logger.warning(f"雷达干扰机 {self.jammer.jammer_id} 未连接")
            return False
        
        try:
            if mode == "suppress":
                success, msg = self.radar_strategies.start_blanket_jamming(params)
            elif mode == "deception":
                success, msg = self.radar_strategies.start_deception_jamming(params)
            elif mode == "noise":
                success, msg = self.radar_strategies.generator_jamming_signal(params)
            else:
                success, msg = self.radar_strategies.start_blanket_jamming(params)
            
            if success:
                logger.info(f"📡 雷达干扰机 {self.jammer.jammer_id} 启动 {mode} 干扰模式")
            else:
                logger.error(f"❌ 雷达干扰机 {self.jammer.jammer_id} 启动干扰失败: {msg}")
            
            return success
        except Exception as e:
            logger.error(f"❌ 雷达干扰机 {self.jammer.jammer_id} 启动干扰异常: {e}")
            return False
    
    def stop_jamming(self) -> bool:
        """停止干扰"""
        if not self.is_connected or not self.radar_strategies:
            return False
        
        try:
            self.radar_strategies.stop_blanket_jamming()
            self.radar_strategies.stop_jamming_mode()
            logger.info(f"🔇 雷达干扰机 {self.jammer.jammer_id} 干扰已停止")
            return True
        except Exception as e:
            logger.error(f"❌ 停止雷达干扰机 {self.jammer.jammer_id} 干扰失败: {e}")
            return False


class CommunicationJammerController:
    """通导干扰机控制器 - 使用Pelco-D协议"""
    
    def __init__(self, jammer: JammerPosition):
        """
        初始化通导干扰机控制器
        
        参数:
            jammer: 干扰机配置信息
        """
        self.jammer = jammer
        self.pan_tilt_controller = None
        self.is_connected = False
        
    def connect(self) -> bool:
        """连接通导干扰机"""
        try:
            # 创建PanTiltController，使用Pelco-D协议
            self.pan_tilt_controller = PanTiltController(
                pan_tilt_ip=self.jammer.ip,
                pan_tilt_port=20001,
                suppression_ip=self.jammer.suppression_ip if self.jammer.suppression_ip else self.jammer.ip,
                suppression_port=self.jammer.suppression_port,
                amplifier_ip=self.jammer.amplifier_ip if self.jammer.amplifier_ip else self.jammer.ip,
                amplifier_port=self.jammer.amplifier_port,
                device_name="PTZ-100",
                protocol="pelco-d"
            )
            
            # 连接所有设备（转台、压制干扰、功放）
            results = self.pan_tilt_controller.connect_all()
            
            if results['pan_tilt']:
                self.is_connected = True
                logger.info(f"✅ 通导干扰机 {self.jammer.jammer_id} 转台连接成功")
                if results.get('suppression'):
                    logger.info(f"✅ 通导干扰机 {self.jammer.jammer_id} 压制干扰连接成功")
                if results.get('amplifier'):
                    logger.info(f"✅ 通导干扰机 {self.jammer.jammer_id} 功放连接成功")
                return True
            else:
                logger.error(f"❌ 通导干扰机 {self.jammer.jammer_id} 连接失败: {results}")
                return False
        except Exception as e:
            logger.error(f"❌ 通导干扰机 {self.jammer.jammer_id} 连接异常: {e}")
            return False
    
    def disconnect(self):
        """断开通导干扰机连接"""
        if self.pan_tilt_controller:
            self.pan_tilt_controller.disconnect()
            self.is_connected = False
            logger.info(f"🔌 通导干扰机 {self.jammer.jammer_id} 已断开连接")
    
    def set_position(self, azimuth: float, elevation: float) -> bool:
        """设置转台角度
        
        参数:
            azimuth: 方位角（度）
            elevation: 俯仰角（度）
        """
        if not self.is_connected or not self.pan_tilt_controller:
            logger.warning(f"通导干扰机 {self.jammer.jammer_id} 未连接")
            return False
        
        try:
            # 转换仰俯角（显示角度和实际角度的定义不同）
            actual_elevation = 90 - elevation
            self.pan_tilt_controller.move_to_angle(azimuth, actual_elevation)
            logger.info(f"🎯 通导干扰机 {self.jammer.jammer_id} 角度设置: 方位角={azimuth}°, 俯仰角={elevation}°")
            return True
        except Exception as e:
            logger.error(f"❌ 设置通导干扰机 {self.jammer.jammer_id} 角度失败: {e}")
            return False
    
    def start_jamming(self, mode: str = "suppress", **params) -> bool:
        """启动干扰
        
        参数:
            mode: 干扰模式 (suppress, deception)
            **params: 干扰参数
        """
        if not self.is_connected or not self.pan_tilt_controller:
            logger.warning(f"通导干扰机 {self.jammer.jammer_id} 未连接")
            return False
        
        try:
            if mode == "suppress":
                # 瞄准干扰
                self.pan_tilt_controller.set_aiming_interference(
                    channel=1,
                    center_freq_hz=params.get('center_freq', 10.0e6),
                    power_db=params.get('power_db', 30)
                )
            elif mode == "deception":
                # 阻塞干扰
                self.pan_tilt_controller.set_blocking_interference(
                    channel=1,
                    center_freq_hz=params.get('center_freq', 10.0e6),
                    bandwidth_hz=params.get('bandwidth', 1.0e6),
                    comb_spacing_hz=params.get('comb_spacing', 100.0e3),
                    power_db=params.get('power_db', 30)
                )
            
            logger.info(f"📡 通导干扰机 {self.jammer.jammer_id} 启动 {mode} 干扰模式")
            return True
        except Exception as e:
            logger.error(f"❌ 启动通导干扰机 {self.jammer.jammer_id} 干扰失败: {e}")
            return False
    
    def stop_jamming(self) -> bool:
        """停止干扰"""
        if not self.is_connected or not self.pan_tilt_controller:
            return False
        
        try:
            # 关闭所有通道
            for channel in range(1, 5):
                self.pan_tilt_controller.set_channel_switch(channel, False)
            logger.info(f"🔇 通导干扰机 {self.jammer.jammer_id} 干扰已停止")
            return True
        except Exception as e:
            logger.error(f"❌ 停止通导干扰机 {self.jammer.jammer_id} 干扰失败: {e}")
            return False


class JammerControlSystem:
    """
    雷达干扰机控制系统
    实现干扰机的连接、参数设置、控制指令发送等功能
    
    设计说明:
    - 雷达干扰机 (jammer_type="radar"): 使用 RadarStrategies 类控制
    - 通导干扰机 (jammer_type="communication"): 使用 PanTiltController 类控制
    """
    
    def __init__(self):
        """初始化干扰机控制系统"""
        # 初始化策略引擎
        self.strategy_engine = StrategyEngine()
        
        # 干扰机控制器字典
        self.jammer_controllers: Dict[str, Union[RadarJammerController, CommunicationJammerController]] = {}
        
        # 系统状态
        self.is_running = False
        self.control_thread = None
        self.control_interval = 1.0  # 控制周期（秒）
        
        logger.info("🚀 雷达干扰机控制系统初始化完成")
    
    def connect_jammer(self, jammer_id: str) -> bool:
        """
        连接指定的干扰机
        
        参数:
            jammer_id: 干扰机ID
            
        返回:
            bool: 连接是否成功
        """
        jammer = self.strategy_engine.get_jammer(jammer_id)
        if not jammer:
            logger.error(f"未找到干扰机: {jammer_id}")
            return False
        
        if not jammer.ip:
            logger.error(f"干扰机 {jammer_id} 未配置IP地址")
            return False
        
        try:
            # 根据干扰机类型选择控制器
            if jammer.jammer_type == "radar":
                # 雷达干扰机使用RadarStrategies
                controller = RadarJammerController(jammer)
            elif jammer.jammer_type == "communication":
                # 通导干扰机使用PanTiltController
                controller = CommunicationJammerController(jammer)
            else:
                logger.error(f"未知的干扰机类型: {jammer.jammer_type}")
                return False
            
            # 连接干扰机
            if controller.connect():
                self.jammer_controllers[jammer_id] = controller
                return True
            else:
                return False
                
        except Exception as e:
            logger.error(f"❌ 干扰机 {jammer_id} 连接异常: {e}")
            return False
    
    def disconnect_jammer(self, jammer_id: str):
        """
        断开指定干扰机的连接
        
        参数:
            jammer_id: 干扰机ID
        """
        if jammer_id in self.jammer_controllers:
            try:
                self.jammer_controllers[jammer_id].disconnect()
                del self.jammer_controllers[jammer_id]
                logger.info(f"🔌 干扰机 {jammer_id} 已断开连接")
            except Exception as e:
                logger.error(f"❌ 断开干扰机 {jammer_id} 连接失败: {e}")
    
    def disconnect_all(self):
        """断开所有干扰机的连接"""
        for jammer_id in list(self.jammer_controllers.keys()):
            self.disconnect_jammer(jammer_id)
    
    def configure_jammer(self, jammer_id: str, **kwargs) -> bool:
        """
        配置干扰机参数
        
        参数:
            jammer_id: 干扰机ID
            kwargs: 要配置的参数
                - azimuth: 方位角（度）
                - elevation: 俯仰角（度）
                - jamming_mode: 干扰模式
                - power: 功率（dB）
                - center_freq: 中心频率（Hz）
                - bandwidth: 带宽（Hz）
                - modulation: 调制类型
        """
        jammer = self.strategy_engine.get_jammer(jammer_id)
        if not jammer:
            logger.error(f"未找到干扰机: {jammer_id}")
            return False
        
        # 更新干扰机参数
        if 'azimuth' in kwargs:
            jammer.azimuth = kwargs['azimuth']
        if 'elevation' in kwargs:
            jammer.elevation = kwargs['elevation']
        if 'jamming_mode' in kwargs:
            jammer.jamming_mode = kwargs['jamming_mode']
        if 'power' in kwargs:
            jammer.power = kwargs['power']
        
        # 更新策略引擎中的干扰机信息
        self.strategy_engine.update_jammer(jammer)
        logger.info(f"⚙️ 干扰机 {jammer_id} 配置更新: {kwargs}")
        return True
    
    def set_jammer_active(self, jammer_id: str, active: bool) -> bool:
        """
        设置干扰机激活状态
        
        参数:
            jammer_id: 干扰机ID
            active: 是否激活
        """
        result = self.strategy_engine.set_jammer_active(jammer_id, active)
        
        if result:
            if active:
                logger.info(f"📡 干扰机 {jammer_id} 已激活")
                # 连接干扰机
                self.connect_jammer(jammer_id)
            else:
                logger.info(f"🔇 干扰机 {jammer_id} 已停用")
                # 断开干扰机连接
                self.disconnect_jammer(jammer_id)
        
        return result
    
    def send_control_command(self, command: ControlCommand) -> bool:
        """
        发送控制指令到干扰机
        
        参数:
            command: ControlCommand 对象
        """
        if command.jammer_id not in self.jammer_controllers:
            logger.error(f"干扰机 {command.jammer_id} 未连接")
            return False
        
        try:
            controller = self.jammer_controllers[command.jammer_id]
            jammer = self.strategy_engine.get_jammer(command.jammer_id)
            
            # 1. 控制转台移动到指定角度
            controller.set_position(command.azimuth, command.elevation)
            
            # 2. 根据干扰模式启动相应的干扰
            controller.start_jamming(jamming_mode=command.jamming_mode)
            
            logger.info(f"📤 控制指令发送成功: {command}")
            return True
        except Exception as e:
            logger.error(f"❌ 发送控制指令失败: {e}")
            return False
    
    def start_control_loop(self):
        """
        启动控制循环
        """
        if self.is_running:
            logger.warning("控制循环已在运行")
            return
        
        self.is_running = True
        self.control_thread = threading.Thread(target=self._control_loop)
        self.control_thread.daemon = True
        self.control_thread.start()
        
        logger.info("🔄 控制循环已启动")
    
    def stop_control_loop(self):
        """
        停止控制循环
        """
        self.is_running = False
        if self.control_thread:
            self.control_thread.join()
            self.control_thread = None
        
        logger.info("⏹️ 控制循环已停止")
    
    def _control_loop(self):
        """
        控制循环核心逻辑
        """
        while self.is_running:
            try:
                # 1. 生成控制指令
                commands = self.strategy_engine.generate_control_commands()
                
                # 2. 发送控制指令
                for command in commands:
                    self.send_control_command(command)
                
                # 3. 等待下一个控制周期
                time.sleep(self.control_interval)
            except Exception as e:
                logger.error(f"控制循环异常: {e}")
                time.sleep(self.control_interval)
    
    def add_target(self, target_data: dict) -> dict:
        """
        添加目标信息
        
        参数:
            target_data: 目标数据（符合融合数据格式）
        """
        try:
            # 处理融合数据
            result = self.strategy_engine.process_fusion_data("target_data", json.dumps(target_data))
            logger.info(f"🎯 目标信息更新: {result}")
            return result
        except Exception as e:
            logger.error(f"❌ 目标信息处理失败: {e}")
            return {'success': False, 'error': str(e)}
    
    def export_data(self, filename: str) -> bool:
        """
        导出系统数据
        
        参数:
            filename: 导出文件名
        """
        try:
            self.strategy_engine.export_data(filename)
            logger.info(f"💾 数据已导出到: {filename}")
            return True
        except Exception as e:
            logger.error(f"❌ 数据导出失败: {e}")
            return False
    
    def shutdown(self):
        """
        关闭系统
        """
        logger.info("🛑 正在关闭雷达干扰机控制系统...")
        
        # 停止控制循环
        self.stop_control_loop()
        
        # 断开所有干扰机连接
        self.disconnect_all()
        
        logger.info("✅ 雷达干扰机控制系统已关闭")


def main():
    """
    主函数 - 示例用法
    """
    # 创建控制系统实例
    system = JammerControlSystem()
    
    try:
        # 示例1: 使用雷达干扰机 (radar_1)
        logger.info("=== 测试雷达干扰机 ===")
        if system.strategy_engine.get_jammer("radar_1"):
            # 连接雷达干扰机
            system.connect_jammer("radar_1")
            
            # 配置干扰机参数
            system.configure_jammer(
                "radar_1",
                azimuth=45.0,
                elevation=30.0,
                power=0.8,
                jamming_mode="suppress"
            )
            
            # 添加目标信息
            target_data = {
                "time": datetime.now().strftime("%Y%m%d%H%M%S"),
                "target_info": [
                    {
                        "class": 1,
                        "speed": [10.0, 0.0, 0.0],
                        "location": {
                            "point_id": 1,
                            "time_stamp": datetime.now().strftime("%Y%m%d%H%M%S"),
                            "longitude": 113.89623,
                            "latitude": 22.224115,
                            "altitude": 100.0
                        },
                        "threat": 5
                    }
                ]
            }
            system.add_target(target_data)
            
            # 启动控制循环
            system.start_control_loop()
            
            # 运行一段时间
            logger.info("⏱️ 系统运行5秒...")
            time.sleep(5)
        
        # 示例2: 使用通导干扰机 (comm_1)
        logger.info("=== 测试通导干扰机 ===")
        if system.strategy_engine.get_jammer("comm_1"):
            # 连接通导干扰机
            system.connect_jammer("comm_1")
            
            # 配置干扰机参数
            system.configure_jammer(
                "comm_1",
                azimuth=90.0,
                elevation=45.0,
                power=0.5,
                jamming_mode="suppress"
            )
            
            # 运行一段时间
            logger.info("⏱️ 系统运行5秒...")
            time.sleep(5)
        
    except KeyboardInterrupt:
        logger.info("🔌 用户中断程序")
    finally:
        # 关闭系统
        system.shutdown()


if __name__ == "__main__":
    main()
