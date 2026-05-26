# strategy_engine.py
import json
import math
import os
import threading
from typing import Dict, List, Tuple, Optional
from dataclasses import dataclass, asdict
from datetime import datetime
import logging

# 创建模块级logger
logger = logging.getLogger(__name__)

# 常量定义
EARTH_RADIUS = 6371000  # 地球半径（米）
MAX_JAMMER_RANGE = 5000  # 干扰机最大范围：5km

from comm_nav_ctl.PanTiltController import PanTiltController
from radar_ctl.radar_controller import RadarStrategies
from app_paths import WRITABLE_DIR, initialize_writable_environment

initialize_writable_environment()

TARGET_RESPONSE_STRATEGIES_FILE = os.path.join(
    WRITABLE_DIR, "strategy_encapsulations", "response_strategies", "target_response_strategies.json"
)
TRIGGER_CONDITIONS_FILE = os.path.join(
    WRITABLE_DIR, "strategy_encapsulations", "response_strategies", "trigger_conditions.json"
)
ENCAPSULATION_DIR = os.path.join(WRITABLE_DIR, "strategy_encapsulations")

# ------------------------------
# 数据类定义
# ------------------------------
@dataclass
class Point:
    """地理坐标点"""
    point_id: int
    time_stamp: str
    longitude: float  # 经度
    latitude: float   # 纬度
    altitude: float   # 高度（米）

@dataclass
class TargetInfo:
    """目标信息"""
    target_class: int
    speed: List[float]
    location: Point
    threat: int

@dataclass
class JammerPosition:
    """干扰机位置"""
    jammer_id: str
    jammer_type: str  # "radar" 或 "communication"
    longitude: float
    latitude: float
    altitude: float
    azimuth: float = 0.0  # 当前方位角（度，实时角度受控制指令改变）
    elevation: float = 0.0  # 当前仰俯角（度，实时角度受控制指令改变）
    default_azimuth: float = 0.0  # 默认方位角（度，安装时的初始角度）
    default_elevation: float = 0.0  # 默认仰俯角（度，安装时的初始角度）
    is_active: bool = False
    power: float = 0.0  # 当前功率
    ip: str = ""  # 干扰机IP地址（转台IP）
    jamming_mode: str = "normal"  # 干扰模式，默认为"normal"
    # 压制干扰设备配置
    suppression_ip: str = ""  # 压制干扰设备IP
    suppression_port: int = 5001  # 压制干扰设备端口
    # 功放设备配置
    amplifier_ip: str = ""  # 功放设备IP
    amplifier_port: int = 5002  # 功放设备端口

@dataclass
class ControlCommand:
    """控制指令"""
    jammer_id: str
    azimuth: float  # 方位角（度）
    elevation: float  # 仰俯角（度）
    power: float = 1.0  # 功率级别（0-1）
    timestamp: str = ""
    ip: str = ""  # 干扰机IP地址（只读）
    jamming_mode: str = "normal"  # 新增：干扰模式，从干扰机配置继承，不变化

