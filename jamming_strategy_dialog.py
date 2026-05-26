# -*- coding: utf-8 -*-
"""
干扰机策略配置对话框
支持读取、显示和编辑 jamming_strategies.json 文件中的配置
"""

import json
import os
import threading
from PyQt5.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QGridLayout, 
                             QGroupBox, QLabel, QLineEdit, QPushButton, 
                             QCheckBox, QComboBox, QListWidget, QListWidgetItem,
                             QSpinBox, QDoubleSpinBox, QScrollArea, QWidget,
                             QFrame, QMessageBox, QFileDialog, QTabWidget)
from PyQt5.QtCore import Qt
from PyQt5.QtGui import QFont

# 导入雷达控制器
from radar_ctl.radar_controller import RadarController

# 全局雷达控制器实例（单例模式）
_global_radar_controller = None

def get_global_radar_controller():
    """获取全局雷达控制器实例"""
    global _global_radar_controller
    if _global_radar_controller is None:
        _global_radar_controller = RadarController()
    return _global_radar_controller


# 雷达干扰模式配置（根据radar_strategies.py）
RADAR_MODES = ["suppress", "deception", "noise"]

# 通信干扰模式配置（根据PanTiltController.py中的JammerOperatingMode枚举和communication_jammer_dialog.py）
COMM_MODES = ["suppression", "barrage", "frequency_hopping", "navigation_deception", "tracking", "standby"]

# 通信干扰模式中文名称
COMM_MODE_CN = {
    "suppression": "压制模式",
    "barrage": "阻塞干扰",
    "frequency_hopping": "跳频干扰",
    "navigation_deception": "导航欺骗",
    "tracking": "跟踪干扰",
    "standby": "待机模式"
}

# 压制干扰模式中文名称（用于UI显示）
SUPPRESSION_MODE_CN = {
    "aiming": "瞄准式干扰",
    "blocking": "阻塞式干扰",
    "hopping": "跳频式干扰"
}

# 导航欺骗模式中文名称
DECEPTION_MODE_CN = {
    "gps": "GPS位置欺骗",
    "gps_time": "GPS时间欺骗",
    "beidou": "北斗位置欺骗",
    "glonass": "GLONASS欺骗"
}

# 雷达模式默认参数
RADAR_MODE_PARAMS = {
    "suppress": {
        "center_freq": "3e9",
        "snr": 15,
        "fre_span": "20e6"
    },
    "deception": {
        "center_freq": "12e9",
        "bandwidth": "200e6",
        "slice_length": 10,
        "receive_delay": 10,
        "emit_delay": 5,
        "slice_interval": 10,
        "repeated_times": 4,
        "start_drag_distance": "10e3",
        "stop_drag_distance": "30e3",
        "start_ddsp_freq": "10e3",
        "stop_ddsp_freq": "30e3",
        "start_hold_time": 5000,
        "stop_hold_time": 5000,
        "drag_time": "10e3",
        "jamming_frequency1": "10e6",
        "jamming_frequency2": 60,
        "digital_gain": 0,
        "digital_gain_method": 0,
        "ref_level": -9.0,
        "trigger_condition": "-40",
        "emit_atten": "10"
    },
    "noise": {
        "center_freq": "3e9",
        "snr": 12,
        "fre_span": "10e6"
    }
}

# 通信模式默认参数（根据communication_jammer_dialog.py中的UI参数配置）
COMM_MODE_PARAMS = {
    "suppression": {
        "channel": 1,
        "center_freq_hz": "5788250000",
        "bandwidth_hz": "125000000",
        "power_db": 4.0,
        "suppression_mode": "aiming",
        "hopping_sweep_step_hz": "500000",
        "hopping_dwell_time_us": 50
    },
    "barrage": {
        "channel": 1,
        "center_freq_hz": "5788250000",
        "bandwidth_hz": "125000000",
        "power_db": 10.0
    },
    "frequency_hopping": {
        "channel": 2,
        "center_freq_hz": "5788250000",
        "bandwidth_hz": "100000000",
        "power_db": 8.0,
        "sweep_step_hz": "500000",
        "dwell_time_us": 50
    },
    "navigation_deception": {
        "channel": 1,
        "center_freq_hz": "1575420000",
        "bandwidth_hz": "2000000",
        "power_db": 5.0,
        "deception_mode": "gps",
        "target_lat": 39.9042,
        "target_lon": 116.4074,
        "target_alt": 0.0
    },
    "tracking": {
        "channel": 1,
        "center_freq_hz": "5788250000",
        "bandwidth_hz": "50000000",
        "power_db": 6.0
    },
    "standby": {
        "channel": 1,
        "center_freq_hz": "5788250000",
        "bandwidth_hz": "1000000",
        "power_db": 0.0
    }
}

