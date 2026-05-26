"""
干扰机连接管理器模块
全局管理干扰机的连接状态，支持雷达干扰机和通讯干扰机
"""

import subprocess
import platform
from radar_ctl.radar_controller import RadarStrategies
from comm_nav_ctl.PanTiltController import PanTiltController


def ping_host(ip: str, timeout: int = 2) -> bool:
    """
    Ping 指定IP地址，检查网络连通性
    
    参数:
        ip: 要ping的IP地址
        timeout: 超时时间（秒）
        
    返回:
        bool: 能ping通返回True，否则返回False
    """
    try:
        # 根据操作系统选择ping命令
        if platform.system().lower() == 'windows':
            # Windows: ping -n 1 -w timeout*1000
            cmd = ['ping', '-n', '1', '-w', str(timeout * 1000), ip]
        else:
            # Linux/Mac: ping -c 1 -W timeout
            cmd = ['ping', '-c', '1', '-W', str(timeout), ip]
        
        result = subprocess.run(cmd, capture_output=True, timeout=timeout + 1)
        return result.returncode == 0
    except Exception as e:
        print(f"[Ping工具] Ping {ip} 失败: {e}")
        return False


class JammerConnectionManager:
    """干扰机连接管理器 - 全局管理干扰机的连接状态"""
    
    _instance = None
    
    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._initialized = False
        return cls._instance
    
    def __init__(self):
        if self._initialized:
            return
        self._initialized = True
        self.radar_strategies = {}  # jammer_id -> RadarStrategies实例 (雷达干扰机)
        self.pantilt_controllers = {}  # jammer_id -> PanTiltController实例 (通导干扰机)
        self.connections = {}  # jammer_id -> is_connected
        self.jammer_types = {}  # jammer_id -> jammer_type ('radar' or 'communication')
        self.devices = {}  # jammer_id -> 设备信息 (包含device_num和device_ip)
        self.connection_callbacks = []  # 连接状态变化回调
    
    def set_jammer_type(self, jammer_id: str, jammer_type: str):
        """设置干扰机类型"""
        self.jammer_types[jammer_id] = jammer_type
    
    def get_jammer_type(self, jammer_id: str) -> str:
        """获取干扰机类型"""
        return self.jammer_types.get(jammer_id, 'radar')  # 默认为雷达类型
    
    def set_device_info(self, jammer_id: str, device_num: int, device_ip: str):
        """设置设备信息"""
        old_info = self.devices.get(jammer_id, {})
        self.devices[jammer_id] = {
            'device_num': device_num,
            'device_ip': device_ip
        }
        print(f"[连接管理器] 设置设备信息: {jammer_id} -> 设备号: {device_num}, IP: {device_ip}")
        
        # 如果IP发生变化，清除旧的控制器实例，下次连接时重新创建
        if old_info.get('device_ip') != device_ip:
            if jammer_id in self.pantilt_controllers:
                try:
                    self.pantilt_controllers[jammer_id].disconnect()
                except:
                    pass
                del self.pantilt_controllers[jammer_id]
                print(f"[连接管理器] IP变化，清除旧控制器: {jammer_id}")
            if jammer_id in self.connections:
                self.connections[jammer_id] = False
    
    def get_device_info(self, jammer_id: str) -> dict:
        """获取设备信息"""
        return self.devices.get(jammer_id, {'device_num': 1, 'device_ip': '172.16.10.32'})
    
    def connect_jammer(self, jammer_id: str) -> bool:
        """连接干扰机（根据类型自动选择连接方式）"""
        jammer_type = self.get_jammer_type(jammer_id)
        print(f"[DEBUG connect_jammer] jammer_id={jammer_id}, jammer_type={jammer_type}")
        
        if jammer_id in self.connections and self.connections[jammer_id]:
            return True  # 已经连接
        
        try:
            if jammer_type == 'communication':
                # 通导干扰机使用PanTiltController
                device_info = self.get_device_info(jammer_id)
                device_ip = device_info.get('device_ip', '172.16.10.34')
                print(f"[DEBUG connect_jammer] device_info={device_info}, device_ip={device_ip}")
                
                # 先ping检测网络连通性
                print(f"[连接管理器] 正在检测设备 {jammer_id} (IP: {device_ip}) 的网络连通性...")
                if not ping_host(device_ip):
                    print(f"[连接管理器] 设备 {jammer_id} (IP: {device_ip}) 无法ping通，连接失败")
                    self.connections[jammer_id] = False
                    return False
                print(f"[连接管理器] 设备 {jammer_id} (IP: {device_ip}) ping通，开始连接...")
                
                if jammer_id not in self.pantilt_controllers:
                    self.pantilt_controllers[jammer_id] = PanTiltController(
                        pan_tilt_ip=device_ip,
                        suppression_ip=device_ip,
                        amplifier_ip=device_ip,
                        deception_ip=device_ip
                    )
                    print(f"[连接管理器] 创建通导干扰机控制器: {jammer_id} -> IP: {device_ip}")
                
                if self.pantilt_controllers[jammer_id].connect_all():
                    self.connections[jammer_id] = True
                    self._notify_connection_changed(jammer_id, True)
                    print(f"[连接管理器] 通导干扰机 {jammer_id} 连接成功")
                    return True
                else:
                    print(f"[连接管理器] 通导干扰机 {jammer_id} 连接失败")
                    self.connections[jammer_id] = False
                    return False
            else:
                # 雷达干扰机使用RadarStrategies
                device_info = self.get_device_info(jammer_id)
                device_num = device_info.get('device_num', 1)
                device_ip = device_info.get('device_ip', '172.16.10.32')
                
                # 先ping检测网络连通性
                print(f"[连接管理器] 正在检测设备 {jammer_id} (IP: {device_ip}) 的网络连通性...")
                if not ping_host(device_ip):
                    print(f"[连接管理器] 设备 {jammer_id} (IP: {device_ip}) 无法ping通，连接失败")
                    self.connections[jammer_id] = False
                    return False
                print(f"[连接管理器] 设备 {jammer_id} (IP: {device_ip}) ping通，开始连接...")
                
                if jammer_id not in self.radar_strategies:
                    self.radar_strategies[jammer_id] = RadarStrategies(
                        device_num=device_num,
                        device_ip=device_ip
                    )
                else:
                    # 实例已存在，更新设备信息并重置连接状态
                    self.radar_strategies[jammer_id].device_ip = device_ip
                    self.radar_strategies[jammer_id].device_num = device_num
                    self.radar_strategies[jammer_id].is_connected = False
                
                success, msg = self.radar_strategies[jammer_id].connect()
                if success:
                    self.connections[jammer_id] = True
                    self._notify_connection_changed(jammer_id, True)
                    print(f"[连接管理器] 雷达干扰机 {jammer_id} 连接成功")
                    return True
                else:
                    self.connections[jammer_id] = False
                    print(f"[连接管理器] 雷达干扰机 {jammer_id} 连接失败: {msg}")
                    return False
        except Exception as e:
            print(f"[连接管理器] 干扰机 {jammer_id} 连接失败: {str(e)}")
            self.connections[jammer_id] = False
            return False
    
    def disconnect_jammer(self, jammer_id: str):
        """断开干扰机连接（根据类型自动选择断开方式）"""
        jammer_type = self.get_jammer_type(jammer_id)
        
        if jammer_type == 'communication':
            # 通导干扰机
            if jammer_id in self.pantilt_controllers:
                try:
                    self.pantilt_controllers[jammer_id].disconnect()
                except Exception as e:
                    print(f"[连接管理器] 断开通导干扰机连接时出错: {str(e)}")
        else:
            # 雷达干扰机
            if jammer_id in self.radar_strategies:
                try:
                    self.radar_strategies[jammer_id].disconnect()
                except Exception as e:
                    print(f"[连接管理器] 断开雷达干扰机连接时出错: {str(e)}")
        
        self.connections[jammer_id] = False
        self._notify_connection_changed(jammer_id, False)
        print(f"[连接管理器] 干扰机 {jammer_id} 已断开")
    
    def is_connected(self, jammer_id: str) -> bool:
        """检查干扰机是否已连接"""
        return self.connections.get(jammer_id, False)
    
    def get_radar_strategies(self, jammer_id: str) -> RadarStrategies:
        """获取雷达策略实例"""
        if jammer_id not in self.radar_strategies:
            device_info = self.get_device_info(jammer_id)
            device_num = device_info.get('device_num', 1)
            device_ip = device_info.get('device_ip', '172.16.10.32')
            self.radar_strategies[jammer_id] = RadarStrategies(
                device_num=device_num,
                device_ip=device_ip
            )
        return self.radar_strategies[jammer_id]
    
    def get_pantilt_controller(self, jammer_id: str) -> PanTiltController:
        """获取通导干扰机控制器实例"""
        if jammer_id not in self.pantilt_controllers:
            device_info = self.get_device_info(jammer_id)
            device_ip = device_info.get('device_ip', '172.16.10.34')
            self.pantilt_controllers[jammer_id] = PanTiltController(
                pan_tilt_ip=device_ip,
                suppression_ip=device_ip,
                amplifier_ip=device_ip,
                deception_ip=device_ip
            )
            print(f"[连接管理器] 创建通导干扰机控制器: {jammer_id} -> IP: {device_ip}")
        return self.pantilt_controllers[jammer_id]
    
    def get_controller(self, jammer_id: str):
        """获取干扰机控制器实例（根据类型自动选择）"""
        jammer_type = self.get_jammer_type(jammer_id)
        
        if jammer_type == 'communication':
            return self.get_pantilt_controller(jammer_id)
        else:
            return self.get_radar_strategies(jammer_id)
    
    def add_connection_callback(self, callback):
        """添加连接状态变化回调"""
        self.connection_callbacks.append(callback)
    
    def _notify_connection_changed(self, jammer_id: str, connected: bool):
        """通知连接状态变化"""
        for callback in self.connection_callbacks:
            try:
                callback(jammer_id, connected)
            except Exception as e:
                print(f"[连接管理器] 回调执行失败: {str(e)}")
    
    def shutdown_all(self):
        """关闭所有连接"""
        for jammer_id in list(self.radar_strategies.keys()):
            if self.connections.get(jammer_id, False):
                self.disconnect_jammer(jammer_id)
        self.radar_strategies.clear()
        
        for jammer_id in list(self.pantilt_controllers.keys()):
            if self.connections.get(jammer_id, False):
                self.disconnect_jammer(jammer_id)
        self.pantilt_controllers.clear()
        
        self.connections.clear()
        self.jammer_types.clear()
        self.devices.clear()
        print("[连接管理器] 所有连接已关闭")