# ------------------------------
# 地理计算函数
# ------------------------------
def calculate_distance(lon1: float, lat1: float, alt1: float,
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

def calculate_azimuth_elevation(jammer_lon: float, jammer_lat: float, jammer_alt: float,
                               target_lon: float, target_lat: float, target_alt: float) -> Tuple[float, float]:
    """计算从干扰机到目标的方位角和仰俯角"""
    # 计算相对位置
    lat1_rad = math.radians(jammer_lat)
    lon1_rad = math.radians(jammer_lon)
    lat2_rad = math.radians(target_lat)
    lon2_rad = math.radians(target_lon)
    
    dlon = lon2_rad - lon1_rad
    x = math.sin(dlon) * math.cos(lat2_rad)
    y = math.cos(lat1_rad) * math.sin(lat2_rad) - math.sin(lat1_rad) * math.cos(lat2_rad) * math.cos(dlon)
    
    # 计算方位角（0-360度）
    azimuth = math.degrees(math.atan2(x, y))
    if azimuth < 0:
        azimuth += 360
    
    # 计算仰俯角
    ground_distance = calculate_distance(jammer_lon, jammer_lat, 0, target_lon, target_lat, 0)
    altitude_diff = target_alt - jammer_alt
    elevation = math.degrees(math.atan2(altitude_diff, ground_distance))
    
    return azimuth, elevation

# ------------------------------
# 数据存储管理器
# ------------------------------
class DataStorage:
    """数据存储管理器"""
    
    def __init__(self):
        self.fusion_data_history = []
        self.command_history = []
        self.data_lock = threading.Lock()
        
    def save_fusion_data(self, topic: str, data: dict):
        """保存融合数据"""
        with self.data_lock:
            record = {
                'timestamp': datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                'topic': topic,
                'data': data,
                'target_count': len(data.get('target_info', []))
            }
            self.fusion_data_history.append(record)
            #logger.info(f"保存融合数据，目标数量: {record['target_count']}")
            
    def save_command(self, command: ControlCommand):
        """保存控制指令"""
        with self.data_lock:
            record = {
                'timestamp': datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                'command': asdict(command)
            }
            self.command_history.append(record)
            #logger.info(f"保存控制指令: {command.jammer_id}")
            
    def export_data(self, filename: str):
        """导出所有数据到JSON文件"""
        with self.data_lock:
            data = {
                'fusion_data': self.fusion_data_history,
                'commands': self.command_history,
                'export_time': datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            }
            with open(filename, 'w', encoding='utf-8') as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
            #logger.info(f"数据已导出到: {filename}")


# ------------------------------
# 策略决策引擎
# ------------------------------
class StrategyEngine:
    """策略决策引擎"""
    
    RADAR_MODES = ["suppress", "deception", "deception_slice", "deception_copy", "deception_distance", "deception_speed", "deception_custom", "noise"]
    COMM_MODES = ["suppression", "suppress", "barrage", "frequency_hopping", "navigation_deception", "tracking", "standby"]
    
    def __init__(self):
        self.jammers: Dict[str, JammerPosition] = {}
        self.current_targets: List[TargetInfo] = []
        self.data_lock = threading.Lock()
        self.data_storage = DataStorage()
        self.max_jammer_count = 20  # 最大干扰机数量
        self.pan_tilt_controllers: Dict[str, PanTiltController] = {}  # 新增：云台控制器实例
        self.is_jamming_enabled: bool = False  # 干扰开关标志位
        
        # 瞄准策略配置
        self.targeting_strategy = "closest"  # 默认一对一瞄准
        self.merge_distance = 1000.0  # 默认合并距离1000m
        
        # 初始化示例干扰机
        self.init_default_jammers()
        
        # 从配置文件加载瞄准策略
        self._load_targeting_strategy_from_config()
    
    def enable_jamming(self) -> bool:
        """开启干扰模式"""
        with self.data_lock:
            if not self.is_jamming_enabled:
                self.is_jamming_enabled = True
                logger.info("干扰模式已开启")
                return True
            return False
    
    def _load_targeting_strategy_from_config(self):
        """从配置文件加载瞄准策略配置"""
        jammers_config_path = os.path.join(WRITABLE_DIR, "jammers_config.json")
        try:
            if os.path.exists(jammers_config_path):
                with open(jammers_config_path, 'r', encoding='utf-8') as f:
                    config = json.load(f)
                    targeting_config = config.get("targeting_strategy", {})
                    self.targeting_strategy = targeting_config.get("strategy_type", "closest")
                    self.merge_distance = targeting_config.get("merge_distance", 1000.0)
                    logger.info(f"✅ 加载瞄准策略配置: 类型={self.targeting_strategy}, 合并距离={self.merge_distance}m")
        except Exception as e:
            logger.error(f"加载瞄准策略配置失败: {e}")
    
    def disable_jamming(self) -> bool:
        """关闭干扰模式"""
        with self.data_lock:
            if self.is_jamming_enabled:
                self.is_jamming_enabled = False
                logger.info("干扰模式已关闭")
                return True
            return False
    
    def is_jamming_active(self) -> bool:
        """获取干扰模式状态"""
        with self.data_lock:
            return self.is_jamming_enabled
    
    def load_encapsulation_config(self, name: str) -> Optional[Dict]:
        """加载策略封装配置"""
        filepath = os.path.join(ENCAPSULATION_DIR, f"{name}.json")
        try:
            with open(filepath, 'r', encoding='utf-8') as f:
                return json.load(f)
        except Exception as e:
            logger.error(f"加载封装配置失败 {name}: {e}")
            return None
    
    def get_available_encapsulations(self) -> List[str]:
        """获取可用的策略封装列表"""
        if not os.path.exists(ENCAPSULATION_DIR):
            return []
        return [f[:-5] for f in os.listdir(ENCAPSULATION_DIR) if f.endswith('.json')]
    
    def start_jamming_with_config(self, jammer: JammerPosition, mode_params: dict = None) -> bool:
        """根据参数配置启动干扰机真实干扰命令
        
        参数:
            jammer: 干扰机对象
            mode_params: 模式参数字典（从策略配置加载），如果为None则从配置文件加载
        """
        if jammer.jammer_type == "radar":
            return self._start_radar_jamming(jammer, mode_params)
        elif jammer.jammer_type == "communication":
            return self._start_comm_jamming(jammer, mode_params)
        else:
            logger.warning(f"未知干扰机类型: {jammer.jammer_type}")
            return False
    
    def _start_radar_jamming(self, jammer: JammerPosition, mode_params: dict = None) -> bool:
        """启动雷达干扰机（压制/欺骗模式）
        
        参数:
            jammer: 干扰机对象
            mode_params: 模式参数字典（必须包含 'mode' 键和对应参数）
        """
        if mode_params:
            params = mode_params
            mode = params.get('_mode', jammer.jamming_mode)
        else:
            # mode_params 为 None 时，回退到兜底逻辑（仅在直接点击开启干扰时走到此处）
            # 尝试从 target_response_strategies 找雷达策略配置
            config = None
            try:
                response_strategies = self.load_target_response_strategies()
                for target_strategies in response_strategies.values():
                    for strat in target_strategies:
                        if strat.get('jammer_type') == 'radar':
                            enc_name = strat.get('name', '')
                            config = self.load_encapsulation_config(enc_name)
                            if config and config.get('jammer_type') == 'radar':
                                logger.info(f"[兜底] 加载雷达封装配置: {enc_name}")
                                break
                    if config:
                        break
            except Exception:
                pass
            
            if not config or config.get('jammer_type') != 'radar':
                logger.error(f"无法加载有效的雷达干扰配置")
                return False
            
            mode = config.get('mode', 'blanket_narrowband')
            params = config.get('params', {})
            params['_mode'] = mode
        
        # 创建雷达策略实例
        radar_strategy = RadarStrategies()
        
        try:
            # 连接设备
            success, message = radar_strategy.connect()
            if not success:
                logger.error(f"雷达干扰机 {jammer.jammer_id} 连接失败: {message}")
                return False
            
            if mode == "blanket_narrowband":
                # 压制干扰-窄带模式
                cf_mhz = float(params.get("cf", 3000))  # MHz
                # 兼容 bandwidth 和 fre_span 两种参数名
                fre_span_mhz = float(params.get("fre_span", params.get("bandwidth", 10)))  # MHz
                jamming_type = 0  # 窄带干扰
                rf_atten = str(params.get("rf_atten", params.get("emit_atten", "0")))
                
                # 转换为Hz
                cf_hz = cf_mhz * 1e6
                fre_span_hz = fre_span_mhz * 1e6
                
                logger.info(f"启动雷达压制干扰-窄带 {jammer.jammer_id}: 频率={cf_mhz}MHz, 带宽={fre_span_mhz}MHz")
                
                success, message = radar_strategy.start_blanket_jamming(
                    cf=cf_hz,
                    fre_span=fre_span_hz,
                    jamming_type=jamming_type,
                    rf_atten=rf_atten
                )
            elif mode == "blanket_comb":
                # 压制干扰-梳状谱模式
                cf_mhz = float(params.get("cf", 3000))  # MHz
                fre_span_mhz = float(params.get("fre_span", params.get("bandwidth", 10)))  # MHz
                jamming_type = 1  # 梳状谱干扰
                subband_quantity = int(params.get("subband_quantity", 10))
                subband_step_mhz = float(params.get("subband_step", 10))  # MHz
                subband_interval_mhz = float(params.get("subband_interval", 10))  # MHz
                rf_atten = str(params.get("rf_atten", params.get("emit_atten", "0")))
                
                # 转换为Hz
                cf_hz = cf_mhz * 1e6
                fre_span_hz = fre_span_mhz * 1e6
                subband_step_hz = subband_step_mhz * 1e6
                subband_interval_hz = subband_interval_mhz * 1e6
                
                logger.info(f"启动雷达压制干扰-梳状谱 {jammer.jammer_id}: 频率={cf_mhz}MHz, 带宽={fre_span_mhz}MHz, 子带数量={subband_quantity}")
                
                success, message = radar_strategy.start_blanket_jamming(
                    cf=cf_hz,
                    fre_span=fre_span_hz,
                    jamming_type=jamming_type,
                    subband_quantity=subband_quantity,
                    subband_step=subband_step_hz,
                    subband_interval=subband_interval_hz,
                    rf_atten=rf_atten
                )
            
            elif mode == "tone":
                # 单音干扰模式
                cf_mhz = float(params.get("cf", 3000))  # MHz
                rf_atten = str(params.get("rf_atten", "0"))
                
                # 转换为Hz
                cf_hz = cf_mhz * 1e6
                
                logger.info(f"启动雷达单音干扰 {jammer.jammer_id}: 频率={cf_mhz}MHz")
                
                success, message = radar_strategy.start_tone_jamming(
                    cf=cf_hz,
                    rf_atten=rf_atten
                )
            
            elif mode.startswith("deception"):
                # 欺骗干扰模式（包括所有子模式）
                cf_mhz = float(params.get("cf", params.get("center_freq", 3000)))  # MHz
                bandwidth_mhz = float(params.get("bandwidth", params.get("fre_span", 10)))  # MHz
                emit_atten = str(params.get("emit_atten", params.get("rf_atten", "10")))
                
                # 获取干扰类型
                jamming_type = str(params.get("jamming_type", "5"))
                
                # 获取切片相关参数
                slice_length = int(params.get("slice_length", 100))
                receive_delay = int(params.get("receive_delay", 10))
                emit_delay = int(params.get("emit_delay", 5))
                slice_interval = int(params.get("slice_interval", 10))
                
                # 获取复制相关参数
                repeated_times = int(params.get("repeated_times", 4))
                
                # 获取距离速度相关参数
                start_drag_distance = float(params.get("start_drag_distance", 10e3))
                stop_drag_distance = float(params.get("stop_drag_distance", 30e3))
                start_ddsp_freq = float(params.get("start_ddsp_freq", 10e3))
                stop_ddsp_freq = float(params.get("stop_ddsp_freq", 30e3))
                start_hold_time = int(params.get("start_hold_time", 5000))
                stop_hold_time = int(params.get("stop_hold_time", 5000))
                drag_time = float(params.get("drag_time", 100e3))
                
                # 获取自定义干扰相关参数
                jamming_frequency1 = int(params.get("jamming_frequency1", 0))
                jamming_frequency2 = int(params.get("jamming_frequency2", 0))
                
                # 获取全部相关参数
                digital_gain = int(params.get("digital_gain", 0))
                digital_gain_method = int(params.get("digital_gain_method", 0))
                
                # 获取触发和参考电平参数
                trigger_condition = str(params.get("trigger_condition", "-40"))
                ref_level = str(params.get("ref_level", "-9"))
                
                # 转换为Hz
                cf_hz = cf_mhz * 1e6
                bandwidth_hz = bandwidth_mhz * 1e6
                
                logger.info(f"启动雷达欺骗干扰 {jammer.jammer_id}: 频率={cf_mhz}MHz, 带宽={bandwidth_mhz}MHz, 类型={jamming_type}")
                
                success, message = radar_strategy.start_deception_jamming(
                    cf=cf_hz,
                    bandwidth=bandwidth_hz,
                    emit_atten=emit_atten,
                    jamming_type=jamming_type,
                    # 切片相关参数
                    slice_length=slice_length,
                    receive_delay=receive_delay,
                    emit_delay=emit_delay,
                    slice_interval=slice_interval,
                    # 复制相关参数
                    repeated_times=repeated_times,
                    # 距离速度相关参数
                    start_drag_distance=start_drag_distance,
                    stop_drag_distance=stop_drag_distance,
                    start_ddsp_freq=start_ddsp_freq,
                    stop_ddsp_freq=stop_ddsp_freq,
                    start_hold_time=start_hold_time,
                    stop_hold_time=stop_hold_time,
                    drag_time=drag_time,
                    # 自定义干扰相关参数
                    jamming_frequency1=jamming_frequency1,
                    jamming_frequency2=jamming_frequency2,
                    # 全部相关参数
                    digital_gain=digital_gain,
                    digital_gain_method=digital_gain_method,
                    # 触发和参考电平参数
                    trigger_condition=trigger_condition,
                    ref_level=ref_level
                )
                
            else:
                logger.warning(f"雷达干扰机 {jammer.jammer_id} 不支持的模式: {mode}")
                radar_strategy.disconnect()
                return False
            
            if success:
                logger.info(f"雷达干扰机 {jammer.jammer_id} 启动成功: {message}")
                return True
            else:
                logger.error(f"雷达干扰机 {jammer.jammer_id} 启动失败: {message}")
                radar_strategy.disconnect()
                return False
                
        except Exception as e:
            logger.error(f"雷达干扰机 {jammer.jammer_id} 启动异常: {str(e)}")
            try:
                radar_strategy.disconnect()
            except:
                pass
            return False
    
    def _start_comm_jamming(self, jammer: JammerPosition, mode_params: dict = None, mode: str = None) -> bool:
        """启动通信干扰机（压制/阻塞/跳频/导航欺骗/跟踪/待机模式）
        
        通信模式:
        - suppression(压制模式) -> start_aiming_interference()
        - barrage(阻塞干扰) -> start_blocking_interference()
        - frequency_hopping(跳频干扰) -> start_frequency_hopping_interference()
        - navigation_deception(导航欺骗) -> start_navigation_deception()
        - tracking(跟踪干扰) / standby(待机模式) -> start_suppression_with_config()
        
        参数:
            jammer: 干扰机对象
            mode_params: 模式参数字典（可选，如果为None则从配置文件加载）
            mode: 干扰模式（可选，如果不提供则使用jammer.jamming_mode）
        """
        controller = self.pan_tilt_controllers.get(jammer.jammer_id)
        if not controller:
            logger.error(f"未找到干扰机 {jammer.jammer_id} 的控制器")
            return False
        
        # suppress 是 suppression 的别名，统一映射
        _mode_alias = {'suppress': 'suppression'}
        effective_mode = _mode_alias.get(mode if mode else jammer.jamming_mode,
                                        mode if mode else jammer.jamming_mode)
        
        if effective_mode not in self.COMM_MODES:
            logger.warning(f"通信干扰机 {jammer.jammer_id} 不支持的模式: {effective_mode}")
            return False
        
        if mode_params:
            params = mode_params
        else:
            config = self.load_encapsulation_config(effective_mode)
            if not config or config.get("jammer_type") != "communication":
                config = self.load_encapsulation_config("导航干扰")
                if not config or config.get("jammer_type") != "communication":
                    logger.error(f"无法加载有效的通信干扰配置")
                    return False
            params = config.get("params", {})
        
        channel = int(params.get("channel", 1))
        # center_freq_hz 可能是字符串（封装配置中以字符串存储）
        center_freq_hz = float(params.get("center_freq_hz", params.get("center_freq", 1575420000)))
        power_db = float(params.get("power_db", 0))
        
        if effective_mode == "suppression":
            logger.info(f"启动通信干扰机 {jammer.jammer_id}: 压制模式, 频率={center_freq_hz/1e6:.2f}MHz")
            return controller.start_aiming_interference(
                channel=channel,
                center_freq_hz=center_freq_hz,
                power_db=power_db
            )
        
        elif effective_mode == "barrage":
            bandwidth_hz = float(params.get("bandwidth_hz", params.get("bandwidth", 125000000)))
            comb_spacing_hz = float(params.get("comb_spacing_hz", 10000000))
            logger.info(f"启动通信干扰机 {jammer.jammer_id}: 阻塞干扰, 频率={center_freq_hz/1e9:.2f}GHz, 带宽={bandwidth_hz/1e6:.2f}MHz")
            return controller.start_blocking_interference(
                channel=channel,
                center_freq_hz=center_freq_hz,
                bandwidth_hz=bandwidth_hz,
                comb_spacing_hz=comb_spacing_hz,
                power_db=power_db
            )
        
        elif effective_mode == "frequency_hopping":
            bandwidth_hz = float(params.get("bandwidth_hz", params.get("bandwidth", 100000000)))
            sweep_step_hz = float(params.get("sweep_step_hz", params.get("sweep_step", 500000)))
            dwell_time_us = float(params.get("dwell_time_us", params.get("dwell_time", 50)))
            logger.info(f"启动通信干扰机 {jammer.jammer_id}: 跳频干扰, 频率={center_freq_hz/1e9:.2f}GHz, 带宽={bandwidth_hz/1e6:.2f}MHz, 步进={sweep_step_hz/1e3:.0f}kHz")
            return controller.start_frequency_hopping_interference(
                channel=channel,
                center_freq_hz=center_freq_hz,
                bandwidth_hz=bandwidth_hz,
                sweep_step_hz=sweep_step_hz,
                dwell_time_us=dwell_time_us,
                power_db=power_db
            )
        
        elif effective_mode == "navigation_deception":
            deception_mode = params.get("deception_mode", "gps")
            target_lat = float(params.get("target_lat", 39.9042))
            target_lon = float(params.get("target_lon", 116.4074))
            target_alt = float(params.get("target_alt", 100.0))
            logger.info(f"启动通信干扰机 {jammer.jammer_id}: 导航欺骗, 类型={deception_mode}, 目标=({target_lat}, {target_lon})")
            return controller.start_navigation_deception(
                channel=channel,
                target_lat=target_lat,
                target_lon=target_lon,
                target_alt=target_alt,
                deception_type=deception_mode,
                power_db=power_db
            )
        
        elif effective_mode in ["tracking", "standby"]:
            logger.info(f"通信干扰机 {jammer.jammer_id}: {effective_mode}模式，使用默认配置")
            return controller.start_suppression_with_config()
        
        logger.warning(f"通信干扰机 {jammer.jammer_id} 不支持的模式: {effective_mode}")
        return False
    
    def generate_steering_commands(self) -> List[ControlCommand]:
        """生成转向控制指令（独立于干扰开关，不控制功率）"""
        commands = []
        logger.info("开始生成转向控制指令")
        
        with self.data_lock:
            if not self.current_targets:
                logger.info("没有检测到目标，生成默认转向指令")
                for jammer in self.jammers.values():
                    if jammer.is_active:
                        command = ControlCommand(
                            jammer_id=jammer.jammer_id,
                            azimuth=jammer.azimuth if hasattr(jammer, 'azimuth') else jammer.default_azimuth,
                            elevation=jammer.elevation if hasattr(jammer, 'elevation') else jammer.default_elevation,
                            power=0.0,  # 转向指令不控制功率
                            timestamp=datetime.now().strftime("%Y%m%d%H%M%S"),
                            ip=jammer.ip,
                            jamming_mode=jammer.jamming_mode
                        )
                        commands.append(command)
                        logger.info(f"干扰机 {jammer.jammer_id} 生成默认转向指令: 方位角={command.azimuth}°, 俯仰角={command.elevation}°")
                return commands
            
            logger.info(f"检测到 {len(self.current_targets)} 个目标，生成转向指令")
            logger.info(f"使用瞄准策略: {self.targeting_strategy}, 合并距离: {self.merge_distance}m")
            
            for jammer in self.jammers.values():
                if not jammer.is_active:
                    logger.info(f"干扰机 {jammer.jammer_id} 未激活，跳过")
                    continue
                
                # 根据瞄准策略选择/合并目标
                target = self.apply_targeting_strategy(jammer, self.current_targets, strategy_type=self.targeting_strategy, merge_distance=self.merge_distance)
                
                if not target:
                    logger.info(f"干扰机 {jammer.jammer_id} 未找到合适目标，使用默认转向")
                    command = ControlCommand(
                        jammer_id=jammer.jammer_id,
                        azimuth=jammer.azimuth if hasattr(jammer, 'azimuth') else jammer.default_azimuth,
                        elevation=jammer.elevation if hasattr(jammer, 'elevation') else jammer.default_elevation,
                        power=0.0,
                        timestamp=datetime.now().strftime("%Y%m%d%H%M%S"),
                        ip=jammer.ip,
                        jamming_mode=jammer.jamming_mode
                    )
                else:
                    azimuth, elevation = calculate_azimuth_elevation(
                        jammer.longitude, jammer.latitude, jammer.altitude,
                        target.location.longitude, target.location.latitude, target.location.altitude
                    )
                    
                    logger.info(f"干扰机 {jammer.jammer_id} 目标转向: 方位角={azimuth:.2f}°, 俯仰角={elevation:.2f}°")
                    
                    command = ControlCommand(
                        jammer_id=jammer.jammer_id,
                        azimuth=azimuth,
                        elevation=elevation,
                        power=0.0,
                        timestamp=datetime.now().strftime("%Y%m%d%H%M%S"),
                        ip=jammer.ip,
                        jamming_mode=jammer.jamming_mode
                    )
                
                self.data_storage.save_command(command)
                commands.append(command)
        
        return commands
    
    def stop_jamming_with_config(self, jammer: JammerPosition) -> bool:
        """根据参数配置停止干扰机"""
        if jammer.jammer_type == "radar":
            # 对于雷达干扰机，使用雷达策略的停止方法
            radar_strategy = RadarStrategies()
            
            try:
                # 连接设备
                success, message = radar_strategy.connect()
                if not success:
                    logger.error(f"雷达干扰机 {jammer.jammer_id} 连接失败: {message}")
                    return False
                
                # 根据干扰模式停止相应的干扰
                if jammer.jamming_mode in ["blanket", "blanket_narrowband", "blanket_comb"]:
                    success, message = radar_strategy.stop_blanket_jamming()
                elif jammer.jamming_mode.startswith("deception"):
                    success, message = radar_strategy.stop_deception_jamming()
                elif jammer.jamming_mode == "tone":
                    success, message = radar_strategy.stop_tone_jamming()
                else:
                    # 如果模式不明，尝试停止所有可能的干扰
                    logger.warning(f"雷达干扰机 {jammer.jammer_id} 模式不明，尝试停止所有干扰")
                    success1, _ = radar_strategy.stop_blanket_jamming()
                    success2, _ = radar_strategy.stop_deception_jamming()
                    success3, _ = radar_strategy.stop_tone_jamming()
                    success = success1 or success2 or success3
                    message = "已尝试停止所有雷达干扰"
                
                if success:
                    logger.info(f"雷达干扰机 {jammer.jammer_id} 停止成功: {message}")
                else:
                    logger.error(f"雷达干扰机 {jammer.jammer_id} 停止失败: {message}")
                
                radar_strategy.disconnect()
                return success
                
            except Exception as e:
                logger.error(f"雷达干扰机 {jammer.jammer_id} 停止异常: {str(e)}")
                try:
                    radar_strategy.disconnect()
                except:
                    pass
                return False
        
        elif jammer.jammer_type == "communication":
            # 对于通信干扰机，使用原有的 PanTiltController 方法
            controller = self.pan_tilt_controllers.get(jammer.jammer_id)
            if not controller:
                logger.error(f"未找到干扰机 {jammer.jammer_id} 的控制器")
                return False
            
            if jammer.jamming_mode == "navigation_deception":
                return controller.stop_navigation_deception()
            else:
                return controller.stop_interference()
        
        logger.warning(f"未知干扰机类型: {jammer.jammer_type}")
        return False
    
    def _find_best_mode_params_for_jammer(self, jammer: JammerPosition) -> Optional[dict]:
        """从 target_response_strategies 中找该干扰机类型匹配的封装配置参数
        
        遍历所有目标类型的策略，找到 jammer_type 匹配的第一条策略并加载其封装配置。
        返回包含 '_mode' 键的参数字典，供 _start_radar_jamming/_start_comm_jamming 使用。
        """
        try:
            response_strategies = self.load_target_response_strategies()
            for target_strategies in response_strategies.values():
                for strat in target_strategies:
                    if strat.get('jammer_type') != jammer.jammer_type:
                        continue
                    enc_name = strat.get('name', '')
                    config = self.load_encapsulation_config(enc_name)
                    if config and config.get('jammer_type') == jammer.jammer_type:
                        mode = config.get('mode', jammer.jamming_mode)
                        params = dict(config.get('params', {}))
                        params['_mode'] = mode
                        logger.info(f"[开启干扰] 干扰机 {jammer.jammer_id} 使用封装配置 '{enc_name}' (模式: {mode})")
                        return params
        except Exception as e:
            logger.error(f"查找封装配置失败: {e}")
        logger.warning(f"[开启干扰] 未找到干扰机 {jammer.jammer_id} ({jammer.jammer_type}) 的封装配置，使用默认参数")
        return None

    def generate_jamming_commands(self, enable: bool, mqtt_client=None) -> List[ControlCommand]:
        """生成干扰模式开关指令（根据干扰机类型和模式发送真实命令）
        
        如果策略没开启，则默认打开以下配置文件配置的策略：
        - 2.4G通讯干扰.json
        - 5.8G通讯干扰.json
        - 导航干扰.json
        - 雷达压制12G.json
        """
        commands = []
        power = 1.0 if enable else 0.0
        action = "开启" if enable else "关闭"
        
        logger.info(f"[{action}干扰] 开始处理激活干扰机")
        
        if not self.is_jamming_enabled and enable:
            logger.warning("无法开启干扰：干扰模式未开启，将使用默认策略配置")
            default_strategies = [
                "2.4G通讯干扰.json",
                "5.8G通讯干扰.json", 
                "导航干扰.json",
                "雷达压制12G.json"
            ]
            for strategy_file in default_strategies:
                strategy_name = strategy_file.replace(".json", "")
                config = self.load_encapsulation_config(strategy_name)
                if config:
                    logger.info(f"加载默认策略配置: {strategy_name}")
                else:
                    logger.warning(f"无法加载默认策略配置: {strategy_name}")
        
        with self.data_lock:
            for jammer in self.jammers.values():
                if jammer.is_active:
                    if enable:
                        logger.info(f"[开启干扰] {jammer.jammer_id} ({jammer.jammer_type})")
                        mode_params = self._find_best_mode_params_for_jammer(jammer)
                        success = self.start_jamming_with_config(jammer, mode_params)
                        # 可视化参数事件：手动开启干扰时也独立发送，不依赖目标/转向流程
                        if mqtt_client:
                            try:
                                from viz_mqtt_publisher import VizMqttPublisher
                                viz = VizMqttPublisher(mqtt_client)
                                mode_for_viz = ""
                                params_for_viz = {}
                                if isinstance(mode_params, dict):
                                    mode_for_viz = str(mode_params.get("_mode", getattr(jammer, "jamming_mode", "")))
                                    params_for_viz = {k: v for k, v in mode_params.items() if k != "_mode"}
                                else:
                                    mode_for_viz = str(getattr(jammer, "jamming_mode", ""))

                                ok = viz.publish_jamming_params_event(
                                    jammer_id=jammer.jammer_id,
                                    jammer_type=jammer.jammer_type,
                                    mode=mode_for_viz,
                                    params=params_for_viz,
                                    strategy_name="manual_toggle",
                                    target_id=None,
                                    target_location=None,
                                    success=success,
                                    source="manual_toggle",
                                )
                                if ok:
                                    logger.info(f"[viz] jamming_params 已发布: jammer={jammer.jammer_id}, topic=viz_events_jamming_params, source=manual_toggle")
                                else:
                                    logger.warning(f"[viz] jamming_params 发布失败: jammer={jammer.jammer_id}, topic=viz_events_jamming_params（mqtt 未连接或 broker 拒绝）")
                            except Exception as e:
                                logger.warning(f"[viz] jamming_params 发布异常: jammer={jammer.jammer_id}, err={str(e)}")
                    else:
                        logger.info(f"[关闭干扰] {jammer.jammer_id} ({jammer.jammer_type})")
                        success = self.stop_jamming_with_config(jammer)
                    logger.info(f"[{'开启' if enable else '关闭'}干扰] {jammer.jammer_id} {'成功' if success else '失败'}")
                    
                    command = ControlCommand(
                        jammer_id=jammer.jammer_id,
                        azimuth=jammer.azimuth if hasattr(jammer, 'azimuth') else jammer.default_azimuth,
                        elevation=jammer.elevation if hasattr(jammer, 'elevation') else jammer.default_elevation,
                        power=power,
                        timestamp=datetime.now().strftime("%Y%m%d%H%M%S"),
                        ip=jammer.ip,
                        jamming_mode=jammer.jamming_mode
                    )
                    commands.append(command)
        
        return commands
    
    def start_jamming_all(self, mqtt_client=None) -> List[ControlCommand]:
        """启动所有激活的干扰机（干扰模式开关指令）"""
        return self.generate_jamming_commands(enable=True, mqtt_client=mqtt_client)
    
    def stop_jamming_all(self) -> List[ControlCommand]:
        """停止所有干扰机（干扰模式开关指令）"""
        return self.generate_jamming_commands(enable=False)
        
    def init_default_jammers(self):
        """从配置文件初始化干扰机配置"""
        jammers_config_path = os.path.join(WRITABLE_DIR, "jammers_config.json")
        
        # 尝试从文件读取配置
        if os.path.exists(jammers_config_path):
            try:
                with open(jammers_config_path, 'r', encoding='utf-8') as f:
                    config = json.load(f)
                
                for jammer_data in config.get("jammers", []):
                    # 从配置数据创建JammerPosition对象
                    jammer = JammerPosition(
                        jammer_id=jammer_data.get("id"),
                        jammer_type=jammer_data.get("type"),
                        longitude=jammer_data.get("location", [0.0, 0.0, 0.0])[0],
                        latitude=jammer_data.get("location", [0.0, 0.0, 0.0])[1],
                        altitude=jammer_data.get("location", [0.0, 0.0, 0.0])[2],
                        is_active=jammer_data.get("status") == "active",
                        ip=jammer_data.get("ip"),
                        jamming_mode="suppress",  # 默认干扰模式
                        suppression_ip=jammer_data.get("ip"),
                        suppression_port=20002,  # 默认端口
                        amplifier_ip=jammer_data.get("ip"),
                        amplifier_port=20003  # 默认端口
                    )
                    self.add_jammer(jammer)
                
                logger.info(f"从配置文件加载了 {len(config.get('jammers', []))} 个干扰机")
                return
            except Exception as e:
                logger.error(f"读取干扰机配置文件失败: {str(e)}")
        
        # 如果文件不存在或读取失败，使用默认配置
        logger.warning("使用默认干扰机配置")
        default_jammers = [
            JammerPosition(
                jammer_id="radar_1",
                jammer_type="radar",
                longitude=113.89523,
                latitude=22.223115,
                altitude=50.0,
                is_active=False,
                ip="172.16.10.17",
                jamming_mode="suppress",
                suppression_ip="172.16.10.17",
                suppression_port=20002,
                amplifier_ip="172.16.10.17",
                amplifier_port=20003
            ),
            JammerPosition(
                jammer_id="radar_2",
                jammer_type="radar",
                longitude=113.90000,
                latitude=22.225000,
                altitude=50.0,
                is_active=False,
                ip="172.16.10.16",
                jamming_mode="suppress",
                suppression_ip="172.16.10.16",
                suppression_port=20002,
                amplifier_ip="172.16.10.16",
                amplifier_port=20003
            ),
            JammerPosition(
                jammer_id="comm_1",
                jammer_type="communication",
                longitude=113.89523,
                latitude=22.226000,
                altitude=0.0,
                is_active=False,
                ip="172.16.10.34",
                jamming_mode="suppress",
                suppression_ip="172.16.10.34",
                suppression_port=20002,
                amplifier_ip="172.16.10.34",
                amplifier_port=20003
            ),
            JammerPosition(
                jammer_id="comm_2",
                jammer_type="communication",
                longitude=113.89000,
                latitude=22.225000,
                altitude=50.0,
                is_active=False,
                ip="172.16.10.18",
                jamming_mode="suppress",
                suppression_ip="172.16.10.18",
                suppression_port=20002,
                amplifier_ip="172.16.10.18",
                amplifier_port=20003
            )
        ]
        
        for jammer in default_jammers:
            self.add_jammer(jammer)
        
        # 将默认配置保存到文件
        self.save_jammers_config()
    
    def save_jammers_config(self):
        """将干扰机配置保存到文件"""
        jammers_config_path = os.path.join(WRITABLE_DIR, "jammers_config.json")
        
        try:
            jammers_data = []
            for jammer in self.jammers.values():
                jammer_data = {
                    "id": jammer.jammer_id,
                    "name": f"{jammer.jammer_type}干扰机{jammer.jammer_id.split('_')[-1]}",
                    "type": jammer.jammer_type,
                    "ip": jammer.ip,
                    "location": [jammer.longitude, jammer.latitude, jammer.altitude],
                    "status": "active" if jammer.is_active else "idle",
                    "power": 1.0
                }
                jammers_data.append(jammer_data)
            
            config = {"jammers": jammers_data}
            
            with open(jammers_config_path, 'w', encoding='utf-8') as f:
                json.dump(config, f, ensure_ascii=False, indent=2)
            
            logger.info(f"保存了 {len(jammers_data)} 个干扰机配置到文件")
        except Exception as e:
            logger.error(f"保存干扰机配置文件失败: {str(e)}")
    
    # ------------------------------
    # 干扰机配置接口函数
    # ------------------------------
    
    def add_jammer(self, jammer: JammerPosition) -> bool:
        """添加干扰机"""
        with self.data_lock:
            if len(self.jammers) >= self.max_jammer_count:
                logger.warning(f"干扰机数量已达上限 ({self.max_jammer_count})")
                return False
            if jammer.jammer_id in self.jammers:
                logger.warning(f"干扰机ID已存在: {jammer.jammer_id}")
                return False
            
            self.jammers[jammer.jammer_id] = jammer
            logger.info(f"添加干扰机: {jammer.jammer_id}")
            
            # 注意：通信干扰机的控制器不在此处创建（此时未连接）
            # 控制器在 set_jammer_active(True) 时从 JammerConnectionManager 复用已连接实例
                
        # 保存配置到文件
        self.save_jammers_config()
        return True
    
    def remove_jammer(self, jammer_id: str) -> bool:
        """移除干扰机"""
        with self.data_lock:
            if jammer_id in self.jammers:
                del self.jammers[jammer_id]
                # 同时移除对应的云台控制器
                if jammer_id in self.pan_tilt_controllers:
                    del self.pan_tilt_controllers[jammer_id]
                logger.info(f"移除干扰机: {jammer_id}")
            else:
                return False
        
        # 保存配置到文件
        self.save_jammers_config()
        return True
    
    def update_jammer(self, jammer: JammerPosition) -> bool:
        """更新干扰机配置"""
        with self.data_lock:
            if jammer.jammer_id in self.jammers:
                self.jammers[jammer.jammer_id] = jammer
                logger.info(f"更新干扰机: {jammer.jammer_id}")
            else:
                return False
        
        # 保存配置到文件
        self.save_jammers_config()
        return True
    
    def get_jammer(self, jammer_id: str) -> Optional[JammerPosition]:
        """获取干扰机配置"""
        with self.data_lock:
            return self.jammers.get(jammer_id)
    
    def get_all_jammers(self) -> List[JammerPosition]:
        """获取所有干扰机"""
        with self.data_lock:
            return list(self.jammers.values())
    
    def set_jammer_active(self, jammer_id: str, active: bool) -> bool:
        """设置干扰机激活状态"""
        with self.data_lock:
            if jammer_id in self.jammers:
                self.jammers[jammer_id].is_active = active
                jammer = self.jammers[jammer_id]
                print(f"设置干扰机 {jammer_id} 激活状态: {active} 类型: {jammer.jammer_type}")
                
                if active:
                    if jammer.jammer_type == 'radar':
                        # 雷达干扰机：连接由 JammerConnectionManager 管理，策略引擎不重复创建
                        print(f"[策略引擎] 雷达干扰机 {jammer_id} 使用 JammerConnectionManager 连接")
                    elif jammer.jammer_type == 'communication':
                        # 通讯干扰机：优先使用 JammerConnectionManager 中已连接的控制器
                        # 避免使用 add_jammer() 里创建的未连接裸实例
                        try:
                            from jammer_connection_manager import JammerConnectionManager
                            conn_mgr = JammerConnectionManager()
                            if conn_mgr.is_connected(jammer_id) and jammer_id in conn_mgr.pantilt_controllers:
                                # 直接复用连接管理器中已连接好的控制器实例
                                self.pan_tilt_controllers[jammer_id] = conn_mgr.pantilt_controllers[jammer_id]
                                print(f"[策略引擎] 通讯干扰机 {jammer_id} 复用 JammerConnectionManager 中的已连接控制器")
                            else:
                                # 连接管理器中尚无连接，创建新控制器并尝试连接
                                if jammer_id not in self.pan_tilt_controllers:
                                    print(f"[策略引擎] 通讯干扰机 {jammer_id} 创建新 PanTiltController 并连接")
                                    pt_controller = PanTiltController(
                                        pan_tilt_ip=jammer.ip,
                                        suppression_ip=jammer.ip,
                                        amplifier_ip=jammer.ip,
                                        deception_ip=jammer.ip
                                    )
                                    pt_controller.connect_all()
                                    self.pan_tilt_controllers[jammer_id] = pt_controller
                                else:
                                    existing = self.pan_tilt_controllers[jammer_id]
                                    # 检查现有控制器是否已连接，若未连接则重新连接
                                    connected = getattr(existing, 'pan_tilt_connected', False) or \
                                                getattr(existing, '_pan_tilt_connected', False)
                                    if not connected:
                                        print(f"[策略引擎] 通讯干扰机 {jammer_id} 现有控制器未连接，重新连接")
                                        existing.connect_all()
                                    else:
                                        print(f"[策略引擎] 通讯干扰机 {jammer_id} 控制器已连接，跳过")
                        except Exception as e:
                            print(f"[策略引擎] 通讯干扰机 {jammer_id} 控制器初始化异常: {e}")
                else:
                    # 取消激活时，从策略引擎的映射中移除（不断开实际连接，由连接管理器负责）
                    if jammer.jammer_type == 'communication' and jammer_id in self.pan_tilt_controllers:
                        print(f"[策略引擎] 通讯干扰机 {jammer_id} 移除 pan_tilt_controllers 引用")
                        del self.pan_tilt_controllers[jammer_id]

                logger.info(f"设置干扰机 {jammer_id} 激活状态: {active}")
                # 保存配置到文件
                self.save_jammers_config()
                return True
            return False
    
    def get_active_jammer_count(self) -> int:
        """获取激活干扰机数量"""
        with self.data_lock:
            return sum(1 for jammer in self.jammers.values() if jammer.is_active)

    def start_jammers(self):
        """启动干扰机"""
        # for controller in self.pan_tilt_controllers.values():
        #     controller.start_aiming()

    def stop_jammers(self):
        """停止干扰机"""
        # for controller in self.pan_tilt_controllers.values():
        #     controller.stop_aiming()


    # ------------------------------
    # 数据处理函数
    # ------------------------------
    
    def update_targets(self, targets: List[TargetInfo], data_time: str):
        """更新目标信息"""
        with self.data_lock:
            self.current_targets = targets
    
    def select_best_target(self, jammer: JammerPosition) -> Optional[TargetInfo]:
        """为干扰机选择最佳目标"""
        if not self.current_targets:
            return None
        
        best_target = None
        best_score = -1
        
        for target in self.current_targets:
            # 计算距离
            distance = calculate_distance(
                jammer.longitude, jammer.latitude, jammer.altitude,
                target.location.longitude, target.location.latitude, target.location.altitude
            )
            
            # 检查是否在干扰范围内
            if distance > MAX_JAMMER_RANGE:
                continue
            
            # 计算得分：威胁等级 + (1 - 距离比)
            distance_ratio = distance / MAX_JAMMER_RANGE
            score = target.threat + (1 - distance_ratio)
            
            # 根据干扰机类型调整得分
            if jammer.jammer_type == "radar" and target.target_class in [1, 2]:
                score *= 1.5
            elif jammer.jammer_type == "communication" and target.target_class in [3, 4]:
                score *= 1.5
            
            if score > best_score:
                best_score = score
                best_target = target
        
        return best_target
    
    def apply_targeting_strategy(self, jammer: JammerPosition, targets: List[TargetInfo], 
                                 strategy_type: str = "closest", merge_distance: float = 1000.0) -> Optional[TargetInfo]:
        """应用瞄准策略，返回干扰机应该瞄准的目标
        
        参数:
            jammer: 干扰机对象
            targets: 目标列表
            strategy_type: 瞄准策略类型
                - "closest": 一对一瞄准（选最近的干扰机）
                - "merge": 多目标同时瞄准（距离小于 merge_distance 的目标合并为一个）
                - "nearest": 就近瞄准（选距离最近的目标）
            merge_distance: 合并距离阈值（米），仅在 strategy_type="merge" 时使用
            
        返回:
            TargetInfo: 干扰机应该瞄准的目标（可能是合并后的虚拟目标）
        """
        if not targets:
            return None
        
        # 过滤在范围内的目标
        in_range_targets = []
        for target in targets:
            distance = calculate_distance(
                jammer.longitude, jammer.latitude, jammer.altitude,
                target.location.longitude, target.location.latitude, target.location.altitude
            )
            if distance <= MAX_JAMMER_RANGE:
                in_range_targets.append((target, distance))
        
        if not in_range_targets:
            return None
        
        if strategy_type == "closest" or strategy_type == "nearest":
            closest_target, closest_distance = min(in_range_targets, key=lambda x: x[1])
            logger.info(f"[瞄准] {jammer.jammer_id} 选最近目标 距离={closest_distance:.0f}m")
            return closest_target
        
        elif strategy_type == "merge":
            sorted_targets = sorted(in_range_targets, key=lambda x: x[1])
            base_target, base_distance = sorted_targets[0]
            merged_targets = [base_target]
            
            for target, distance in sorted_targets[1:]:
                target_distance = calculate_distance(
                    base_target.location.longitude, base_target.location.latitude, base_target.location.altitude,
                    target.location.longitude, target.location.latitude, target.location.altitude
                )
                if target_distance < merge_distance:
                    merged_targets.append(target)
            
            if len(merged_targets) > 1:
                avg_lon = sum(t.location.longitude for t in merged_targets) / len(merged_targets)
                avg_lat = sum(t.location.latitude for t in merged_targets) / len(merged_targets)
                avg_alt = sum(t.location.altitude for t in merged_targets) / len(merged_targets)
                avg_threat = sum(t.threat for t in merged_targets) / len(merged_targets)
                
                merged_target = TargetInfo(
                    target_class=merged_targets[0].target_class,
                    speed=[0, 0, 0],
                    location=Point(
                        point_id=merged_targets[0].location.point_id,
                        time_stamp=merged_targets[0].location.time_stamp,
                        longitude=avg_lon,
                        latitude=avg_lat,
                        altitude=avg_alt
                    ),
                    threat=avg_threat
                )
                return merged_target
            else:
                return base_target
        
        else:
            logger.warning(f"[瞄准] 未知策略: {strategy_type}")
            return in_range_targets[0][0]
    
    def generate_control_commands(self) -> List[ControlCommand]:
        """生成控制指令"""
        commands = []
        # logger.info("开始生成控制指令")
        
        # # 调试信息：记录干扰器数量
        # logger.info(f"当前干扰器数量: {len(self.jammers)}")
        # for jammer_id, jammer in self.jammers.items():
        #     logger.info(f"干扰器 {jammer_id}: 状态={jammer.is_active}, IP={jammer.ip}")
        
        # with self.data_lock:
        #     if not self.current_targets:
        #         # 如果没有目标，生成默认指令
        #         logger.info("没有检测到目标，生成默认指令")
        #         for jammer in self.jammers.values():
        #             if jammer.is_active:
        #                 command = ControlCommand(
        #                     jammer_id=jammer.jammer_id,
        #                     azimuth=jammer.azimuth,
        #                     elevation=jammer.elevation,
        #                     power=0.1,
        #                     timestamp=datetime.now().strftime("%Y%m%d%H%M%S"),
        #                     ip=jammer.ip,
        #                     jamming_mode=jammer.jamming_mode
        #                 )
        #                 commands.append(command)
        #                 logger.info(f"为干扰器 {jammer.jammer_id} 生成默认指令")
        #         return commands
            
        #     logger.info(f"检测到 {len(self.current_targets)} 个目标，开始分配干扰任务")
            
        #     for jammer in self.jammers.values():
        #         if not jammer.is_active:
        #             logger.info(f"干扰器 {jammer.jammer_id} 未激活，跳过")
        #             continue
                
        #         # 选择最佳目标
        #         target = self.apply_targeting_strategy(jammer, self.current_targets, strategy_type=self.targeting_strategy, merge_distance=self.merge_distance)
        #         if not target:
        #             # 如果没有合适目标，指向默认方向
        #             logger.info(f"干扰器 {jammer.jammer_id} 未找到合适目标，使用默认方向")
        #             command = ControlCommand(
        #                 jammer_id=jammer.jammer_id,
        #                 azimuth=jammer.azimuth,
        #                 elevation=jammer.elevation,
        #                 power=0.1,
        #                 timestamp=datetime.now().strftime("%Y%m%d%H%M%S"),
        #                 ip=jammer.ip,
        #                 jamming_mode=jammer.jamming_mode
        #             )
        #         else:
        #             # 计算方位角和仰俯角
        #             azimuth, elevation = calculate_azimuth_elevation(
        #                 jammer.longitude, jammer.latitude, jammer.altitude,
        #                 target.location.longitude, target.location.latitude, target.location.altitude
        #             )
                    
        #             # 计算功率（基于距离）
        #             distance = calculate_distance(
        #                 jammer.longitude, jammer.latitude, jammer.altitude,
        #                 target.location.longitude, target.location.latitude, target.location.altitude
        #             )
        #             power = max(0.1, 1.0 - (distance / MAX_JAMMER_RANGE))
                    
        #             logger.info(f"干扰器 {jammer.jammer_id} 分配目标: "
        #                         f"方位角={azimuth:.2f}, 仰角={elevation:.2f}, "
        #                         f"距离={distance:.2f}m, 功率={power:.2f}")
                    
        #             command = ControlCommand(
        #                 jammer_id=jammer.jammer_id,
        #                 azimuth=azimuth,
        #                 elevation=elevation,
        #                 power=power,
        #                 timestamp=datetime.now().strftime("%Y%m%d%H%M%S"),
        #                 ip=jammer.ip,
        #                 jamming_mode=jammer.jamming_mode
        #             )
                
        #         logger.info(f"生成指令: {command}")
        #         self.data_storage.save_command(command)
        #         commands.append(command)
        
        # # 发送云台控制指令
        # for command in commands:
        #     try:

        #         # 俯仰角范围校验（0-90度）
        #         # 注意：直接使用计算得到的elevation值，不需要转换
        #         # PanTiltController的elevation参数：0=垂直向下，90=水平
        #         elevation = max(0, min(90, command.elevation))
                
        #         # 方位角范围校验（0-360度）
        #         azimuth = command.azimuth % 360
                
        #         logger.info(f"控制云台 {command.jammer_id}: "
        #                     f"方位角={azimuth:.2f}°, 俯仰角={elevation:.2f}°")
                
        #         # # 根据干扰机类型选择不同的云台控制方式
        #         # jammer = self.jammers.get(command.jammer_id)
        #         # if jammer and jammer.jammer_type == 'radar':
        #         #     # 雷达干扰机：云台控制由 radar_strategies 处理，跳过
        #         #     logger.info(f"雷达干扰机 {command.jammer_id} 的云台控制由 radar_strategies 处理")
        #         # elif jammer and jammer.jammer_type == 'communication':
        #         #     # 通讯干扰机：使用 PanTiltController 控制
        #         #     self.pan_tilt_controllers[command.jammer_id].move_to_angle(
        #         #         azimuth, 
        #         #         elevation
        #         #     )
        #         #     logger.info(f"成功发送云台控制指令: 干扰器={command.jammer_id}, "
        #         #                 f"方位角={azimuth:.2f}°, 俯仰角={elevation:.2f}°")
                
        #     except KeyError as e:
        #         error_msg = f"KeyError: 干扰器 {command.jammer_id} 的云台控制器不存在: {str(e)}"
        #         logger.error(error_msg)
        #     except AttributeError as e:
        #         error_msg = f"AttributeError: 干扰器 {command.jammer_id} 的云台控制器对象异常: {str(e)}"
        #         logger.error(error_msg)
        #     except Exception as e:
        #         error_msg = f"未知错误控制云台 {command.jammer_id}: {str(e)}"
        #         logger.error(error_msg, exc_info=True)
        
        return commands

    def process_fusion_data(self, topic: str, message: str) -> dict:
        """处理融合数据并保存"""
        try:
            data = json.loads(message)
            #logger.info(f"收到融合数据，topic: {topic}")
            #logger.info(f"原始数据键: {list(data.keys())}")
            
            # 保存数据（不打印日志）
            self.data_storage.save_fusion_data(topic, data)
            
            # 解析目标信息
            target_info_list = []
            target_data_list = data.get('target_info', [])
            logger.info(f"[融合数据] 目标数={len(target_data_list)}")
            
            for i, target_data in enumerate(target_data_list):
                try:
                    # 兼容不同的数据格式：location可能是列表[lon, lat, alt]或字典
                    location_raw = target_data.get('location', {})
                    
                    # 处理location为列表格式的情况 [longitude, latitude, altitude]
                    if isinstance(location_raw, list):
                        if len(location_raw) >= 3:
                            location_data = {
                                'point_id': target_data.get('point_id', i+1),
                                'time_stamp': target_data.get('time_stamp', data.get('time', '')),
                                'longitude': location_raw[0],
                                'latitude': location_raw[1],
                                'altitude': location_raw[2]
                            }
                        else:
                            location_data = {
                                'point_id': target_data.get('point_id', i+1),
                                'time_stamp': target_data.get('time_stamp', data.get('time', '')),
                                'longitude': target_data.get('longitude', 0),
                                'latitude': target_data.get('latitude', 0),
                                'altitude': target_data.get('altitude', 0)
                            }
                    elif isinstance(location_raw, dict):
                        # 字典格式
                        location_data = location_raw
                    else:
                        # 如果没有location字段，从target_data中获取坐标
                        location_data = {
                            'point_id': target_data.get('point_id', i+1),
                            'time_stamp': target_data.get('time_stamp', data.get('time', '')),
                            'longitude': target_data.get('longitude', 0),
                            'latitude': target_data.get('latitude', 0),
                            'altitude': target_data.get('altitude', 0)
                        }
                    
                    location = Point(
                        point_id=location_data.get('point_id', i+1),
                        time_stamp=location_data.get('time_stamp', data.get('time', '')),
                        longitude=location_data.get('longitude', 0),
                        latitude=location_data.get('latitude', 0),
                        altitude=location_data.get('altitude', 0)
                    )
                    
                    # 获取目标类型和威胁等级
                    target_class = target_data.get('class', target_data.get('target_class', 0))
                    threat = target_data.get('threat', 0)
                    speed = target_data.get('speed', [0, 0, 0])
                    
                    # logger.info(f"目标 {i+1} 解析结果: class={target_class}, threat={threat}, "
                    #            f"位置=({location.longitude:.6f}, {location.latitude:.6f}, {location.altitude:.2f})")
                    
                    target_info = TargetInfo(
                        target_class=target_class,
                        speed=speed,
                        location=location,
                        threat=threat
                    )
                    target_info_list.append(target_info)
                    
                except Exception as e:
                    logger.error(f"目标 {i+1} 解析失败: {target_data}, 错误: {str(e)}")
                    continue  # 静默忽略解析错误
            
            #logger.info(f"成功解析 {len(target_info_list)} 个目标")
            
            # 更新目标信息
            self.update_targets(target_info_list, data.get('time', ''))
            
            # 返回处理结果
            return {
                'success': True,
                'target_count': len(target_info_list),
                'timestamp': data.get('time', ''),
                'data_time': datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            }
            
        except json.JSONDecodeError as e:
            logger.error(f"JSON解析失败: {str(e)}, 原始数据: {message[:200]}...")
            return {'success': False, 'error': 'JSON解析失败'}
        except Exception as e:
            logger.error(f"处理融合数据异常: {str(e)}", exc_info=True)
            return {'success': False, 'error': str(e)}
    
    def export_data(self, filename: str):
        """导出数据"""
        self.data_storage.export_data(filename)

    # ------------------------------
    # 干扰机分配决策方法
    # ------------------------------

    def load_target_response_strategies(self) -> dict:
        """加载目标响应策略配置（从target_response_strategies.json）"""
        try:
            with open(TARGET_RESPONSE_STRATEGIES_FILE, 'r', encoding='utf-8') as f:
                return json.load(f)
        except Exception as e:
            logging.error(f"加载目标响应策略配置失败: {str(e)}")
            return {}
    
    def reload_target_response_strategies(self):
        """热更新目标响应策略配置（不需要重启程序）"""
        logger.info("开始重新加载目标响应策略配置...")
        # 重新加载会在下次调用 load_target_response_strategies() 时自动生效
        logger.info("✅ 目标响应策略配置已重新加载")

    def load_trigger_conditions(self) -> dict:
        """加载触发条件配置（从trigger_conditions.json），按 id 索引"""
        try:
            with open(TRIGGER_CONDITIONS_FILE, 'r', encoding='utf-8') as f:
                data = json.load(f)
            conditions = {}
            for cond in data.get("trigger_conditions", []):
                cond_id = cond.get("id")
                if cond_id:
                    conditions[cond_id] = cond
            return conditions
        except Exception as e:
            logging.error(f"加载触发条件配置失败: {str(e)}")
            return {}
    
    def get_jammer_requirements_from_encapsulations(self, encapsulation_names: List[str]) -> List[Tuple[str, str, str, dict]]:
        """根据封装配置名称列表获取干扰机需求
        
        参数:
            encapsulation_names: 封装配置名称列表，如 ["2.4G通讯干扰", "导航干扰"]
            
        返回:
            List[Tuple[str, str, str, dict]]: [(encapsulation_name, jammer_type, mode, params), ...]
        """
        results = []
        
        for name in encapsulation_names:
            config = self.load_encapsulation_config(name)
            if not config:
                logger.warning(f"⚠️ 无法加载封装配置: {name}")
                continue
            
            jammer_type = config.get('jammer_type', '')
            mode = config.get('mode', '')
            params = config.get('params', {})
            
            if jammer_type:
                results.append((name, jammer_type, mode, params))
                logger.info(f"   → 策略 '{name}' -> {jammer_type} 类型, 模式: {mode}")
        
        return results
    
    def determine_jammer_requirements(self, target_strategies: dict) -> list:
        """根据目标策略确定所有干扰机需求
        
        参数:
            target_strategies: 目标策略配置字典
            
        返回:
            list: [(jammer_type, jamming_mode, mode_params), ...] 干扰机需求列表
                  如果目标类型同时配置了radar和communication，会返回多个条目
        """
        mode_priority = ['suppress', 'deception', 'noise', 'barrage']  # 添加 'barrage' 到优先级列表
        
        results = []
        
        radar_strategies = target_strategies.get('radar', {})
        for mode in mode_priority:
            if mode in radar_strategies:
                results.append(('radar', mode, radar_strategies[mode]))
                break
        
        comm_strategies = target_strategies.get('communication', {})
        for mode in mode_priority:
            if mode in comm_strategies:
                results.append(('communication', mode, comm_strategies[mode]))
                break
        
        return results if results else []
    
    def get_active_jammer_by_type(self, jammer_type: str) -> Optional[JammerPosition]:
        """获取指定类型的激活干扰机
        
        参数:
            jammer_type: 干扰机类型 ("radar" 或 "communication")
            
        返回:
            JammerPosition: 激活的干扰机对象，如果没有找到返回None
        """
        with self.data_lock:
            for jammer in self.jammers.values():
                if jammer.jammer_type == jammer_type and jammer.is_active:
                    return jammer
            return None
    
    def calculate_jammer_pointing_angle(self, jammer: JammerPosition, 
                                        target_lon: float, target_lat: float, 
                                        target_alt: float) -> tuple:
        """计算干扰机指向目标的角度
        
        参数:
            jammer: 干扰机对象
            target_lon: 目标经度
            target_lat: 目标纬度
            target_alt: 目标高度
            
        返回:
            tuple: (azimuth, elevation) 方位角和仰俯角
        """
        azimuth, elevation = calculate_azimuth_elevation(
            jammer.longitude, jammer.latitude, jammer.altitude,
            target_lon, target_lat, target_alt
        )
        
        logging.info(f"🎯 干扰机 {jammer.jammer_id} 指向计算: "
                    f"方位角={azimuth:.2f}°, 仰俯角={elevation:.2f}°")
        
        return azimuth, elevation
    
    def apply_jammer_control(self, jammer: JammerPosition, target_azimuth: float, target_elevation: float, 
                            connection_manager=None) -> bool:
        """应用干扰机控制指令
        
        参数:
            jammer: 干扰机对象
            target_azimuth: 目标方位角
            target_elevation: 目标仰俯角
            connection_manager: 干扰机连接管理器（可选，用于雷达干扰机硬件控制）
            
        返回:
            bool: 控制是否成功
        """
        try:
            # 读取干扰机配置窗口中的默认方位角（安装时的机器朝向）
            # 使用 default_azimuth 和 default_elevation 而不是 azimuth 和 elevation
            # 这样控制指令的实时角度更新不会影响配置界面的显示
            jammer_azimuth = getattr(jammer, 'default_azimuth', 0.0)
            jammer_elevation = getattr(jammer, 'default_elevation', 0.0)
            
            # 计算最终转向角度：目标角度 + 机器默认方位角
            final_azimuth = target_azimuth + jammer_azimuth
            final_elevation = target_elevation + jammer_elevation
            
            # 规范化方位角到 0-360°
            final_azimuth = final_azimuth % 360
            
            # 限制仰俯角范围
            final_elevation = max(-90, min(90, final_elevation))
            
            # 记录日志
            logger.info(f"[转向] {jammer.jammer_id} 方位={final_azimuth:.1f}° 仰角={final_elevation:.1f}°")
            
            # 更新干扰机实时位置信息
            jammer.azimuth = final_azimuth
            jammer.elevation = final_elevation
            
            if jammer.jammer_type == "communication":
                controller = self.pan_tilt_controllers.get(jammer.jammer_id)
                if controller is None:
                    try:
                        from jammer_connection_manager import JammerConnectionManager
                        conn_mgr = JammerConnectionManager()
                        if conn_mgr.is_connected(jammer.jammer_id) and jammer.jammer_id in conn_mgr.pantilt_controllers:
                            controller = conn_mgr.pantilt_controllers[jammer.jammer_id]
                            self.pan_tilt_controllers[jammer.jammer_id] = controller
                    except Exception as _e:
                        logger.error(f"[转向] 获取兜底控制器失败: {_e}")

                if controller is not None:
                    pt_connected = getattr(controller, 'connected', False)
                    if not pt_connected:
                        logger.warning(f"[转向] {jammer.jammer_id} 转台未连接，尝试重连")
                        try:
                            controller.connect_all()
                            pt_connected = getattr(controller, 'connected', False)
                        except Exception as _e:
                            logger.error(f"[转向] 重连失败: {_e}")

                    reversed_elevation = 90 - final_elevation
                    if controller.set_angle(final_azimuth, reversed_elevation):
                        logger.info(f"[转向] {jammer.jammer_id} 成功 方位={final_azimuth:.1f}° 仰角={final_elevation:.1f}°")
                        return True
                    else:
                        logger.error(f"[转向] {jammer.jammer_id} 失败")
                        return False
                else:
                    logger.warning(f"[转向] {jammer.jammer_id} 无可用控制器")
                    return False
                    
            elif jammer.jammer_type == "radar":
                if connection_manager:
                    try:
                        from jammer_connection_manager import JammerConnectionManager
                        mgr = JammerConnectionManager()
                        # 若未连接或连接已断开，尝试重连一次
                        if not mgr.is_connected(jammer.jammer_id):
                            logger.info(f"[转向] {jammer.jammer_id} 未连接，尝试重连...")
                            mgr.connect_jammer(jammer.jammer_id)
                        radar_strategies = mgr.get_radar_strategies(jammer.jammer_id)
                        success, msg = radar_strategies.move_to_position(final_azimuth, final_elevation)
                        if not success and 'disconnect' in msg.lower():
                            # 底层连接断开，重置并重连
                            logger.warning(f"[转向] {jammer.jammer_id} 底层断开，重置连接重试")
                            mgr.connections[jammer.jammer_id] = False
                            if mgr.connect_jammer(jammer.jammer_id):
                                radar_strategies = mgr.get_radar_strategies(jammer.jammer_id)
                                success, msg = radar_strategies.move_to_position(final_azimuth, final_elevation)
                        if success:
                            logger.info(f"[转向] {jammer.jammer_id} 成功 方位={final_azimuth:.1f}° 仰角={final_elevation:.1f}°")
                            return True
                        else:
                            logger.error(f"[转向] {jammer.jammer_id} 失败: {msg}")
                            return False
                    except Exception as e:
                        logger.error(f"[转向] {jammer.jammer_id} 异常: {str(e)}")
                        return False
                else:
                    return True
            else:
                logger.error(f"[转向] 未知干扰机类型: {jammer.jammer_type}")
                return False
                
        except Exception as e:
            logger.error(f"应用干扰机控制失败: {str(e)}")
            return False
    
    def start_jammer_jamming_mode(self, jammer: JammerPosition, mode: str, mode_params: dict, connection_manager=None) -> bool:
        """启动干扰机干扰模式
        
        参数:
            jammer: 干扰机对象
            mode: 干扰模式 (suppress/deception/noise)
            mode_params: 模式参数（从jamming_strategies.json加载）
            connection_manager: 干扰机连接管理器（可选，用于雷达干扰机）
            
        返回:
            bool: 是否成功启动
        """
        try:
            jammer_type = jammer.jammer_type.lower()
            
            # 检查模式参数是否发生变化
            jammer_id = jammer.jammer_id
            old_mode = getattr(jammer, 'jamming_mode', None)
            old_params = getattr(jammer, 'mode_params', {})
            
            # 记录设置信息
            logger.info(f"[干扰] {jammer.jammer_id} 模式={mode}")
            
            # 判断是否需要重新设置模式（开关干扰每次都强制执行，不跳过）
            need_update_mode = True
            need_update_params = True
            
            if need_update_mode or need_update_params:
                if jammer_type == 'radar':
                    # 优先使用 _start_radar_jamming（读封装配置），将 mode 注入 mode_params
                    effective_params = dict(mode_params) if mode_params else {}
                    if '_mode' not in effective_params:
                        effective_params['_mode'] = mode
                    success = self._start_radar_jamming(jammer, effective_params)
                elif jammer_type == 'communication':
                    success = self._start_comm_jamming(jammer, mode_params, mode)
                else:
                    logger.warning(f"⚠️ 不支持的干扰机类型: {jammer_type}")
                    success = False
                
                if success:
                    jammer.jamming_mode = mode
                    jammer.mode_params = mode_params.copy()
                else:
                    logger.error(f"[干扰] {jammer.jammer_id} 模式={mode} 启动失败")
                
                return success
            else:
                # 模式参数未变化，跳过设置
                logger.info(f"⏭️ 干扰机 {jammer.jammer_id} 模式参数未变化，跳过设置 (mode={mode})")
                return True
                
        except Exception as e:
            logger.error(f"启动干扰模式失败: {str(e)}")
            return False
    
    def _control_radar_jammer(self, jammer: JammerPosition, mode: str, mode_params: dict, connection_manager=None) -> bool:
        """控制雷达干扰机
        
        参数:
            jammer: 干扰机对象
            mode: 干扰模式
            mode_params: 模式参数
            connection_manager: 连接管理器
        """
        try:
            if not connection_manager:
                logger.warning(f"雷达干扰机控制需要connection_manager")
                return False
            
            # 获取RadarStrategies实例
            radar_strategies = connection_manager.get_radar_strategies(jammer.jammer_id)
            if not radar_strategies:
                logger.error(f"无法获取干扰机 {jammer.jammer_id} 的雷达策略实例")
                return False
            
            if mode == 'suppress':
                # 压制干扰 - 使用遮盖式干扰 (start_blanket_jamming)
                rf_atten = float(mode_params.get('rf_atten', 0))
                center_freq = float(mode_params.get('center_freq', 3e9))
                signal_file = mode_params.get('signal_file', 'SCD/signalCache.siqd')
                
                logger.info(f"启动雷达压制干扰: freq={center_freq/1e9:.2f}GHz, atten={rf_atten}dB")
                params = {
                    'rf_atten': str(rf_atten),
                    'center_freq': str(center_freq),
                    'signal_file': signal_file
                }
                return radar_strategies.start_blanket_jamming(params)
                
            elif mode.startswith('deception'):
                # 欺骗干扰 - 使用 start_deception_jamming
                # 获取所有必要的参数
                cf_mhz = float(mode_params.get("cf", mode_params.get("center_freq", 3000)))
                bandwidth_mhz = float(mode_params.get("bandwidth", mode_params.get("fre_span", 10)))
                emit_atten = str(mode_params.get("emit_atten", mode_params.get("rf_atten", "10")))
                jamming_type = str(mode_params.get("jamming_type", "5"))
                
                # 获取切片相关参数
                slice_length = int(mode_params.get("slice_length", 100))
                receive_delay = int(mode_params.get("receive_delay", 10))
                emit_delay = int(mode_params.get("emit_delay", 5))
                slice_interval = int(mode_params.get("slice_interval", 10))
                
                # 获取复制相关参数
                repeated_times = int(mode_params.get("repeated_times", 4))
                
                # 获取距离速度相关参数
                start_drag_distance = float(mode_params.get("start_drag_distance", 10e3))
                stop_drag_distance = float(mode_params.get("stop_drag_distance", 30e3))
                start_ddsp_freq = float(mode_params.get("start_ddsp_freq", 10e3))
                stop_ddsp_freq = float(mode_params.get("stop_ddsp_freq", 30e3))
                start_hold_time = int(mode_params.get("start_hold_time", 5000))
                stop_hold_time = int(mode_params.get("stop_hold_time", 5000))
                drag_time = float(mode_params.get("drag_time", 100e3))
                
                # 获取自定义干扰相关参数
                jamming_frequency1 = int(mode_params.get("jamming_frequency1", 0))
                jamming_frequency2 = int(mode_params.get("jamming_frequency2", 0))
                
                # 获取全部相关参数
                digital_gain = int(mode_params.get("digital_gain", 0))
                digital_gain_method = int(mode_params.get("digital_gain_method", 0))
                
                # 获取触发和参考电平参数
                trigger_condition = str(mode_params.get("trigger_condition", "-40"))
                ref_level = str(mode_params.get("ref_level", "-9"))
                
                # 转换为Hz
                cf_hz = cf_mhz * 1e6
                bandwidth_hz = bandwidth_mhz * 1e6
                
                logger.info(f"启动雷达欺骗干扰: freq={cf_mhz}MHz, 带宽={bandwidth_mhz}MHz, 类型={jamming_type}")
                
                # 调用 start_deception_jamming 方法
                success, message = radar_strategies.start_deception_jamming(
                    cf=cf_hz,
                    bandwidth=bandwidth_hz,
                    emit_atten=emit_atten,
                    jamming_type=jamming_type,
                    # 切片相关参数
                    slice_length=slice_length,
                    receive_delay=receive_delay,
                    emit_delay=emit_delay,
                    slice_interval=slice_interval,
                    # 复制相关参数
                    repeated_times=repeated_times,
                    # 距离速度相关参数
                    start_drag_distance=start_drag_distance,
                    stop_drag_distance=stop_drag_distance,
                    start_ddsp_freq=start_ddsp_freq,
                    stop_ddsp_freq=stop_ddsp_freq,
                    start_hold_time=start_hold_time,
                    stop_hold_time=stop_hold_time,
                    drag_time=drag_time,
                    # 自定义干扰相关参数
                    jamming_frequency1=jamming_frequency1,
                    jamming_frequency2=jamming_frequency2,
                    # 全部相关参数
                    digital_gain=digital_gain,
                    digital_gain_method=digital_gain_method,
                    # 触发和参考电平参数
                    trigger_condition=trigger_condition,
                    ref_level=ref_level
                )
                
                return success
                
            elif mode == 'noise':
                # 噪声干扰 - 使用 generator_jamming_signal
                fs = float(mode_params.get('fs', 245.76e6))
                cf = float(mode_params.get('cf', 3e9))
                snr = float(mode_params.get('snr', 10))
                fre_span = float(mode_params.get('fre_span', 10e6))
                acquisition_bw = float(mode_params.get('acquisition_bw', 200e6))
                
                logger.info(f"启动雷达噪声干扰: freq={cf/1e9:.2f}GHz, snr={snr}dB")
                
                params = {
                    'fs': fs,
                    'acquisition_bw': acquisition_bw,
                    'cf': cf,
                    'snr': snr,
                    'fre_span': fre_span
                }
                
                return radar_strategies.generator_jamming_signal(params)
                
            else:
                logger.warning(f"不支持的雷达干扰模式: {mode}")
                return False
                
        except Exception as e:
            logger.error(f"雷达干扰机控制失败: {str(e)}")
            return False
    
    def _control_communication_jammer(self, jammer: JammerPosition, mode: str, mode_params: dict) -> bool:
        """控制通信干扰机
        
        参数:
            jammer: 干扰机对象
            mode: 干扰模式
            mode_params: 模式参数
        """
        try:
            from comm_nav_ctl.tongdao_api import SuppressionController, ModulationType
            
            controller = SuppressionController()
            
            # 解析通用参数
            center_freq = float(mode_params.get('center_freq', 3e9))
            rf_atten = float(mode_params.get('rf_atten', 0))
            channel = 1  # 默认使用通道1
            
            if mode == 'suppress':
                # 压制干扰 - 瞄准干扰模式
                power_db = rf_atten
                
                logger.info(f"启动通信压制干扰: freq={center_freq/1e9:.2f}GHz, power={power_db}dB")
                
                frame = controller.build_aiming_interference(
                    channel=channel,
                    center_freq_hz=center_freq,
                    power_db=power_db,
                    modulation=ModulationType.CARRIER,
                    amp_channel=1,
                    external_atten_db=0.0,
                    freq_points=1,
                    symbol_rate=0.0,
                    freq_deviation=0.0,
                    chip_rate=0.0
                )
                
                # 发送协议帧
                return self._send_tongdao_command(jammer, frame)
                
            elif mode == 'noise':
                # 噪声干扰 - 阻塞干扰模式
                fs = float(mode_params.get('fs', 245.76e6))
                snr = float(mode_params.get('snr', 10))
                fre_span = float(mode_params.get('fre_span', 10e6))
                
                # 阻塞干扰参数
                bandwidth_hz = fre_span  # 使用频率跨度作为带宽
                comb_spacing_hz = fre_span / 10  # 梳状谱间隔
                num_bands = 5  # 频段数量
                power_db = rf_atten + snr  # 基础衰减加上信噪比
                
                logger.info(f"启动通信噪声干扰: freq={center_freq/1e9:.2f}GHz, bw={bandwidth_hz/1e6:.1f}MHz")
                
                frame = controller.build_blocking_interference(
                    channel=channel,
                    center_freq_hz=center_freq,
                    bandwidth_hz=bandwidth_hz,
                    comb_spacing_hz=comb_spacing_hz,
                    power_db=power_db,
                    modulation=ModulationType.NOISE_FM,
                    amp_channel=1,
                    external_atten_db=0.0,
                    num_bands=num_bands,
                    symbol_rate=bandwidth_hz,
                    freq_deviation=0.0,
                    chip_rate=0.0
                )
                
                return self._send_tongdao_command(jammer, frame)
                
            elif mode == 'deception':
                # 欺骗干扰 - 使用窄带干扰配合参数配置
                slice_length = int(mode_params.get('slice_length', 100))
                repeated_times = int(mode_params.get('repeated_times', 4))
                
                # 欺骗干扰使用自定义参数构建
                power_db = rf_atten
                
                logger.info(f"启动通信欺骗干扰: freq={center_freq/1e9:.2f}GHz, slice={slice_length}")
                
                # 对于欺骗模式，使用带特定调制的干扰
                frame = controller.build_aiming_interference(
                    channel=channel,
                    center_freq_hz=center_freq,
                    power_db=power_db,
                    modulation=ModulationType.NOISE_FM,
                    amp_channel=1,
                    external_atten_db=0.0,
                    freq_points=1,
                    symbol_rate=1e6,  # 调制带宽
                    freq_deviation=100e3,  # 频偏
                    chip_rate=0.0
                )
                
                return self._send_tongdao_command(jammer, frame)
                
            elif mode == 'barrage':
                # 阻塞干扰 - 宽带阻塞干扰模式
                bandwidth_hz = float(mode_params.get('bandwidth_hz', 125e6))
                power_db = rf_atten + float(mode_params.get('power_db', 10.0))
                
                logger.info(f"启动通信阻塞干扰: freq={center_freq/1e9:.2f}GHz, bw={bandwidth_hz/1e6:.1f}MHz")
                
                frame = controller.build_blocking_interference(
                    channel=channel,
                    center_freq_hz=center_freq,
                    bandwidth_hz=bandwidth_hz,
                    comb_spacing_hz=bandwidth_hz / 10,
                    power_db=power_db,
                    modulation=ModulationType.NOISE_FM,
                    amp_channel=1,
                    external_atten_db=0.0,
                    num_bands=5,
                    symbol_rate=bandwidth_hz,
                    freq_deviation=0.0,
                    chip_rate=0.0
                )
                
                return self._send_tongdao_command(jammer, frame)
                
            else:
                logger.warning(f"不支持的通信干扰模式: {mode}")
                return False
                
        except ImportError as e:
            logger.error(f"导入通导干扰API失败: {str(e)}")
            return False
        except Exception as e:
            logger.error(f"通信干扰机控制失败: {str(e)}")
            return False
    
    def _send_tongdao_command(self, jammer: JammerPosition, frame: bytes) -> bool:
        """发送通导干扰机命令
        
        参数:
            jammer: 干扰机对象
            frame: 协议帧数据
            
        返回:
            bool: 是否发送成功
        """
        try:
            import socket
            
            # 使用压制干扰的IP和端口
            host = jammer.suppression_ip
            port = jammer.suppression_port
            
            logger.debug(f"发送通导干扰命令到 {host}:{port}, 数据长度: {len(frame)} 字节")
            
            # 创建UDP socket发送数据
            sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            sock.settimeout(2.0)
            
            try:
                sock.sendto(frame, (host, port))
                logger.info(f"✅ 通导干扰命令发送成功")
                return True
            except Exception as e:
                logger.error(f"通导干扰命令发送失败: {str(e)}")
                return False
            finally:
                sock.close()
                
        except Exception as e:
            logger.error(f"发送通导命令异常: {str(e)}")
            return False
    
    def calculate_distance_to_target(self, jammer: JammerPosition, 
                                       target_lon: float, target_lat: float, 
                                       target_alt: float) -> float:
        """计算干扰机到目标的距离（米）
        
        参数:
            jammer: 干扰机对象
            target_lon: 目标经度
            target_lat: 目标纬度
            target_alt: 目标高度
            
        返回:
            float: 距离（米）
        """
        try:
            lon1, lat1, alt1 = math.radians(jammer.longitude), math.radians(jammer.latitude), jammer.altitude
            lon2, lat2, alt2 = math.radians(target_lon), math.radians(target_lat), target_alt
            
            dlat = lat2 - lat1
            dlon = lon2 - lon1
            
            a = math.sin(dlat/2)**2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlon/2)**2
            c = 2 * math.atan2(math.sqrt(a), math.sqrt(1-a))
            
            horizontal_distance = EARTH_RADIUS * c
            
            vertical_distance = target_alt - alt1
            total_distance = math.sqrt(horizontal_distance**2 + vertical_distance**2)
            
            return total_distance
        except Exception as e:
            logger.error(f"计算距离失败: {str(e)}")
            return float('inf')
    
    def get_active_jammers_by_type(self, jammer_type: str) -> List[JammerPosition]:
        """获取指定类型的所有激活干扰机，按距离排序"""
        with self.data_lock:
            return [j for j in self.jammers.values() if j.jammer_type == jammer_type and j.is_active]

    def _extract_target_rf_hz(self, target: dict) -> Optional[float]:
        """从目标数据提取载频（Hz）。支持 rf_hz / rf_ghz / rf。"""
        rf_hz = safe_float(target.get("rf_hz"), 0.0)
        if rf_hz > 0:
            return rf_hz

        rf_ghz = safe_float(target.get("rf_ghz"), 0.0)
        if rf_ghz > 0:
            return rf_ghz * 1e9

        rf = safe_float(target.get("rf"), 0.0)
        if rf <= 0:
            return None
        # 经验规则：小于1e6通常不是Hz，按GHz处理
        return rf * 1e9 if rf < 1e6 else rf

    def _extract_strategy_center_freq_hz(self, config: dict) -> Optional[float]:
        """从封装参数提取中心频率（Hz），用于与目标频率匹配。"""
        params = (config or {}).get("params", {}) or {}
        if not isinstance(params, dict):
            return None

        # 优先中心频率Hz
        v = safe_float(params.get("center_freq_hz"), 0.0)
        if v > 0:
            return v

        # 通信/雷达可能使用 center_freq 或 cf（通常MHz）
        center_freq = safe_float(params.get("center_freq"), 0.0)
        if center_freq > 0:
            return center_freq * 1e6 if center_freq < 1e6 else center_freq

        cf = safe_float(params.get("cf"), 0.0)
        if cf > 0:
            return cf * 1e6 if cf < 1e6 else cf

        return None

    def auto_control_jammer_by_target(self, target: dict, connection_manager=None, mqtt_client=None, assignment_mode: str = "closest") -> bool:
        """根据目标类型自动控制干扰机
        
        从 target_response_strategies.json 读取该目标类型的策略列表，
        每条策略按 jammer_type 找到对应激活的干扰机执行干扰。
        
        参数:
            assignment_mode: "closest"=一对一（只用最近的1个干扰机），"all"=全覆盖（所有满足条件的干扰机）
        """
        try:
            target_type = target.get('type', '')
            location = target.get('location', [0.0, 0.0, 0.0])
            target_lon = float(location[0]) if len(location) > 0 else 0.0
            target_lat = float(location[1]) if len(location) > 1 else 0.0
            target_alt = float(location[2]) if len(location) > 2 else 0.0

            if not target_type or target_type == '未知':
                return False

            target_response_config = self.load_target_response_strategies()
            if not target_response_config:
                return False

            strategies = target_response_config.get(target_type, [])
            if not strategies:
                strategies = target_response_config.get('其它', [])
            if not strategies:
                logger.warning(f"未找到目标类型 '{target_type}' 的响应策略")
                return False

            # 如果目标带有载频信息，按“策略中心频率与目标载频差值最小”优先
            target_rf_hz = self._extract_target_rf_hz(target)
            if target_rf_hz:
                def _freq_score(s):
                    cfg = self.load_encapsulation_config(s.get('name', '')) or {}
                    strat_cf = self._extract_strategy_center_freq_hz(cfg)
                    return abs(strat_cf - target_rf_hz) if strat_cf else float('inf')

                strategies = sorted(strategies, key=_freq_score)
                best_name = strategies[0].get('name', '') if strategies else ''
                logger.info(f"[7a] 目标频率={target_rf_hz/1e9:.3f}GHz，优先策略='{best_name}'")

            logger.info(f"[7a] 目标={target_type}(ID:{target.get('id','?')}) 匹配 {len(strategies)} 个策略")

            all_success = True

            for strat in strategies:
                encapsulation_name = strat.get('name', '')
                required_type = strat.get('jammer_type', '')

                config = self.load_encapsulation_config(encapsulation_name)
                if not config:
                    logger.warning(f"[7a] 无封装配置: {encapsulation_name}")
                    all_success = False
                    continue

                jamming_mode = config.get('mode', '')
                mode_params = dict(config.get('params', {}))
                mode_params['_mode'] = jamming_mode

                candidates = self.get_active_jammers_by_type(required_type)
                if not candidates:
                    logger.warning(f"[7a] 无可用{required_type}干扰机 策略={encapsulation_name}")
                    all_success = False
                    continue

                if assignment_mode == "all":
                    # 全覆盖：所有满足类型的激活干扰机都执行该策略
                    selected_jammers = candidates
                    logger.info(f"[7a] 全覆盖模式: {[j.jammer_id for j in selected_jammers]} <- 策略'{encapsulation_name}'")
                else:
                    # 一对一：只用距离目标最近的1个干扰机
                    best_jammer = min(
                        candidates,
                        key=lambda j: self.calculate_distance_to_target(j, target_lon, target_lat, target_alt)
                    )
                    selected_jammers = [best_jammer]
                    logger.info(f"[7a] 最近模式: {best_jammer.jammer_id} <- 策略'{encapsulation_name}' 模式={jamming_mode}")

                for best_jammer in selected_jammers:
                    strategy_success = self.execute_single_strategy(
                        jammer=best_jammer,
                        strategy_name=encapsulation_name,
                        jamming_mode=jamming_mode,
                        mode_params=mode_params,
                        target_lon=target_lon,
                        target_lat=target_lat,
                        target_alt=target_alt,
                        connection_manager=connection_manager,
                        mqtt_client=mqtt_client
                    )
                    if not strategy_success:
                        all_success = False

            return all_success

        except Exception as e:
            logger.error(f"自动控制干扰机失败: {str(e)}")
            return False

    def execute_single_strategy(self, jammer: JammerPosition, strategy_name: str,
                                 jamming_mode: str, mode_params: dict,
                                 target_lon: float, target_lat: float, target_alt: float,
                                 connection_manager=None, mqtt_client=None) -> bool:
        """执行单个策略
        
        参数:
            jammer: 干扰机对象
            strategy_name: 策略名称
            jamming_mode: 干扰模式
            mode_params: 模式参数
            target_lon: 目标经度
            target_lat: 目标纬度
            target_alt: 目标高度
            connection_manager: 连接管理器
            mqtt_client: MQTT客户端
            
        返回:
            bool: 是否成功
        """
        try:
            azimuth, elevation = self.calculate_jammer_pointing_angle(
                jammer, target_lon, target_lat, target_alt
            )
            mode_success = self.start_jammer_jamming_mode(jammer, jamming_mode, mode_params, connection_manager)
            logger.info(f"[7a] {jammer.jammer_id} 策略'{strategy_name}' 模式={jamming_mode} {'成功' if mode_success else '失败'}")
            
            if mqtt_client:
                try:
                    topic = f"jammer_control/{jammer.jammer_id}"
                    payload = json.dumps({'action': 'start_jamming', 'mode': jamming_mode, 'params': mode_params}, ensure_ascii=False)
                    mqtt_client.publish(topic, payload)
                except Exception as e:
                    logger.error(f"[7a] MQTT发送异常: {str(e)}")

                # 可视化专用消息（不影响控制链路）
                try:
                    from viz_mqtt_publisher import VizMqttPublisher
                    viz = VizMqttPublisher(mqtt_client)
                    viz.publish_jamming_params_event(
                        jammer_id=jammer.jammer_id,
                        jammer_type=jammer.jammer_type,
                        mode=jamming_mode,
                        params=mode_params,
                        strategy_name=strategy_name,
                        target_location={"lon": target_lon, "lat": target_lat, "alt": target_alt},
                        success=mode_success,
                        source="strategy_engine"
                    )
                except Exception:
                    pass
            
            success = mode_success
            return success
            
        except Exception as e:
            logger.error(f"[7a] 执行策略 {strategy_name} 失败: {str(e)}")
            return False

    def evaluate_success_rate_and_point_jammers(
        self,
        target: dict,
        connection_manager=None,
        mqtt_client=None,
        assignment_mode: str = "closest"
    ) -> bool:
        """
        使用 response_strategies/trigger_conditions 中的条件，
        结合当前激活干扰机与目标位置，判断哪些干扰机需要瞄准该目标并执行转动。

        这里只控制转向（调用 apply_jammer_control），不开启/关闭干扰模式。
        
        参数:
            assignment_mode: "closest"=一对一（只用最近的1个），"all"=所有满足条件的干扰机
        """
        try:
            target_type = target.get("type", "")
            location = target.get("location", [0.0, 0.0, 0.0])
            target_lon = float(location[0]) if len(location) > 0 else 0.0
            target_lat = float(location[1]) if len(location) > 1 else 0.0
            target_alt = float(location[2]) if len(location) > 2 else 0.0

            if not target_type:
                return False

            # 加载目标响应策略和触发条件定义
            response_strategies = self.load_target_response_strategies()
            trigger_conditions = self.load_trigger_conditions()

            strategies = response_strategies.get(target_type, [])
            if not strategies:
                return False

            success = False

            # 延迟导入各条件计算器
            try:
                from strategy_encapsulations.条件.succ_rate_condition import (
                    SuccessRateParams,
                    SuccessRateConditionCalculator,
                )
                from strategy_encapsulations.条件.distance import (
                    DistanceParams,
                    DistanceCalculator,
                )
                from strategy_encapsulations.条件.signal_strength import (
                    SignalParams,
                    SignalStrengthCalculator,
                )
                from strategy_encapsulations.条件.threat_level import (
                    ThreatParams,
                    ThreatLevelCalculator,
                )
            except Exception as e:
                logger.error(f"导入条件计算模块失败: {str(e)}")
                return False

            for strat in strategies:
                condition_id = strat.get("condition")
                if condition_id not in ("success_rate", "default", "distance", "signal_strength", "threat_level"):
                    continue

                # 直接使用响应策略中声明的干扰机类型（优先），兼容旧数据则回退到封装配置反查
                encapsulation_name = strat.get("name")
                jammer_type_required = strat.get("jammer_type")
                if not jammer_type_required and encapsulation_name:
                    encapsulation_config = self.load_encapsulation_config(encapsulation_name)
                    if encapsulation_config:
                        jammer_type_required = encapsulation_config.get("jammer_type")

                if not jammer_type_required:
                    logger.warning(
                        f"策略 '{encapsulation_name}' 未声明 jammer_type，跳过该策略"
                    )
                    continue

                # 只选择与该策略期望类型匹配、且已激活的干扰机
                with self.data_lock:
                    active_jammers = [
                        j for j in self.jammers.values()
                        if j.is_active and j.jammer_type == jammer_type_required
                    ]

                if not active_jammers:
                    continue

                # 根据 assignment_mode 选取实际执行的干扰机列表
                if assignment_mode == "all":
                    exec_jammers = active_jammers
                else:
                    # closest：选距离目标最近的1个
                    exec_jammers = [min(
                        active_jammers,
                        key=lambda j: self.calculate_distance_to_target(j, target_lon, target_lat, target_alt)
                    )]

                # default 条件：无条件触发转向
                if condition_id == "default":
                    for jammer in exec_jammers:
                        distance = self.calculate_distance_to_target(jammer, target_lon, target_lat, target_alt)
                        azimuth, elevation = self.calculate_jammer_pointing_angle(
                            jammer, target_lon, target_lat, target_alt
                        )
                        logger.info(
                            f"default 条件评估: 目标类型={target_type}, 干扰机={jammer.jammer_id}, "
                            f"距离={distance:.1f}m, 无条件触发=True"
                        )
                        if self.apply_jammer_control(jammer, azimuth, elevation, connection_manager):
                            success = True
                            if mqtt_client:
                                try:
                                    from viz_mqtt_publisher import VizMqttPublisher
                                    viz = VizMqttPublisher(mqtt_client)
                                    viz.publish_steering_event(
                                        jammer_id=jammer.jammer_id,
                                        azimuth=float(getattr(jammer, "azimuth", azimuth)),
                                        elevation=float(getattr(jammer, "elevation", elevation)),
                                        target_id=target.get("id"),
                                        target_location={"lon": target_lon, "lat": target_lat, "alt": target_alt},
                                        source="default_pointing",
                                        success=True,
                                    )
                                except Exception:
                                    pass
                    continue

                # distance 条件
                if condition_id == "distance":
                    for jammer in exec_jammers:
                        distance = self.calculate_distance_to_target(jammer, target_lon, target_lat, target_alt)
                        distance_km = distance / 1000.0
                        try:
                            min_dist = float(strat.get("trigger_value1", 1.0))
                            max_dist = float(strat.get("trigger_value2", 50.0))
                        except Exception:
                            min_dist, max_dist = 1.0, 50.0
                        dist_params = DistanceParams(
                            min_distance=min_dist,
                            max_distance=max_dist,
                            use_hysteresis=False,
                            use_smoothing=False,
                        )
                        dist_calc = DistanceCalculator(distance_params=dist_params)
                        result = dist_calc.check_trigger_condition(distance_km)
                        logger.info(
                            f"distance 条件评估: 目标类型={target_type}, 干扰机={jammer.jammer_id}, "
                            f"距离={distance:.1f}m ({distance_km:.2f}km), "
                            f"阈值=[{min_dist:.1f}, {max_dist:.1f}]km, 触发={result.meets_condition}"
                        )
                        if result.meets_condition:
                            azimuth, elevation = self.calculate_jammer_pointing_angle(
                                jammer, target_lon, target_lat, target_alt
                            )
                            if self.apply_jammer_control(jammer, azimuth, elevation, connection_manager):
                                success = True
                                if mqtt_client:
                                    try:
                                        from viz_mqtt_publisher import VizMqttPublisher
                                        viz = VizMqttPublisher(mqtt_client)
                                        viz.publish_steering_event(
                                            jammer_id=jammer.jammer_id,
                                            azimuth=float(getattr(jammer, "azimuth", azimuth)),
                                            elevation=float(getattr(jammer, "elevation", elevation)),
                                            target_id=target.get("id"),
                                            target_location={"lon": target_lon, "lat": target_lat, "alt": target_alt},
                                            source="distance_pointing",
                                            success=True,
                                            extra={"distance_m": distance, "distance_km": distance_km},
                                        )
                                    except Exception:
                                        pass
                    continue

                # signal_strength 条件
                if condition_id == "signal_strength":
                    # MQTT 融合数据中暂无 signal_strength 字段，使用 target 的 features 或默认值
                    raw_signal = target.get("signal_strength", target.get("features", None))
                    try:
                        signal_dbm = float(raw_signal) if raw_signal is not None else -60.0
                    except (TypeError, ValueError):
                        signal_dbm = -60.0
                    try:
                        min_sig = float(strat.get("trigger_value1", -80.0))
                        max_sig = float(strat.get("trigger_value2", -30.0))
                    except Exception:
                        min_sig, max_sig = -80.0, -30.0
                    sig_params = SignalParams(
                        min_signal_strength=min_sig,
                        max_signal_strength=max_sig,
                        use_hysteresis=False,
                        use_smoothing=False,
                    )
                    sig_calc = SignalStrengthCalculator(signal_params=sig_params)
                    result = sig_calc.check_trigger_condition(signal_dbm)
                    logger.info(
                        f"signal_strength 条件评估: 目标类型={target_type}, "
                        f"信号强度={signal_dbm:.1f}dBm, "
                        f"阈值=[{min_sig:.1f}, {max_sig:.1f}]dBm, 触发={result.meets_condition}"
                    )
                    if result.meets_condition:
                        for jammer in exec_jammers:
                            azimuth, elevation = self.calculate_jammer_pointing_angle(
                                jammer, target_lon, target_lat, target_alt
                            )
                            if self.apply_jammer_control(jammer, azimuth, elevation, connection_manager):
                                success = True
                                if mqtt_client:
                                    try:
                                        from viz_mqtt_publisher import VizMqttPublisher
                                        viz = VizMqttPublisher(mqtt_client)
                                        viz.publish_steering_event(
                                            jammer_id=jammer.jammer_id,
                                            azimuth=float(getattr(jammer, "azimuth", azimuth)),
                                            elevation=float(getattr(jammer, "elevation", elevation)),
                                            target_id=target.get("id"),
                                            target_location={"lon": target_lon, "lat": target_lat, "alt": target_alt},
                                            source="signal_strength_pointing",
                                            success=True,
                                            extra={"signal_dbm": signal_dbm, "min_sig": min_sig, "max_sig": max_sig},
                                        )
                                    except Exception:
                                        pass
                    continue

                # threat_level 条件
                if condition_id == "threat_level":
                    threat_value = float(target.get("threat_value", 0.0))
                    try:
                        min_threat = float(strat.get("trigger_value1", 0.5))
                        max_threat = float(strat.get("trigger_value2", 1.0))
                    except Exception:
                        min_threat, max_threat = 0.5, 1.0
                    threat_params = ThreatParams(
                        min_threat_level=min_threat,
                        max_threat_level=max_threat,
                        dynamic_threshold=False,
                    )
                    threat_calc = ThreatLevelCalculator(threat_params=threat_params)
                    result = threat_calc.check_trigger_condition(threat_value)
                    logger.info(
                        f"threat_level 条件评估: 目标类型={target_type}, "
                        f"威胁值={threat_value:.2f}, "
                        f"阈值=[{min_threat:.2f}, {max_threat:.2f}], 触发={result.meets_condition}"
                    )
                    if result.meets_condition:
                        for jammer in exec_jammers:
                            azimuth, elevation = self.calculate_jammer_pointing_angle(
                                jammer, target_lon, target_lat, target_alt
                            )
                            if self.apply_jammer_control(jammer, azimuth, elevation, connection_manager):
                                success = True
                                if mqtt_client:
                                    try:
                                        from viz_mqtt_publisher import VizMqttPublisher
                                        viz = VizMqttPublisher(mqtt_client)
                                        viz.publish_steering_event(
                                            jammer_id=jammer.jammer_id,
                                            azimuth=float(getattr(jammer, "azimuth", azimuth)),
                                            elevation=float(getattr(jammer, "elevation", elevation)),
                                            target_id=target.get("id"),
                                            target_location={"lon": target_lon, "lat": target_lat, "alt": target_alt},
                                            source="threat_level_pointing",
                                            success=True,
                                            extra={"threat_value": threat_value, "min_threat": min_threat, "max_threat": max_threat},
                                        )
                                    except Exception:
                                        pass
                    continue

                # success_rate 条件
                # 获取 success_rate 条件的默认参数描述
                success_rate_def = trigger_conditions.get("success_rate", {})

                # 从策略触发值与触发条件定义中获取阈值
                try:
                    min_rate = float(strat.get("trigger_value1",
                                               success_rate_def.get("parameters", [{}])[0].get("default_value", 50.0)))
                    max_rate = float(strat.get("trigger_value2",
                                               success_rate_def.get("parameters", [{}, {}])[1].get("default_value", 100.0)))
                except Exception:
                    min_rate, max_rate = 50.0, 100.0

                params = SuccessRateParams(
                    min_success_rate=min_rate,
                    max_success_rate=max_rate,
                    hysteresis=0.0,
                    smoothing_factor=0.0,
                    use_hysteresis=False,
                    use_smoothing=False,
                )
                calculator = SuccessRateConditionCalculator(success_rate_params=params)

                for jammer in exec_jammers:
                    # 计算与目标的距离，并据此构造一个“成功率”估计值
                    distance = self.calculate_distance_to_target(jammer, target_lon, target_lat, target_alt)
                    # 距离越近成功率越高，这里按 2%/km 线性衰减做一个简单模型
                    estimated_rate = max(0.0, 100.0 - (distance / 1000.0) * 2.0)

                    result = calculator.check_trigger_condition(estimated_rate)
                    logger.info(
                        f"success_rate 条件评估: 目标类型={target_type}, 干扰机={jammer.jammer_id}, "
                        f"距离={distance:.1f}m, 估计成功率={estimated_rate:.1f}%, "
                        f"阈值=[{min_rate:.1f}, {max_rate:.1f}], 触发={result.meets_condition}"
                    )

                    if not result.meets_condition:
                        continue

                    # 触发条件满足，计算并执行转向
                    azimuth, elevation = self.calculate_jammer_pointing_angle(
                        jammer, target_lon, target_lat, target_alt
                    )
                    if self.apply_jammer_control(jammer, azimuth, elevation, connection_manager):
                        success = True
                        if mqtt_client:
                            try:
                                from viz_mqtt_publisher import VizMqttPublisher
                                viz = VizMqttPublisher(mqtt_client)
                                viz.publish_steering_event(
                                    jammer_id=jammer.jammer_id,
                                    azimuth=float(getattr(jammer, "azimuth", azimuth)),
                                    elevation=float(getattr(jammer, "elevation", elevation)),
                                    target_id=target.get("id"),
                                    target_location={"lon": target_lon, "lat": target_lat, "alt": target_alt},
                                    source="success_rate_pointing",
                                    success=True,
                                    extra={"distance_m": distance, "estimated_rate": estimated_rate, "min_rate": min_rate, "max_rate": max_rate},
                                )
                            except Exception:
                                pass

            return success

        except Exception as e:
            logger.error(f"基于成功率条件控制干扰机转向失败: {str(e)}")
            return False