# 参数中文名称映射（用于界面显示）
PARAM_NAME_CN = {
    # 雷达参数
    "center_freq": "中心频率(Hz)",
    "snr": "信噪比(dB)",
    "fre_span": "频率跨度(Hz)",
    "slice_length": "切片长度(us)",
    "receive_delay": "转发时延(us)",
    "emit_delay": "发射转接收时延(us)",
    "slice_interval": "切片间隔(us)",
    "repeated_times": "重复次数",
    "bandwidth": "带宽(Hz)",
    "start_drag_distance": "起始拖引距离(m)",
    "stop_drag_distance": "结束拖引距离(m)",
    "start_ddsp_freq": "起始多普勒频移(Hz)",
    "stop_ddsp_freq": "终止多普勒频移(Hz)",
    "start_hold_time": "起始保持时间(ms)",
    "stop_hold_time": "终止保持时间(ms)",
    "drag_time": "拖引时间(ms)",
    "jamming_frequency1": "带宽(Hz)",
    "jamming_frequency2": "脉宽(us)",
    "digital_gain": "数字增益",
    "digital_gain_method": "自动数字增益",
    "ref_level": "参考电平",
    "trigger_condition": "触发条件(dBm)",
    "emit_atten": "发射衰减(dB)",
    # 通信通用参数
    "channel": "干扰通道号",
    "center_freq_hz": "中心频率(Hz)",
    "bandwidth_hz": "干扰带宽(Hz)",
    "power_db": "干扰功率(dB)",
    "sweep_step_hz": "扫频步进(Hz)",
    "dwell_time_us": "驻留时间(微秒)",
    # 压制模式专用参数
    "suppression_mode": "压制模式",
    "hopping_sweep_step_hz": "扫频步进(MHz)",
    "hopping_dwell_time_us": "驻留时间(us)",
    # 导航欺骗参数
    "deception_mode": "欺骗模式",
    "target_lat": "目标纬度",
    "target_lon": "目标经度",
    "target_alt": "目标高度(m)"
}

# 雷达模式中文名称映射
RADAR_MODE_CN = {
    "suppress": "压制干扰",
    "deception": "欺骗干扰",
    "noise": "噪声干扰"
}