# ============================================================
# 策略测试代码
# ============================================================

def test_strategy_engine():
    """测试策略引擎功能"""
    print("=" * 70)
    print("策略引擎功能测试")
    print("=" * 70)
    
    # 创建策略引擎实例
    engine = StrategyEngine()
    
    # 1. 显示所有干扰机配置
    print("\n[1] 干扰机配置信息:")
    print("-" * 70)
    all_jammers = engine.get_all_jammers()
    for jammer in all_jammers:
        print(f"  {jammer.jammer_id}:")
        print(f"    类型: {jammer.jammer_type}")
        print(f"    位置: 经度={jammer.longitude:.6f}°, 纬度={jammer.latitude:.6f}°, 高度={jammer.altitude}m")
        print(f"    IP: {jammer.ip}")
        print(f"    压制干扰: {jammer.suppression_ip}:{jammer.suppression_port}")
        print(f"    功放: {jammer.amplifier_ip}:{jammer.amplifier_port}")
    
    # 2. 创建测试目标
    print("\n[2] 创建测试目标:")
    print("-" * 70)
    
    # 创建一些模拟目标
    test_targets = [
        # 战斗机目标（在radar_1附近）
        TargetInfo(
            target_class=1,  # 战斗机
            speed=[100, 50, 0],  # 速度向量
            location=Point(
                point_id=1,
                time_stamp="20251225120000",
                longitude=113.89550,  # 在radar_1附近
                latitude=22.22330,
                altitude=3000
            ),
            threat=8  # 高威胁
        ),
        # 巡航导弹目标（在radar_2附近）
        TargetInfo(
            target_class=2,  # 巡航导弹
            speed=[150, 80, -10],
            location=Point(
                point_id=2,
                time_stamp="20251225120001",
                longitude=113.90100,  # 在radar_2附近
                latitude=22.22600,
                altitude=500
            ),
            threat=9  # 极高威胁
        ),
        # 无人机目标（适合communication干扰）
        TargetInfo(
            target_class=3,  # 无人机
            speed=[20, 15, 0],
            location=Point(
                point_id=3,
                time_stamp="20251225120002",
                longitude=113.89000,  # 在comm_1附近
                latitude=28.35250,
                altitude=200
            ),
            threat=5  # 中等威胁
        ),
        # 另一架战斗机（在comm_2附近）
        TargetInfo(
            target_class=1,  # 战斗机
            speed=[120, 60, 5],
            location=Point(
                point_id=4,
                time_stamp="20251225120003",
                longitude=113.89100,  # 在comm_2附近
                latitude=22.22600,
                altitude=4000
            ),
            threat=7
        ),
    ]
    
    for i, target in enumerate(test_targets):
        print(f"  目标 {i+1}:")
        print(f"    类型: 战斗机(1)/巡航导弹(2)/无人机(3)/军舰(4) = {target.target_class}")
        print(f"    速度: {target.speed} m/s")
        print(f"    位置: 经度={target.location.longitude:.6f}°, 纬度={target.location.latitude:.6f}°, 高度={target.location.altitude}m")
        print(f"    威胁等级: {target.threat}")
    
    # 3. 更新目标信息
    print("\n[3] 更新目标信息到策略引擎...")
    engine.update_targets(test_targets, "20251225120000")
    print(f"  已更新 {len(test_targets)} 个目标")
    
    # 4. 激活干扰机并测试分配
    print("\n[4] 激活干扰机:")
    print("-" * 70)
    
    # 激活所有干扰机
    for jammer_id in ["radar_1", "radar_2", "comm_1", "comm_2"]:
        success = engine.set_jammer_active(jammer_id, True)
        if success:
            jammer = engine.get_jammer(jammer_id)
            print(f"  [OK] {jammer_id} 已激活 ({jammer.jammer_type})")
        else:
            print(f"  [FAIL] {jammer_id} 激活失败")
    
    # 5. 生成控制指令并测试分配
    print("\n[5] 生成控制指令:")
    print("-" * 70)
    
    commands = engine.generate_control_commands()
    
    if not commands:
        print("  没有生成控制指令")
    else:
        print(f"  生成 {len(commands)} 条控制指令:")
        for cmd in commands:
            jammer = engine.get_jammer(cmd.jammer_id)
            distance = calculate_distance(
                jammer.longitude, jammer.latitude, jammer.altitude,
                jammer.longitude, jammer.latitude, 0  # 只是示例
            )
            
            # 俯仰角转换
            converted_elevation = 90 - cmd.elevation
            converted_elevation = max(0, min(90, converted_elevation))
            azimuth = cmd.azimuth % 360
            
            print(f"\n  干扰机: {cmd.jammer_id}")
            print(f"    原始指向: 方位角={cmd.azimuth:.2f}°, 俯仰角={cmd.elevation:.2f}°")
            print(f"    转换后:   方位角={azimuth:.2f}°, 俯仰角={converted_elevation:.2f}°")
            print(f"    功率: {cmd.power:.2f}")
            print(f"    时间戳: {cmd.timestamp}")
            
            # 查找分配的目标
            for target in test_targets:
                az, el = calculate_azimuth_elevation(
                    jammer.longitude, jammer.latitude, jammer.altitude,
                    target.location.longitude, target.location.latitude, target.location.altitude
                )
                if abs(az - cmd.azimuth) < 0.1 and abs(el - cmd.elevation) < 0.1:
                    dist = calculate_distance(
                        jammer.longitude, jammer.latitude, jammer.altitude,
                        target.location.longitude, target.location.latitude, target.location.altitude
                    )
                    print(f"    分配目标: 目标{test_targets.index(target)+1} (距离={dist:.0f}m)")
    
    # 6. 测试单目标分配
    print("\n[6] 单目标分配测试:")
    print("-" * 70)
    
    # 只保留一个目标
    single_target = [test_targets[0]]  # 只保留战斗机目标
    engine.update_targets(single_target, "20251225120000")
    
    # 重新生成指令
    commands = engine.generate_control_commands()
    print(f"  单目标({single_target[0].target_class}类)分配结果:")
    for cmd in commands:
        print(f"    {cmd.jammer_id}: 方位角={cmd.azimuth:.2f}°, 俯仰角={cmd.elevation:.2f}°, 功率={cmd.power:.2f}")
    
    # 7. 测试目标选择算法
    print("\n[7] 最佳目标选择测试:")
    print("-" * 70)
    
    # 恢复所有目标
    engine.update_targets(test_targets, "20251225120000")
    
    # 激活所有干扰机
    for jammer_id in ["radar_1", "radar_2", "comm_1", "comm_2"]:
        engine.set_jammer_active(jammer_id, True)
    
    for jammer_id, jammer in engine.jammers.items():
        if not jammer.is_active:
            continue
            
        best_target = engine.select_best_target(jammer)
        
        if best_target:
            az, el = calculate_azimuth_elevation(
                jammer.longitude, jammer.latitude, jammer.altitude,
                best_target.location.longitude, best_target.location.latitude, best_target.location.altitude
            )
            dist = calculate_distance(
                jammer.longitude, jammer.latitude, jammer.altitude,
                best_target.location.longitude, best_target.location.latitude, best_target.location.altitude
            )
            
            print(f"  {jammer_id} ({jammer.jammer_type}):")
            print(f"    最佳目标: 目标{best_target.target_class}类")
            print(f"    方位角: {az:.2f}°, 俯仰角: {el:.2f}°")
            print(f"    距离: {dist:.0f}m")
            print(f"    威胁等级: {best_target.threat}")
        else:
            print(f"  {jammer_id}: 未找到合适目标")
    
    # 8. 测试数据导出
    print("\n[8] 测试数据导出:")
    print("-" * 70)
    export_file = "test_strategy_output.json"
    engine.export_data(export_file)
    print(f"  数据已导出到: {export_file}")
    
    # 清理：停用所有干扰机
    print("\n[9] 清理: 停用所有干扰机...")
    for jammer_id in engine.jammers.keys():
        engine.set_jammer_active(jammer_id, False)
    print("  所有干扰机已停用")
    
    print("\n" + "=" * 70)
    print("测试完成!")
    print("=" * 70)
    
    return True


if __name__ == "__main__":
    test_strategy_engine()