class JammingStrategyDialog(QDialog):
    """干扰机策略配置对话框"""
    
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("干扰机策略配置")
        self.setModal(True)
        self.setMinimumSize(1200, 800)
        
        self.config_file = os.path.join(os.path.dirname(__file__), "jamming_strategies.json")
        self.strategies = {}
        self.original_strategies = {}
        
        # 缓存UI组件引用，便于读取和更新
        self.target_items = {}  # 目标类型列表项
        self.radar_checkboxes = {}  # 雷达干扰机勾选框
        self.radar_mode_combos = {}  # 雷达干扰机模式选择
        self.comm_checkboxes = {}  # 通信干扰机勾选框
        self.comm_mode_combos = {}  # 通信干扰机模式选择
        self.param_widgets = {}  # 参数输入框 {target_type: {jammer_type: {param_name: widget}}}
        
        # 设备信息配置
        self.devices = [
            {"device_num": 1, "device_ip": "172.16.10.32"},
            {"device_num": 2, "device_ip": "172.16.10.33"},
            {"device_num": 3, "device_ip": "172.16.10.34"}
        ]
        
        # 使用全局雷达控制器（单例模式）
        self.radar_controller = get_global_radar_controller()
        
        # 添加设备到控制器（如果尚未添加）
        for device in self.devices:
            device_id = f"radar{device['device_num']}"
            success, _ = self.radar_controller.get_radar_device(device_id)
            if not success:
                self.radar_controller.add_radar_device(
                    device_id=device_id,
                    device_name="SRP-4800",
                    device_ip=device['device_ip'],
                    device_num=device['device_num']
                )
        
        self.init_ui()
        self.load_config()
    
    def get_param_display_name(self, param_name: str) -> str:
        """获取参数的中文显示名称"""
        return PARAM_NAME_CN.get(param_name, param_name)
    
    def get_param_english_name(self, display_name: str) -> str:
        """将中文显示名称转换回英文参数名"""
        for eng_name, cn_name in PARAM_NAME_CN.items():
            if cn_name == display_name:
                return eng_name
        return display_name  # 如果找不到映射，返回原名称
    
    def init_ui(self):
        """初始化UI"""
        main_layout = QHBoxLayout(self)
        main_layout.setSpacing(10)
        main_layout.setContentsMargins(10, 10, 10, 10)
        
        # 左侧：目标类型列表
        left_panel = QWidget()
        left_layout = QVBoxLayout(left_panel)
        left_layout.setContentsMargins(0, 0, 0, 0)
        
        # 标题
        title_label = QLabel("目标类型")
        title_label.setStyleSheet("font-weight: bold; font-size: 14px;")
        left_layout.addWidget(title_label)
        
        # 目标类型列表
        self.target_list = QListWidget()
        self.target_list.setSelectionMode(QListWidget.SingleSelection)
        self.target_list.itemClicked.connect(self.on_target_selected)
        left_layout.addWidget(self.target_list)
        
        # 添加/删除目标类型按钮
        btn_layout = QHBoxLayout()
        self.add_target_btn = QPushButton("添加")
        self.add_target_btn.clicked.connect(self.add_target_type)
        self.remove_target_btn = QPushButton("删除")
        self.remove_target_btn.clicked.connect(self.remove_target_type)
        btn_layout.addWidget(self.add_target_btn)
        btn_layout.addWidget(self.remove_target_btn)
        left_layout.addLayout(btn_layout)
        
        main_layout.addWidget(left_panel, 1)
        
        # 右侧：配置详情
        right_panel = QWidget()
        right_layout = QVBoxLayout(right_panel)
        right_layout.setContentsMargins(0, 0, 0, 0)
        
        # 当前选中目标类型标签
        self.current_target_label = QLabel("请选择目标类型")
        self.current_target_label.setStyleSheet("font-weight: bold; font-size: 16px; color: #2196F3;")
        right_layout.addWidget(self.current_target_label)
        
        # 配置区域（使用滚动区域）
        scroll_area = QScrollArea()
        scroll_area.setWidgetResizable(True)
        scroll_area.setFrameShape(QFrame.NoFrame)
        
        self.config_widget = QWidget()
        self.config_layout = QVBoxLayout(self.config_widget)
        self.config_layout.setSpacing(15)
        
        scroll_area.setWidget(self.config_widget)
        right_layout.addWidget(scroll_area)
        
        # 底部按钮
        bottom_layout = QHBoxLayout()
        bottom_layout.addStretch()
        
        self.execute_btn = QPushButton("执行雷达干扰策略")
        self.execute_btn.setStyleSheet("background-color: #2196F3; color: white;")
        self.execute_btn.clicked.connect(self._on_execute_clicked)
        bottom_layout.addWidget(self.execute_btn)
        
        self.save_btn = QPushButton("保存")
        self.save_btn.setStyleSheet("background-color: #4CAF50; color: white;")
        self.save_btn.clicked.connect(self.save_config)
        bottom_layout.addWidget(self.save_btn)
        
        self.cancel_btn = QPushButton("取消")
        self.cancel_btn.clicked.connect(self.reject)
        bottom_layout.addWidget(self.cancel_btn)
        
        right_layout.addLayout(bottom_layout)
        
        main_layout.addWidget(right_panel, 3)
    
    def load_config(self):
        """加载配置文件"""
        try:
            if os.path.exists(self.config_file):
                with open(self.config_file, 'r', encoding='utf-8') as f:
                    self.strategies = json.load(f)
                    # 创建深拷贝用于比较是否修改
                    self.original_strategies = json.loads(json.dumps(self.strategies))
            else:
                # 默认配置
                self.strategies = self.get_default_config()
            
            self.refresh_target_list()
        except Exception as e:
            QMessageBox.warning(self, "错误", f"加载配置文件失败: {str(e)}")
            self.strategies = self.get_default_config()
    
    def get_default_config(self):
        """获取默认配置"""
        return {
            "version": "1.0",
            "description": "干扰机策略配置 - 目标类型与干扰策略映射",
            "战斗机": {
                "radar": {
                    "suppress": {
                        "center_freq": "3e9",
                        "snr": 15,
                        "fre_span": "20e6"
                    }
                },
                "communication": {}
            }
        }
    
    def refresh_target_list(self):
        """刷新目标类型列表"""
        self.target_list.clear()
        self.target_items.clear()
        
        for target_type in self.strategies:
            # 跳过元数据字段
            if target_type in ["version", "description"]:
                continue
            
            item = QListWidgetItem(target_type)
            self.target_list.addItem(item)
            self.target_items[target_type] = item
        
        # 默认选中第一个目标类型
        if self.target_list.count() > 0:
            first_target = list(self.target_items.keys())[0]
            self.target_list.setCurrentItem(self.target_items[first_target])
            self.on_target_selected(self.target_items[first_target])
    
    def on_target_selected(self, item):
        """处理目标类型选择"""
        target_type = item.text()
        self.show_target_config(target_type)
    
    def show_target_config(self, target_type: str):
        """显示目标类型的配置"""
        self.current_target_label.setText(f"当前目标: {target_type}")
        
        # 清除现有配置UI
        for i in range(self.config_layout.count()):
            widget = self.config_layout.itemAt(0).widget()
            if widget:
                widget.hide()
                self.config_layout.removeWidget(widget)
        
        self.radar_checkboxes.clear()
        self.radar_mode_combos.clear()
        self.comm_checkboxes.clear()
        self.comm_mode_combos.clear()
        self.param_widgets.clear()
        
        # 获取目标配置
        target_config = self.strategies.get(target_type, {})
        radar_config = target_config.get("radar", {})
        comm_config = target_config.get("communication", {})
        
        # 创建雷达干扰机配置组
        radar_group = self.create_jammer_config_group(
            "雷达干扰机", "radar", radar_config, RADAR_MODES, RADAR_MODE_PARAMS, target_type
        )
        self.config_layout.addWidget(radar_group)
        
        # 创建通信干扰机配置组
        comm_group = self.create_jammer_config_group(
            "通信干扰机", "communication", comm_config, COMM_MODES, COMM_MODE_PARAMS, target_type
        )
        self.config_layout.addWidget(comm_group)
    
    def create_jammer_config_group(self, title: str, jammer_type: str, 
                                    current_config: dict, modes: list, default_params: dict, target_type: str) -> QGroupBox:
        """创建干扰机配置组"""
        group = QGroupBox(title)
        layout = QVBoxLayout(group)
        
        # 启用勾选框
        checkbox = QCheckBox(f"启用{title}")
        
        # 总是启用该类型的干扰机，显示默认模式参数，即使当前配置为空
        checkbox.setChecked(True)
        layout.addWidget(checkbox)
        
        # 总是显示模式选择和参数配置
        is_enabled = True
        
        # 如果有配置，显示第一个模式的配置，否则使用默认模式
        if current_config:
            first_mode = list(current_config.keys())[0]
        else:
            first_mode = modes[0] if modes else None
            
            # 初始化该模式的默认配置
            if first_mode:
                # 添加一个空模式到配置中，使用默认参数
                if jammer_type == "radar":
                    if target_type not in self.strategies:
                        self.strategies[target_type] = {}
                    if "radar" not in self.strategies[target_type]:
                        self.strategies[target_type]["radar"] = {}
                    
                    default_mode_params = default_params.get(first_mode, {})
                    self.strategies[target_type]["radar"][first_mode] = json.loads(json.dumps(default_mode_params))
                else:
                    if target_type not in self.strategies:
                        self.strategies[target_type] = {}
                    if "communication" not in self.strategies[target_type]:
                        self.strategies[target_type]["communication"] = {}
                    
                    default_mode_params = default_params.get(first_mode, {})
                    self.strategies[target_type]["communication"][first_mode] = json.loads(json.dumps(default_mode_params))
            
            # 模式选择下拉框
            mode_layout = QHBoxLayout()
            mode_layout.addWidget(QLabel("选择模式:"))
            
            mode_combo = QComboBox()
            
            # 获取模式中文名称映射
            if jammer_type == "radar":
                mode_cn_map = RADAR_MODE_CN
            else:
                mode_cn_map = COMM_MODE_CN
            
            # 添加中文模式选项
            for mode in modes:
                mode_cn = mode_cn_map.get(mode, mode)
                mode_combo.addItem(mode_cn, mode)  # 使用中文显示，英文为userData
            
            # 设置当前选中的模式
            if first_mode:
                first_mode_cn = mode_cn_map.get(first_mode, first_mode)
                mode_combo.setCurrentText(first_mode_cn)
            
            mode_layout.addWidget(mode_combo)
            mode_layout.addStretch()
            
            layout.addLayout(mode_layout)
            
            # 参数配置区域
            params_layout = QGridLayout()
            params_layout.setColumnStretch(2, 1)
            
            # 创建参数区域容器
            params_widget = QWidget()
            params_widget.setLayout(params_layout)
            layout.addWidget(params_widget)
            
            # 获取当前目标类型
            current_target = self.current_target_label.text().replace("当前目标: ", "") if self.current_target_label.text().startswith("当前目标: ") else ""
            
            if first_mode:
                mode_params = current_config.get(first_mode, {})
                if not mode_params:
                    # 使用默认参数
                    mode_params = default_params.get(first_mode, {})
                
                # 存储当前模式
                self._current_mode_for_params = first_mode
                
                # 创建参数输入框
                self._create_param_inputs(params_layout, jammer_type, current_target, first_mode, mode_params, 0)
            
            # 缓存组件引用，用于模式切换
            if jammer_type == "radar":
                self.radar_checkboxes[title] = checkbox
                self.radar_mode_combos[title] = mode_combo
                self.radar_params_widget = params_widget  # 用于刷新参数区域
                self.radar_default_params = default_params
                # 连接模式切换事件
                mode_combo.currentIndexChanged.connect(
                    lambda idx, combo=mode_combo, jammer=jammer_type, target=current_target: 
                    self.on_radar_mode_changed(combo, jammer, target)
                )
            else:
                self.comm_checkboxes[title] = checkbox
                self.comm_mode_combos[title] = mode_combo
                self.comm_params_widget = params_widget
                self.comm_default_params = default_params
                # 连接模式切换事件
                mode_combo.currentIndexChanged.connect(
                    lambda idx, combo=mode_combo, jammer=jammer_type, target=current_target: 
                    self.on_comm_mode_changed(combo, jammer, target)
                )
        
        return group
    
    def _create_param_inputs(self, params_layout: QGridLayout, jammer_type: str, target_type: str, 
                              mode: str, mode_params: dict, start_row: int):
        """创建参数输入框"""
        row = start_row
        for param_name, param_value in mode_params.items():
            display_name = self.get_param_display_name(param_name)
            
            label = QLabel(f"{display_name}:")
            param_input = QLineEdit(str(param_value))
            param_input.setPlaceholderText(f"请输入{display_name}")
            
            params_layout.addWidget(label, row, 0)
            params_layout.addWidget(param_input, row, 1, 1, 2)
            
            # 存储参数输入框引用
            if target_type:
                if target_type not in self.param_widgets:
                    self.param_widgets[target_type] = {}
                if jammer_type not in self.param_widgets[target_type]:
                    self.param_widgets[target_type][jammer_type] = {}
                self.param_widgets[target_type][jammer_type][param_name] = param_input
            
            row += 1
        
        return row
    
    def on_radar_mode_changed(self, combo: QComboBox, jammer_type: str, target_type: str):
        """雷达模式切换处理 - 加载默认参数"""
        if not target_type or target_type not in self.strategies:
            return
        
        # 获取选中的英文模式名
        current_mode = combo.currentData()
        if not current_mode:
            return
        
        # 更新配置
        if target_type not in self.strategies:
            self.strategies[target_type] = {}
        if "radar" not in self.strategies[target_type]:
            self.strategies[target_type]["radar"] = {}
        
        # 获取默认参数
        default_params = self.radar_default_params.get(current_mode, {})
        
        # 更新配置
        self.strategies[target_type]["radar"][current_mode] = json.loads(json.dumps(default_params))
        
        # 刷新参数显示区域
        self._refresh_params_area(target_type, jammer_type, current_mode, default_params)
    
    def on_comm_mode_changed(self, combo: QComboBox, jammer_type: str, target_type: str):
        """通信模式切换处理 - 加载默认参数"""
        if not target_type or target_type not in self.strategies:
            return
        
        # 获取选中的英文模式名
        current_mode = combo.currentData()
        if not current_mode:
            return
        
        # 更新配置
        if target_type not in self.strategies:
            self.strategies[target_type] = {}
        if "communication" not in self.strategies[target_type]:
            self.strategies[target_type]["communication"] = {}
        
        # 获取默认参数
        default_params = self.comm_default_params.get(current_mode, {})
        
        # 更新配置
        self.strategies[target_type]["communication"][current_mode] = json.loads(json.dumps(default_params))
        
        # 刷新参数显示区域
        self._refresh_params_area(target_type, jammer_type, current_mode, default_params)
    
    def _refresh_params_area(self, target_type: str, jammer_type: str, mode: str, mode_params: dict):
        """刷新参数显示区域"""
        # 获取参数区域
        if jammer_type == "radar":
            params_widget = getattr(self, 'radar_params_widget', None)
        else:
            params_widget = getattr(self, 'comm_params_widget', None)
        
        if not params_widget:
            return
        
        # 清除旧参数
        params_layout = params_widget.layout()
        while params_layout.count():
            item = params_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        
        # 清除缓存的参数输入框
        if target_type in self.param_widgets and jammer_type in self.param_widgets[target_type]:
            del self.param_widgets[target_type][jammer_type]
        
        # 重新创建参数输入框
        self._create_param_inputs(params_layout, jammer_type, target_type, mode, mode_params, 0)
    
    def add_target_type(self):
        """添加目标类型"""
        from PyQt5.QtWidgets import QInputDialog
        
        target_types = ["战斗机", "无人机", "巡航导弹", "四旋翼目标", "四旋翼", "雷达", "通信设备", "舰船", "车辆", "其它"]
        existing_types = [t for t in self.strategies.keys() if t not in ["version", "description"]]
        
        # 过滤掉已存在的类型
        available_types = [t for t in target_types if t not in existing_types]
        
        if not available_types:
            QMessageBox.information(self, "提示", "所有目标类型都已存在")
            return
        
        text, ok = QInputDialog.getItem(self, "添加目标类型", "选择目标类型:", available_types, 0, False)
        
        if ok and text:
            # 检查是否已存在
            if text in self.strategies:
                QMessageBox.warning(self, "警告", f"目标类型 {text} 已存在")
                return
            
            # 添加新目标类型（使用第一个雷达模式的默认参数）
            first_radar_mode = RADAR_MODES[0] if RADAR_MODES else "suppress"
            default_radar_params = RADAR_MODE_PARAMS.get(first_radar_mode, {"center_freq": "3e9"})
            
            self.strategies[text] = {
                "radar": {first_radar_mode: default_radar_params.copy()},
                "communication": {}
            }
            
            # 添加到列表
            item = QListWidgetItem(text)
            self.target_list.addItem(item)
            self.target_list.setCurrentItem(item)
            self.show_target_config(text)
    
    def remove_target_type(self):
        """删除目标类型"""
        current_item = self.target_list.currentItem()
        if not current_item:
            QMessageBox.warning(self, "警告", "请选择要删除的目标类型")
            return
        
        target_type = current_item.text()
        
        reply = QMessageBox.question(self, "确认删除", f"确定要删除目标类型 '{target_type}' 吗？",
                                     QMessageBox.Yes | QMessageBox.No)
        
        if reply == QMessageBox.Yes:
            if target_type in self.strategies:
                del self.strategies[target_type]
            
            self.target_list.takeItem(self.target_list.row(current_item))
            
            # 清除右侧配置显示
            while self.config_layout.count():
                item = self.config_layout.takeAt(0)
                if item.widget():
                    item.widget().deleteLater()
            
            self.current_target_label.setText("请选择目标类型")
    
    def execute_radar_strategy(self, target_type):
        """执行雷达干扰策略
        
        参数:
            target_type: 目标类型
        """
        try:
            target_config = self.strategies.get(target_type, {})
            radar_config = target_config.get("radar", {})
            
            if not radar_config:
                QMessageBox.warning(self, "警告", f"目标类型 '{target_type}' 没有雷达干扰策略配置")
                return
            
            # 获取当前选中的雷达模式
            current_radar_mode = None
            for title, combo in self.radar_mode_combos.items():
                if combo.currentData():
                    current_radar_mode = combo.currentData()
                    break
            
            if not current_radar_mode:
                QMessageBox.warning(self, "警告", "请选择雷达干扰模式")
                return
            
            # 获取模式参数
            mode_params = radar_config.get(current_radar_mode, {})
            if not mode_params:
                QMessageBox.warning(self, "警告", f"雷达模式 '{current_radar_mode}' 没有参数配置")
                return
            
            # 为每个设备创建线程执行干扰策略
            threads = []
            for device in self.devices:
                device_id = f"radar{device['device_num']}"
                success, radar = self.radar_controller.get_radar_device(device_id)
                if success:
                    # 根据模式选择对应的_thread方法
                    if current_radar_mode == "suppress":
                        # 执行压制式干扰
                        thread = radar.start_blanket_jamming_thread(
                            device_num=device['device_num'],
                            device_ip=device['device_ip'],
                            callback=self._jamming_callback,
                            cf=float(mode_params.get("center_freq", "3e9")),
                            fre_span=float(mode_params.get("fre_span", "20e6")),
                            jamming_type=0
                        )
                    elif current_radar_mode == "deception":
                        # 执行欺骗式干扰
                        thread = radar.start_deception_jamming_thread(
                            device_num=device['device_num'],
                            device_ip=device['device_ip'],
                            callback=self._jamming_callback,
                            cf=float(mode_params.get("center_freq", "12e9")),
                            bandwidth=float(mode_params.get("bandwidth", "200e6")),
                            slice_length=int(mode_params.get("slice_length", "10")),
                            receive_delay=int(mode_params.get("receive_delay", "10")),
                            emit_delay=int(mode_params.get("emit_delay", "5")),
                            slice_interval=int(mode_params.get("slice_interval", "10")),
                            repeated_times=int(mode_params.get("repeated_times", "4")),
                            start_drag_distance=float(mode_params.get("start_drag_distance", "10e3")),
                            stop_drag_distance=float(mode_params.get("stop_drag_distance", "30e3")),
                            start_ddsp_freq=float(mode_params.get("start_ddsp_freq", "10e3")),
                            stop_ddsp_freq=float(mode_params.get("stop_ddsp_freq", "30e3")),
                            start_hold_time=int(mode_params.get("start_hold_time", "5000")),
                            stop_hold_time=int(mode_params.get("stop_hold_time", "5000")),
                            drag_time=float(mode_params.get("drag_time", "10e3")),
                            jamming_frequency1=float(mode_params.get("jamming_frequency1", "10e6")),
                            jamming_frequency2=int(mode_params.get("jamming_frequency2", "60")),
                            digital_gain=int(mode_params.get("digital_gain", "0")),
                            digital_gain_method=int(mode_params.get("digital_gain_method", "0")),
                            ref_level=mode_params.get("ref_level", "-9"),
                            trigger_condition=mode_params.get("trigger_condition", "-40"),
                            emit_atten=mode_params.get("emit_atten", "10")
                        )
                    elif current_radar_mode == "noise":
                        # 执行单音干扰
                        thread = radar.start_tone_jamming_thread(
                            device_num=device['device_num'],
                            device_ip=device['device_ip'],
                            callback=self._jamming_callback,
                            cf=float(mode_params.get("center_freq", "9e9")),
                            rf_atten=mode_params.get("rf_atten", "0")
                        )
                    else:
                        # 其他模式暂时不支持
                        continue
                    
                    threads.append(thread)
            
            if threads:
                QMessageBox.information(self, "成功", f"雷达干扰策略已启动，共 {len(threads)} 个线程")
            else:
                QMessageBox.warning(self, "警告", "没有设备可执行干扰策略")
                
        except Exception as e:
            QMessageBox.critical(self, "错误", f"执行雷达干扰策略失败: {str(e)}")
    
    def _jamming_callback(self, success, message):
        """干扰策略执行回调
        
        参数:
            success: 是否成功
            message: 执行结果消息
        """
        # 这里可以添加回调处理逻辑
        print(f"干扰策略执行结果: {success}, {message}")
    
    def _on_execute_clicked(self):
        """执行雷达干扰策略按钮点击处理"""
        # 获取当前选中的目标类型
        current_item = self.target_list.currentItem()
        if not current_item:
            QMessageBox.warning(self, "警告", "请选择目标类型")
            return
        
        target_type = current_item.text()
        self.execute_radar_strategy(target_type)
    
    def save_config(self):
        """保存配置"""
        try:
            # 清理空配置，并确保每个目标类型仅保留当前选中的干扰模式
            targets_to_remove = []
            
            for target_type, config in self.strategies.items():
                if target_type in ["version", "description"]:
                    continue
                
                # 处理雷达干扰机配置 - 只保留当前选中的模式
                if "radar" in config and config["radar"]:
                    current_radar_mode = None
                    # 尝试从UI获取当前选中的雷达模式
                    for title, combo in self.radar_mode_combos.items():
                        if combo.currentData():
                            current_radar_mode = combo.currentData()
                            break
                    
                    # 如果没有从UI获取到，尝试从当前配置推断
                    if not current_radar_mode:
                        # 查找当前目标类型在UI中的选中模式
                        for title, combo in self.radar_mode_combos.items():
                            mode_cn = combo.currentText()
                            # 尝试从中文名称映射回英文
                            for eng, cn in RADAR_MODE_CN.items():
                                if cn == mode_cn:
                                    current_radar_mode = eng
                                    break
                            if current_radar_mode:
                                break
                    
                    # 只保留当前选中模式的配置，删除其他模式
                    if current_radar_mode and current_radar_mode in config["radar"]:
                        # 保存当前选中模式的参数
                        selected_params = config["radar"].get(current_radar_mode, {})
                        # 清空并只保留当前模式
                        config["radar"] = {current_radar_mode: selected_params}
                    else:
                        # 如果没有选中模式，保留第一个模式
                        first_mode = list(config["radar"].keys())[0]
                        first_params = config["radar"].get(first_mode, {})
                        config["radar"] = {first_mode: first_params}
                
                # 处理通信干扰机配置 - 只保留当前选中的模式
                if "communication" in config and config["communication"]:
                    current_comm_mode = None
                    # 尝试从UI获取当前选中的通信模式
                    for title, combo in self.comm_mode_combos.items():
                        if combo.currentData():
                            current_comm_mode = combo.currentData()
                            break
                    
                    # 如果没有从UI获取到，尝试从当前配置推断
                    if not current_comm_mode:
                        for title, combo in self.comm_mode_combos.items():
                            mode_cn = combo.currentText()
                            for eng, cn in COMM_MODE_CN.items():
                                if cn == mode_cn:
                                    current_comm_mode = eng
                                    break
                            if current_comm_mode:
                                break
                    
                    # 只保留当前选中模式的配置，删除其他模式
                    if current_comm_mode and current_comm_mode in config["communication"]:
                        selected_params = config["communication"].get(current_comm_mode, {})
                        config["communication"] = {current_comm_mode: selected_params}
                    else:
                        first_mode = list(config["communication"].keys())[0]
                        first_params = config["communication"].get(first_mode, {})
                        config["communication"] = {first_mode: first_params}
                
                # 移除空的干扰机配置
                if "radar" in config and not config["radar"]:
                    del config["radar"]
                if "communication" in config and not config["communication"]:
                    del config["communication"]
                
                # 如果目标类型没有任何干扰机配置，标记为删除
                if ("radar" not in config or not config["radar"]) and \
                   ("communication" not in config or not config["communication"]):
                    targets_to_remove.append(target_type)
            
            for target_type in targets_to_remove:
                del self.strategies[target_type]
            
            # 确保version和description字段存在
            if "version" not in self.strategies:
                self.strategies["version"] = "1.0"
            if "description" not in self.strategies:
                self.strategies["description"] = "干扰机策略配置 - 目标类型与干扰策略映射"
            
            # 写入文件
            with open(self.config_file, 'w', encoding='utf-8') as f:
                json.dump(self.strategies, f, ensure_ascii=False, indent=4)
            
            QMessageBox.information(self, "成功", "配置已保存")
            self.accept()
        except Exception as e:
            QMessageBox.critical(self, "错误", f"保存配置文件失败: {str(e)}")