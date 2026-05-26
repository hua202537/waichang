# -*- coding: utf-8 -*-
"""
策略封装配置对话框
提供策略封装、目标响应策略和瞄准策略的独立配置界面
"""

import sys
import os
import json
import shutil
from PyQt5.QtWidgets import (QApplication, QDialog, QMainWindow, QWidget, QVBoxLayout,
                              QHBoxLayout, QGridLayout, QLabel, QLineEdit, QPushButton,
                              QGroupBox, QTextEdit, QCheckBox, QMessageBox, QDoubleSpinBox,
                              QScrollArea, QFrame, QTabWidget, QTableWidget, QTableWidgetItem,
                              QHeaderView, QDialog, QFormLayout, QComboBox, QSizePolicy,
                              QListWidget, QListWidgetItem, QInputDialog, QFileDialog,
                              QAbstractItemView, QDoubleSpinBox, QSpinBox)
from PyQt5.QtCore import Qt, QTimer, QRegExp
from PyQt5.QtGui import QFont, QColor, QRegExpValidator, QIntValidator, QDoubleValidator

from app_paths import WRITABLE_DIR, initialize_writable_environment
initialize_writable_environment()

ENCAPSULATION_DIR = os.path.join(WRITABLE_DIR, "strategy_encapsulations")
RESPONSE_STRATEGY_FILE = os.path.join(ENCAPSULATION_DIR, "response_strategies", "target_response_strategies.json")
TARGETING_STRATEGY_FILE = os.path.join(WRITABLE_DIR, "targeting_strategies.json")


RADAR_MODES = ["blanket_narrowband", "blanket_comb", "tone", "deception_slice", "deception_copy", "deception_distance", "deception_speed", "deception_custom"]
COMM_MODES = ["suppression", "barrage", "frequency_hopping", "navigation_deception", "tracking", "standby"]

RADAR_MODE_CN = {
    "blanket_narrowband": "压制干扰-窄带",
    "blanket_comb": "压制干扰-梳状谱",
    "tone": "压制干扰-单音",
    "deception_slice": "欺骗干扰-切片",
    "deception_copy": "欺骗干扰-复制",
    "deception_distance": "欺骗干扰-距离",
    "deception_speed": "欺骗干扰-速度",
    "deception_custom": "欺骗干扰-自定义"
}

COMM_MODE_CN = {
    "suppression": "压制模式",
    "barrage": "阻塞干扰",
    "frequency_hopping": "跳频干扰",
    "navigation_deception": "导航欺骗",
    "tracking": "跟踪干扰",
    "standby": "待机模式"
}

RADAR_MODE_PARAMS = {
    "blanket_narrowband": {
        "cf": "3000",
        "fre_span": "10",
        "rf_atten": "0"
    },
    "blanket_comb": {
        "cf": "3000",
        "fre_span": "10",
        "subband_quantity": 10,
        "subband_step": "25",
        "subband_interval": "50",
        "rf_atten": "0"
    },
    "deception_slice": {
        "cf": "3000",
        "bandwidth": "10",
        "emit_atten": "10",
        "jamming_type": "0",
        # 切片相关参数
        "slice_length": "100",
        "receive_delay": "10",
        "emit_delay": "5",
        "slice_interval": "10",
        # 全部相关参数
        "digital_gain": "0",
        "digital_gain_method": "0",
        # 触发和参考电平参数
        "trigger_condition": "-40",
        "ref_level": "-9"
    },
    "deception_copy": {
        "cf": "3000",
        "bandwidth": "10",
        "emit_atten": "10",
        "jamming_type": "1",
        # 复制相关参数
        "repeated_times": "4",
        # 全部相关参数
        "digital_gain": "0",
        "digital_gain_method": "0",
        # 触发和参考电平参数
        "trigger_condition": "-40",
        "ref_level": "-9"
    },
    "deception_distance": {
        "cf": "3000",
        "bandwidth": "10",
        "emit_atten": "10",
        "jamming_type": "5",
        # 距离速度相关参数
        "start_drag_distance": "10000",
        "stop_drag_distance": "30000",
        "start_ddsp_freq": "10000",
        "stop_ddsp_freq": "30000",
        "start_hold_time": "5000",
        "stop_hold_time": "5000",
        "drag_time": "100000",
        # 全部相关参数
        "digital_gain": "0",
        "digital_gain_method": "0",
        # 触发和参考电平参数
        "trigger_condition": "-40",
        "ref_level": "-9"
    },
    "deception_speed": {
        "cf": "3000",
        "bandwidth": "10",
        "emit_atten": "10",
        "jamming_type": "6",
        # 距离速度相关参数
        "start_drag_distance": "10000",
        "stop_drag_distance": "30000",
        "start_ddsp_freq": "10000",
        "stop_ddsp_freq": "30000",
        "start_hold_time": "5000",
        "stop_hold_time": "5000",
        "drag_time": "100000",
        # 全部相关参数
        "digital_gain": "0",
        "digital_gain_method": "0",
        # 触发和参考电平参数
        "trigger_condition": "-40",
        "ref_level": "-9"
    },
    "deception_custom": {
        "cf": "3000",
        "bandwidth": "10",
        "emit_atten": "10",
        "jamming_type": "8",
        # 自定义干扰相关参数
        "jamming_frequency1": "0",
        "jamming_frequency2": "0",
        # 全部相关参数
        "digital_gain": "0",
        "digital_gain_method": "0",
        # 触发和参考电平参数
        "trigger_condition": "-40",
        "ref_level": "-9"
    },
    "tone": {
        "cf": "3000",
        "rf_atten": "0"
    }
}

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

PARAM_NAME_CN = {
    "cf": "中心频率(MHz)",
    "fre_span": "带宽(MHz)",
    "jamming_type": "干扰类型",  # 内部参数，根据模式自动设置
    "subband_quantity": "梳状谱子带数量",
    "subband_step": "梳状谱子带步长(MHz)",
    "subband_interval": "梳状谱子带间隔(MHz)",
    "rf_atten": "输出衰减(dB)",
    "bandwidth": "带宽(MHz)",
    "emit_atten": "发射衰减(dB)",
    "channel": "干扰通道号",
    "center_freq_hz": "中心频率(MHz)",
    "bandwidth_hz": "干扰带宽(MHz)",
    "power_db": "干扰功率(dB)",
    "sweep_step_hz": "扫频步进(MHz)",
    "dwell_time_us": "驻留时间(微秒)",
    "suppression_mode": "压制模式",
    "hopping_sweep_step_hz": "扫频步进(MHz)",
    "hopping_dwell_time_us": "驻留时间(us)",
    "deception_mode": "欺骗模式",
    "target_lat": "目标纬度",
    "target_lon": "目标经度",
    "target_alt": "目标高度(m)",
    "snr": "信噪比(dB)",
    # 切片相关参数
    "slice_length": "切片长度(us)",
    "receive_delay": "转发时延(us)",
    "emit_delay": "发射转接收时延(us)",
    "slice_interval": "切片间隔(us)",
    # 复制相关参数
    "repeated_times": "复制次数",
    # 距离速度相关参数
    "start_drag_distance": "起始拖引距离(m)",
    "stop_drag_distance": "结束拖引距离(m)",
    "start_ddsp_freq": "起始多普勒频移(Hz)",
    "stop_ddsp_freq": "终止多普勒频移(Hz)",
    "start_hold_time": "起始保持时间(ms)",
    "stop_hold_time": "终止保持时间(ms)",
    "drag_time": "拖引时间(ms)",
    # 自定义干扰相关参数
    "jamming_frequency1": "干扰频率1",
    "jamming_frequency2": "干扰频率2",
    # 全部相关参数
    "digital_gain": "数字增益",
    "digital_gain_method": "自动数字增益",
    # 触发和参考电平参数
    "trigger_condition": "触发条件(dBm)",
    "ref_level": "参考电平(dBm)"
}

PARAM_VALIDATION_RULES = {
    "cf": {
        "type": "float",
        "min": 1000.0,
        "max": 18000.0,
        "unit": "MHz",
        "description": "中心频率范围: 1000-18000 MHz"
    },
    "fre_span": {
        "type": "float",
        "min": 0.1,
        "max": 1000.0,
        "unit": "MHz",
        "description": "带宽范围: 0.1-1000 MHz"
    },
    "subband_quantity": {
        "type": "int",
        "min": 1,
        "max": 100,
        "description": "梳状谱子带数量: 1-100"
    },
    "subband_step": {
        "type": "float",
        "min": 0.1,
        "max": 1000.0,
        "unit": "MHz",
        "description": "梳状谱子带步长: 0.1-1000 MHz"
    },
    "subband_interval": {
        "type": "float",
        "min": 0.1,
        "max": 1000.0,
        "unit": "MHz",
        "description": "梳状谱子带间隔: 0.1-1000 MHz"
    },
    "rf_atten": {
        "type": "float",
        "min": 0.0,
        "max": 60.0,
        "unit": "dB",
        "description": "输出衰减范围: 0-60 dB"
    },
    "bandwidth": {
        "type": "float",
        "min": 0.1,
        "max": 500.0,
        "unit": "MHz",
        "description": "带宽范围: 0.1-500 MHz"
    },
    "emit_atten": {
        "type": "float",
        "min": 0.0,
        "max": 60.0,
        "unit": "dB",
        "description": "发射衰减范围: 0-60 dB"
    },
    "channel": {
        "type": "int",
        "min": 1,
        "max": 16,
        "description": "干扰通道号: 1-16"
    },
    "center_freq_hz": {
        "type": "float",
        "min": 1000.0,
        "max": 18000.0,
        "unit": "MHz",
        "description": "中心频率范围: 1000-18000 MHz"
    },
    "bandwidth_hz": {
        "type": "float",
        "min": 0.1,
        "max": 1000.0,
        "unit": "MHz",
        "description": "干扰带宽范围: 0.1-1000 MHz"
    },
    "power_db": {
        "type": "float",
        "min": -10.0,
        "max": 50.0,
        "unit": "dB",
        "description": "干扰功率范围: -10-50 dB"
    },
    "sweep_step_hz": {
        "type": "float",
        "min": 0.1,
        "max": 1000.0,
        "unit": "MHz",
        "description": "扫频步进范围: 0.1-1000 MHz"
    },
    "dwell_time_us": {
        "type": "int",
        "min": 1,
        "max": 1000000,
        "unit": "微秒",
        "description": "驻留时间范围: 1-1000000 微秒"
    },
    "hopping_sweep_step_hz": {
        "type": "float",
        "min": 0.1,
        "max": 1000.0,
        "unit": "MHz",
        "description": "扫频步进范围: 0.1-1000 MHz"
    },
    "hopping_dwell_time_us": {
        "type": "int",
        "min": 1,
        "max": 1000000,
        "unit": "微秒",
        "description": "驻留时间范围: 1-1000000 微秒"
    },
    "target_lat": {
        "type": "float",
        "min": -90.0,
        "max": 90.0,
        "unit": "度",
        "description": "目标纬度范围: -90-90 度"
    },
    "target_lon": {
        "type": "float",
        "min": -180.0,
        "max": 180.0,
        "unit": "度",
        "description": "目标经度范围: -180-180 度"
    },
    "target_alt": {
        "type": "float",
        "min": 0.0,
        "max": 50000.0,
        "unit": "m",
        "description": "目标高度范围: 0-50000 m"
    },
    "snr": {
        "type": "float",
        "min": -100.0,
        "max": 100.0,
        "unit": "dB",
        "description": "信噪比范围: -100-100 dB"
    },
    "slice_length": {
        "type": "int",
        "min": 1,
        "max": 1000000,
        "unit": "微秒",
        "description": "切片长度范围: 1-1000000 微秒"
    },
    "receive_delay": {
        "type": "int",
        "min": 0,
        "max": 1000000,
        "unit": "微秒",
        "description": "转发时延范围: 0-1000000 微秒"
    },
    "emit_delay": {
        "type": "int",
        "min": 0,
        "max": 1000000,
        "unit": "微秒",
        "description": "发射转接收时延范围: 0-1000000 微秒"
    },
    "slice_interval": {
        "type": "int",
        "min": 1,
        "max": 1000000,
        "unit": "微秒",
        "description": "切片间隔范围: 1-1000000 微秒"
    },
    "repeated_times": {
        "type": "int",
        "min": 1,
        "max": 1000,
        "description": "复制次数范围: 1-1000"
    },
    "start_drag_distance": {
        "type": "int",
        "min": 0,
        "max": 1000000,
        "unit": "m",
        "description": "起始拖引距离范围: 0-1000000 m"
    },
    "stop_drag_distance": {
        "type": "int",
        "min": 0,
        "max": 1000000,
        "unit": "m",
        "description": "结束拖引距离范围: 0-1000000 m"
    },
    "start_ddsp_freq": {
        "type": "int",
        "min": -1000000,
        "max": 1000000,
        "unit": "Hz",
        "description": "起始多普勒频移范围: -1000000-1000000 Hz"
    },
    "stop_ddsp_freq": {
        "type": "int",
        "min": -1000000,
        "max": 1000000,
        "unit": "Hz",
        "description": "终止多普勒频移范围: -1000000-1000000 Hz"
    },
    "start_hold_time": {
        "type": "int",
        "min": 0,
        "max": 10000000,
        "unit": "ms",
        "description": "起始保持时间范围: 0-10000000 ms"
    },
    "stop_hold_time": {
        "type": "int",
        "min": 0,
        "max": 10000000,
        "unit": "ms",
        "description": "终止保持时间范围: 0-10000000 ms"
    },
    "drag_time": {
        "type": "int",
        "min": 0,
        "max": 10000000,
        "unit": "ms",
        "description": "拖引时间范围: 0-10000000 ms"
    },
    "jamming_frequency1": {
        "type": "int",
        "min": 0,
        "max": 18000000000,
        "unit": "Hz",
        "description": "干扰频率1范围: 0-18000000000 Hz"
    },
    "jamming_frequency2": {
        "type": "int",
        "min": 0,
        "max": 18000000000,
        "unit": "Hz",
        "description": "干扰频率2范围: 0-18000000000 Hz"
    },
    "digital_gain": {
        "type": "float",
        "min": -60.0,
        "max": 60.0,
        "unit": "dB",
        "description": "数字增益范围: -60-60 dB"
    },
    "digital_gain_method": {
        "type": "int",
        "min": 0,
        "max": 1,
        "description": "自动数字增益: 0-1"
    },
    "trigger_condition": {
        "type": "float",
        "min": -100.0,
        "max": 10.0,
        "unit": "dBm",
        "description": "触发条件范围: -100-10 dBm"
    },
    "ref_level": {
        "type": "float",
        "min": -100.0,
        "max": 10.0,
        "unit": "dBm",
        "description": "参考电平范围: -100-10 dBm"
    }
}

class TriggerConditionComboBox(QComboBox):
    """触发条件下拉框，用于表格单元格编辑"""
    
    def __init__(self, parent=None):
        super().__init__(parent)
        self.trigger_conditions = []
        self.load_trigger_conditions()
    
    def load_trigger_conditions(self):
        """加载触发条件"""
        trigger_conditions = load_trigger_conditions()
        self.trigger_conditions = trigger_conditions
        
        self.clear()
        self.addItem("默认", "default")
        for condition in trigger_conditions:
            self.addItem(condition["name"], condition["id"])
    
    def get_selected_condition_id(self):
        """获取选中的触发条件ID"""
        return self.currentData()
    
    def set_selected_condition_id(self, condition_id):
        """设置选中的触发条件ID"""
        for i in range(self.count()):
            if self.itemData(i) == condition_id:
                self.setCurrentIndex(i)
                break



def ensure_encapsulation_dir():
    if not os.path.exists(ENCAPSULATION_DIR):
        os.makedirs(ENCAPSULATION_DIR)


def load_response_strategies():
    try:
        if os.path.exists(RESPONSE_STRATEGY_FILE):
            with open(RESPONSE_STRATEGY_FILE, 'r', encoding='utf-8') as f:
                return json.load(f)
        return {}
    except Exception as e:
        print(f"加载响应策略文件失败: {e}")
        return {}


def save_response_strategies(strategies):
    try:
        with open(RESPONSE_STRATEGY_FILE, 'w', encoding='utf-8') as f:
            json.dump(strategies, f, ensure_ascii=False, indent=2)
        return True
    except Exception as e:
        print(f"保存响应策略文件失败: {e}")
        return False


def load_targeting_strategies():
    try:
        if os.path.exists(TARGETING_STRATEGY_FILE):
            with open(TARGETING_STRATEGY_FILE, 'r', encoding='utf-8') as f:
                return json.load(f)
        return {"strategies": []}
    except Exception as e:
        print(f"加载瞄准策略文件失败: {e}")
        return {"strategies": []}


def load_trigger_conditions():
    """加载触发条件配置"""
    trigger_conditions_file = os.path.join(os.path.dirname(RESPONSE_STRATEGY_FILE), "trigger_conditions.json")
    try:
        if os.path.exists(trigger_conditions_file):
            with open(trigger_conditions_file, 'r', encoding='utf-8') as f:
                data = json.load(f)
                return data.get("trigger_conditions", [])
        return []
    except Exception as e:
        print(f"加载触发条件配置失败: {e}")
        return []


def save_targeting_strategies(strategies):
    try:
        with open(TARGETING_STRATEGY_FILE, 'w', encoding='utf-8') as f:
            json.dump(strategies, f, ensure_ascii=False, indent=2)
        return True
    except Exception as e:
        print(f"保存瞄准策略文件失败: {e}")
        return False


class StrategyEncapsulationDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("策略封装配置")
        self.setModal(True)
        self.setMinimumSize(1100, 700)
        ensure_encapsulation_dir()
        self.current_config = None
        self.param_widgets = {}
        self.init_ui()
        self.load_encapsulation_list()

    def init_ui(self):
        main_layout = QVBoxLayout(self)
        main_layout.setSpacing(10)
        main_layout.setContentsMargins(10, 10, 10, 10)

        top_group = self.create_encapsulation_module()
        main_layout.addWidget(top_group, 4)

        middle_group = self.create_response_strategy_module()
        main_layout.addWidget(middle_group, 4)

        bottom_group = self.create_targeting_strategy_module()
        main_layout.addWidget(bottom_group, 1)

        button_layout = QHBoxLayout()
        button_layout.addStretch()

        self.save_btn = QPushButton("保存所有配置")
        self.save_btn.setStyleSheet("background-color: #4CAF50; color: white; font-weight: bold;")
        self.save_btn.clicked.connect(self.save_all_configs)
        button_layout.addWidget(self.save_btn)

        self.close_btn = QPushButton("关闭")
        self.close_btn.clicked.connect(self.accept)
        button_layout.addWidget(self.close_btn)

        main_layout.addLayout(button_layout)

    def create_encapsulation_module(self):
        group = QGroupBox("策略封装模块")
        group.setStyleSheet("font-weight: bold; font-size: 14px;")
        layout = QHBoxLayout(group)
        layout.setSpacing(10)

        left_panel = QWidget()
        left_layout = QVBoxLayout(left_panel)
        left_layout.setContentsMargins(0, 0, 0, 0)

        title_label = QLabel("封装配置列表")
        title_label.setStyleSheet("font-weight: bold; font-size: 13px;")
        left_layout.addWidget(title_label)

        self.encapsulation_list = QListWidget()
        self.encapsulation_list.setSelectionMode(QListWidget.SingleSelection)
        self.encapsulation_list.itemClicked.connect(self.on_encapsulation_selected)
        left_layout.addWidget(self.encapsulation_list)

        btn_layout = QHBoxLayout()
        self.new_encap_btn = QPushButton("新建")
        self.new_encap_btn.clicked.connect(self.create_new_encapsulation)
        btn_layout.addWidget(self.new_encap_btn)

        self.delete_encap_btn = QPushButton("删除")
        self.delete_encap_btn.clicked.connect(self.delete_encapsulation)
        btn_layout.addWidget(self.delete_encap_btn)

        self.load_encap_btn = QPushButton("刷新")
        self.load_encap_btn.clicked.connect(self.load_encapsulation_list)
        btn_layout.addWidget(self.load_encap_btn)

        left_layout.addLayout(btn_layout)
        layout.addWidget(left_panel, 1)

        right_panel = QWidget()
        right_layout = QVBoxLayout(right_panel)
        right_layout.setContentsMargins(0, 0, 0, 0)

        name_layout = QHBoxLayout()
        name_layout.addWidget(QLabel("封装名称:"))
        self.encap_name_edit = QLineEdit()
        self.encap_name_edit.setPlaceholderText("输入封装名称")
        self.encap_name_edit.textChanged.connect(self.on_name_changed)
        name_layout.addWidget(self.encap_name_edit)
        right_layout.addLayout(name_layout)

        type_layout = QHBoxLayout()
        type_layout.addWidget(QLabel("干扰机类型:"))
        self.jammer_type_combo = QComboBox()
        # 添加中文显示名称，存储英文值
        self.jammer_type_combo.addItem("雷达干扰机", "radar")
        self.jammer_type_combo.addItem("通信干扰机", "communication")
        self.jammer_type_combo.currentIndexChanged.connect(self.on_jammer_type_changed)
        type_layout.addWidget(self.jammer_type_combo)

        type_layout.addWidget(QLabel("干扰模式:"))
        self.mode_combo = QComboBox()
        self.mode_combo.currentIndexChanged.connect(self.on_mode_changed)
        type_layout.addWidget(self.mode_combo)
        type_layout.addStretch()
        right_layout.addLayout(type_layout)

        scroll_area = QScrollArea()
        scroll_area.setWidgetResizable(True)
        scroll_area.setFrameShape(QFrame.NoFrame)

        self.param_widget = QWidget()
        self.param_layout = QVBoxLayout(self.param_widget)
        self.param_layout.addWidget(QLabel("请选择或新建封装配置"))

        scroll_area.setWidget(self.param_widget)
        right_layout.addWidget(scroll_area)

        confirm_btn = QPushButton("确认保存")
        confirm_btn.setStyleSheet("background-color: #2196F3; color: white; font-weight: bold;")
        confirm_btn.clicked.connect(self.save_current_encapsulation)
        right_layout.addWidget(confirm_btn)

        layout.addWidget(right_panel, 2)

        return group

    def create_response_strategy_module(self):
        group = QGroupBox("目标响应策略模块")
        group.setStyleSheet("font-weight: bold; font-size: 14px;")
        layout = QHBoxLayout(group)
        layout.setSpacing(10)

        left_panel = QWidget()
        left_layout = QVBoxLayout(left_panel)
        left_layout.setContentsMargins(0, 0, 0, 0)

        title_label = QLabel("目标列表")
        title_label.setStyleSheet("font-weight: bold; font-size: 13px;")
        left_layout.addWidget(title_label)

        self.target_list = QListWidget()
        self.target_list.setSelectionMode(QListWidget.SingleSelection)
        self.target_list.itemClicked.connect(self.on_target_selected)
        left_layout.addWidget(self.target_list)

        btn_layout = QHBoxLayout()
        self.add_target_btn = QPushButton("添加目标")
        self.add_target_btn.clicked.connect(self.add_target)
        btn_layout.addWidget(self.add_target_btn)

        self.delete_target_btn = QPushButton("删除目标")
        self.delete_target_btn.clicked.connect(self.delete_target)
        btn_layout.addWidget(self.delete_target_btn)

        left_layout.addLayout(btn_layout)
        layout.addWidget(left_panel, 1)

        middle_panel = QWidget()
        middle_layout = QVBoxLayout(middle_panel)
        middle_layout.setContentsMargins(0, 0, 0, 0)

        title_label = QLabel("关联的响应策略封装")
        title_label.setStyleSheet("font-weight: bold; font-size: 13px;")
        middle_layout.addWidget(title_label)

        # 使用表格替代列表
        self.response_strategy_table = QTableWidget()
        self.response_strategy_table.setColumnCount(5)
        self.response_strategy_table.setHorizontalHeaderLabels(
            ["封装名称", "干扰机类型", "触发条件", "触发条件值1", "触发条件值2"]
        )
        self.response_strategy_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        
        # 设置表格为可编辑
        self.response_strategy_table.setEditTriggers(QTableWidget.DoubleClicked | QTableWidget.EditKeyPressed)
        
        # 添加表格单元格编辑完成的信号监听
        self.response_strategy_table.cellChanged.connect(self.on_table_cell_changed)
        
        # 添加表格单元格点击信号监听，用于更新触发条件描述
        self.response_strategy_table.cellClicked.connect(self.on_table_cell_clicked)
        
        # 存储触发条件下拉框的映射
        self.trigger_condition_combos = {}
        # 存储干扰机类型下拉框的映射
        self.jammer_type_combos = {}
        
        middle_layout.addWidget(self.response_strategy_table)
        
        # 添加触发条件描述显示区域
        description_group = QGroupBox("触发条件描述")
        description_group.setStyleSheet("font-weight: bold; font-size: 12px;")
        description_layout = QVBoxLayout(description_group)
        
        self.trigger_condition_description = QTextEdit()
        self.trigger_condition_description.setReadOnly(True)
        self.trigger_condition_description.setMaximumHeight(100)
        self.trigger_condition_description.setPlaceholderText("选择触发条件后显示描述信息")
        description_layout.addWidget(self.trigger_condition_description)
        
        middle_layout.addWidget(description_group)

        btn_layout2 = QHBoxLayout()
        self.add_response_btn = QPushButton("添加策略")
        self.add_response_btn.clicked.connect(self.add_response_strategy)
        btn_layout2.addWidget(self.add_response_btn)

        self.remove_response_btn = QPushButton("移除策略")
        self.remove_response_btn.clicked.connect(self.remove_response_strategy)
        btn_layout2.addWidget(self.remove_response_btn)

        middle_layout.addLayout(btn_layout2)
        layout.addWidget(middle_panel, 2)

        return group

    def _infer_jammer_type_from_encapsulation(self, encapsulation_name: str) -> str:
        """从封装配置文件中推断干扰机类型（用于保存时自动补全 jammer_type）"""
        if not encapsulation_name:
            return ""
        filepath = os.path.join(ENCAPSULATION_DIR, f"{encapsulation_name}.json")
        try:
            if os.path.exists(filepath):
                with open(filepath, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                return data.get("jammer_type", "")
        except Exception:
            return ""
        return ""

    def create_targeting_strategy_module(self):
        group = QGroupBox("瞄准策略模块")
        group.setStyleSheet("font-weight: bold; font-size: 14px;")
        layout = QVBoxLayout(group)
        layout.setSpacing(10)

        # 将策略类型和合并距离参数放在同一行
        options_layout = QHBoxLayout()
        options_layout.addWidget(QLabel("瞄准策略类型:"))

        self.targeting_type_combo = QComboBox()
        self.targeting_type_combo.addItems(["一对一瞄准", "多目标同时瞄准", "就近瞄准"])
        self.targeting_type_combo.currentIndexChanged.connect(self.on_targeting_type_changed)
        options_layout.addWidget(self.targeting_type_combo)

        options_layout.addSpacing(20)
        options_layout.addWidget(QLabel("合并距离阈值 (米):"))

        self.merge_distance_spinbox = QDoubleSpinBox()
        self.merge_distance_spinbox.setMinimum(100.0)
        self.merge_distance_spinbox.setMaximum(10000.0)
        self.merge_distance_spinbox.setValue(1000.0)
        self.merge_distance_spinbox.setSingleStep(100.0)
        self.merge_distance_spinbox.setDecimals(0)
        self.merge_distance_spinbox.setEnabled(False)  # 默认禁用，只在选中"多目标同时瞄准"时启用
        options_layout.addWidget(self.merge_distance_spinbox)
        options_layout.addStretch()
        layout.addLayout(options_layout)
        
        return group

    def load_encapsulation_list(self):
        self.encapsulation_list.clear()
        ensure_encapsulation_dir()
        try:
            # 只加载主目录下的策略 JSON 文件，不包含子目录
            for filename in os.listdir(ENCAPSULATION_DIR):
                filepath = os.path.join(ENCAPSULATION_DIR, filename)
                # 只处理文件，跳过目录
                if os.path.isfile(filepath) and filename.endswith('.json'):
                    name = filename[:-5]
                    self.encapsulation_list.addItem(name)
        except Exception as e:
            QMessageBox.warning(self, "错误", f"加载策略文件失败: {e}")

    def on_encapsulation_selected(self, item):
        name = item.text()
        # 只处理主目录下的文件
        filepath = os.path.join(ENCAPSULATION_DIR, f"{name}.json")
        
        try:
            if os.path.exists(filepath):
                with open(filepath, 'r', encoding='utf-8') as f:
                    self.current_config = json.load(f)
                self.display_config(name)
            else:
                QMessageBox.warning(self, "错误", f"文件不存在: {filepath}")
        except Exception as e:
            QMessageBox.warning(self, "错误", f"加载封装配置失败: {e}")

    def display_config(self, name):
        self.encap_name_edit.setText(name)
        if not self.current_config:
            return
        jammer_type = self.current_config.get("jammer_type", "radar")
        mode = self.current_config.get("mode", "suppress")
        params = self.current_config.get("params", {})

        # 设置干扰机类型
        for i in range(self.jammer_type_combo.count()):
            if self.jammer_type_combo.itemData(i) == jammer_type:
                self.jammer_type_combo.setCurrentIndex(i)
                break
        
        # 触发类型变更，重新加载模式列表
        self.on_jammer_type_changed(self.jammer_type_combo.currentIndex())
        
        # 查找并设置对应的模式
        for i in range(self.mode_combo.count()):
            if self.mode_combo.itemData(i) == mode:
                self.mode_combo.setCurrentIndex(i)
                break
        
        self.build_param_inputs(params)

    def create_new_encapsulation(self):
        name, ok = QInputDialog.getText(self, "新建封装", "请输入封装名称:")
        if ok and name.strip():
            if name.strip() in [self.encapsulation_list.item(i).text() for i in range(self.encapsulation_list.count())]:
                QMessageBox.warning(self, "警告", "该名称已存在")
                return
            self.current_config = {
                "jammer_type": "radar",
                "mode": "suppress",
                "params": {}
            }
            self.encap_name_edit.setText(name.strip())
            self.jammer_type_combo.setCurrentIndex(0)
            self.on_jammer_type_changed(0)
            self.param_widgets.clear()
            for i in reversed(range(self.param_layout.count())):
                widget = self.param_layout.itemAt(i).widget()
                if widget:
                    widget.deleteLater()
            self.param_layout.addWidget(QLabel("请配置参数后保存"))

    def delete_encapsulation(self):
        selected = self.encapsulation_list.currentItem()
        if not selected:
            QMessageBox.warning(self, "警告", "请选择要删除的封装")
            return
        name = selected.text()
        reply = QMessageBox.question(self, "确认", f"确定要删除封装 '{name}' 吗?", QMessageBox.Yes | QMessageBox.No)
        if reply == QMessageBox.Yes:
            filepath = os.path.join(ENCAPSULATION_DIR, f"{name}.json")
            if os.path.exists(filepath):
                os.remove(filepath)
            self.load_encapsulation_list()
            self.encap_name_edit.clear()
            self.current_config = None
            self.param_widgets.clear()
            for i in reversed(range(self.param_layout.count())):
                widget = self.param_layout.itemAt(i).widget()
                if widget:
                    widget.deleteLater()
            self.param_layout.addWidget(QLabel("请选择或新建封装配置"))

    def on_jammer_type_changed(self, index):
        jammer_type = self.jammer_type_combo.currentData()
        self.mode_combo.clear()
        if jammer_type == "radar":
            modes = RADAR_MODES
            mode_map = RADAR_MODE_CN
        else:
            modes = COMM_MODES
            mode_map = COMM_MODE_CN
        for mode in modes:
            # 使用中文名称显示
            cn_name = mode_map.get(mode, mode)
            self.mode_combo.addItem(cn_name)
            # 存储英文模式名称作为用户数据
            self.mode_combo.setItemData(self.mode_combo.count() - 1, mode)


    def on_mode_changed(self, index):
        jammer_type = self.jammer_type_combo.currentData()
        # 获取存储的英文模式名称
        mode = self.mode_combo.currentData()
        if jammer_type == "radar":
            default_params = RADAR_MODE_PARAMS.get(mode, {})
        else:
            default_params = COMM_MODE_PARAMS.get(mode, {})
        self.build_param_inputs(default_params)

    def hz_to_mhz(self, hz_value):
        """将Hz转换为MHz显示"""
        try:
            return str(float(hz_value) / 1e6)
        except (ValueError, TypeError):
            return str(hz_value)
    
    def mhz_to_hz(self, mhz_value):
        """将MHz转换回Hz保存"""
        try:
            return str(int(float(mhz_value) * 1e6))
        except (ValueError, TypeError):
            return str(mhz_value)

    def build_param_inputs(self, params):
        self.param_widgets.clear()
        for i in reversed(range(self.param_layout.count())):
            widget = self.param_layout.itemAt(i).widget()
            if widget:
                widget.deleteLater()

        if not params:
            self.param_layout.addWidget(QLabel("该模式无参数配置"))
            return

        form_layout = QFormLayout()
        for param_name, param_value in params.items():
            # 对于 jamming_type 参数，不显示在界面上，但仍然需要保存
            if param_name == "jamming_type":
                # 创建一个隐藏的输入框来存储 jamming_type 值
                hidden_input = QLineEdit(str(param_value))
                hidden_input.setVisible(False)
                self.param_widgets[param_name] = hidden_input
                continue
            
            display_name = PARAM_NAME_CN.get(param_name, param_name)
            label = QLabel(f"{display_name}:")
            
            # 获取验证规则
            validation_rule = PARAM_VALIDATION_RULES.get(param_name, {})
            
            if isinstance(param_value, bool):
                checkbox = QCheckBox()
                checkbox.setChecked(param_value)
                form_layout.addRow(label, checkbox)
                self.param_widgets[param_name] = checkbox
            elif isinstance(param_value, (int, float, str)):
                # 处理频率参数，转换为MHz显示
                if param_name in ['center_freq_hz', 'bandwidth_hz', 'sweep_step_hz']:
                    display_value = self.hz_to_mhz(param_value)
                else:
                    display_value = str(param_value)
                
                # 根据验证规则创建合适的输入控件
                if validation_rule:
                    if validation_rule["type"] == "int":
                        # 使用QSpinBox进行整数输入
                        spinbox = QSpinBox()
                        spinbox.setMinimum(int(validation_rule["min"]))
                        spinbox.setMaximum(int(validation_rule["max"]))
                        spinbox.setValue(int(float(display_value)))
                        spinbox.setSingleStep(1)
                        spinbox.setButtonSymbols(QSpinBox.NoButtons)
                        form_layout.addRow(label, spinbox)
                        self.param_widgets[param_name] = spinbox
                    elif validation_rule["type"] == "float":
                        # 使用QDoubleSpinBox进行浮点数输入
                        doublespinbox = QDoubleSpinBox()
                        doublespinbox.setMinimum(validation_rule["min"])
                        doublespinbox.setMaximum(validation_rule["max"])
                        doublespinbox.setValue(float(display_value))
                        doublespinbox.setSingleStep(0.1)
                        doublespinbox.setDecimals(2)
                        doublespinbox.setButtonSymbols(QDoubleSpinBox.NoButtons)
                        form_layout.addRow(label, doublespinbox)
                        self.param_widgets[param_name] = doublespinbox
                    else:
                        # 使用QLineEdit并添加验证器
                        input_widget = QLineEdit(display_value)
                        if validation_rule["type"] == "int":
                            validator = QIntValidator(int(validation_rule["min"]), int(validation_rule["max"]))
                            input_widget.setValidator(validator)
                        elif validation_rule["type"] == "float":
                            validator = QDoubleValidator(validation_rule["min"], validation_rule["max"], 2)
                            validator.setNotation(QDoubleValidator.StandardNotation)
                            input_widget.setValidator(validator)
                        form_layout.addRow(label, input_widget)
                        self.param_widgets[param_name] = input_widget
                else:
                    # 没有验证规则，使用普通QLineEdit
                    input_widget = QLineEdit(display_value)
                    form_layout.addRow(label, input_widget)
                    self.param_widgets[param_name] = input_widget
            else:
                input_widget = QLineEdit(str(param_value))
                form_layout.addRow(label, input_widget)
                self.param_widgets[param_name] = input_widget

        container = QWidget()
        container.setLayout(form_layout)
        self.param_layout.addWidget(container)

    def on_name_changed(self, name):
        pass

    def save_current_encapsulation(self):
        name = self.encap_name_edit.text().strip()
        if not name:
            QMessageBox.warning(self, "警告", "请输入封装名称")
            return

        jammer_type = self.jammer_type_combo.currentData()
        # 获取存储的英文模式名称
        mode = self.mode_combo.currentData()
        params = {}
        
        # 收集参数值
        for param_name, widget in self.param_widgets.items():
            if isinstance(widget, QCheckBox):
                params[param_name] = widget.isChecked()
            elif isinstance(widget, QLineEdit):
                text = widget.text().strip()
                try:
                    # 处理频率参数，从MHz转换回Hz保存
                    if param_name in ['center_freq_hz', 'bandwidth_hz', 'sweep_step_hz']:
                        params[param_name] = self.mhz_to_hz(text)
                    else:
                        if '.' in text:
                            params[param_name] = float(text)
                        else:
                            params[param_name] = int(text)
                except ValueError:
                    params[param_name] = text
            elif isinstance(widget, QSpinBox):
                params[param_name] = widget.value()
            elif isinstance(widget, QDoubleSpinBox):
                params[param_name] = widget.value()
        
        # 验证参数合理性
        validation_errors = self.validate_params(params, mode)
        if validation_errors:
            error_message = "参数验证失败:\n\n" + "\n".join(validation_errors)
            QMessageBox.warning(self, "参数错误", error_message)
            return

        config = {
            "jammer_type": jammer_type,
            "mode": mode,
            "params": params,
            "condition": {
                "type": "default",
                "values": []
            }
        }

        # 保存到主目录
        filepath = os.path.join(ENCAPSULATION_DIR, f"{name}.json")
        try:
            with open(filepath, 'w', encoding='utf-8') as f:
                json.dump(config, f, ensure_ascii=False, indent=2)
            QMessageBox.information(self, "成功", f"封装 '{name}' 保存成功")
            self.load_encapsulation_list()
        except Exception as e:
            QMessageBox.warning(self, "错误", f"保存失败: {e}")
    
    def validate_params(self, params, mode):
        """验证参数合理性
        
        参数:
        ----------
        params : dict
            参数字典
        mode : str
            干扰模式
            
        返回:
        ----------
        list
            错误信息列表，如果为空则表示验证通过
        """
        errors = []
        
        # 验证单个参数的范围
        for param_name, param_value in params.items():
            if param_name == "jamming_type":
                continue
                
            validation_rule = PARAM_VALIDATION_RULES.get(param_name)
            if not validation_rule:
                continue
                
            param_display_name = PARAM_NAME_CN.get(param_name, param_name)
            
            try:
                value = float(param_value)
                
                # 检查数值范围
                if value < validation_rule["min"] or value > validation_rule["max"]:
                    errors.append(f"{param_display_name}: {value} 超出范围 [{validation_rule['min']}, {validation_rule['max']}]")
                    
            except (ValueError, TypeError):
                errors.append(f"{param_display_name}: 无法解析值 '{param_value}'")
        
        # 验证参数之间的逻辑关系
        # 起始拖引距离必须小于等于结束拖引距离
        if "start_drag_distance" in params and "stop_drag_distance" in params:
            if params["start_drag_distance"] > params["stop_drag_distance"]:
                errors.append(f"起始拖引距离 ({params['start_drag_distance']}m) 必须小于等于结束拖引距离 ({params['stop_drag_distance']}m)")
        
        # 起始多普勒频移必须小于等于终止多普勒频移
        if "start_ddsp_freq" in params and "stop_ddsp_freq" in params:
            if params["start_ddsp_freq"] > params["stop_ddsp_freq"]:
                errors.append(f"起始多普勒频移 ({params['start_ddsp_freq']}Hz) 必须小于等于终止多普勒频移 ({params['stop_ddsp_freq']}Hz)")
        
        # 起始保持时间必须小于等于终止保持时间
        if "start_hold_time" in params and "stop_hold_time" in params:
            if params["start_hold_time"] > params["stop_hold_time"]:
                errors.append(f"起始保持时间 ({params['start_hold_time']}ms) 必须小于等于终止保持时间 ({params['stop_hold_time']}ms)")
        
        # 梳状谱子带步长必须小于等于子带间隔
        if "subband_step" in params and "subband_interval" in params:
            if params["subband_step"] > params["subband_interval"]:
                errors.append(f"梳状谱子带步长 ({params['subband_step']}MHz) 必须小于等于子带间隔 ({params['subband_interval']}MHz)")
        
        # 切片间隔必须大于等于切片长度
        if "slice_length" in params and "slice_interval" in params:
            if params["slice_length"] > params["slice_interval"]:
                errors.append(f"切片长度 ({params['slice_length']}us) 必须小于等于切片间隔 ({params['slice_interval']}us)")
        
        # 频率参数验证
        if "cf" in params and "bandwidth" in params:
            if params["bandwidth"] > params["cf"]:
                errors.append(f"带宽 ({params['bandwidth']}MHz) 不能大于中心频率 ({params['cf']}MHz)")
        
        if "center_freq_hz" in params and "bandwidth_hz" in params:
            if params["bandwidth_hz"] > params["center_freq_hz"]:
                errors.append(f"干扰带宽 ({params['bandwidth_hz']}MHz) 不能大于中心频率 ({params['center_freq_hz']}MHz)")
        
        return errors



    def load_response_strategies(self):
        self.target_list.clear()
        strategies = load_response_strategies()
        for target_name in strategies.keys():
            self.target_list.addItem(target_name)

    def on_target_selected(self, item):
        target_name = item.text()
        strategies = load_response_strategies()
        target_strategies = strategies.get(target_name, [])

        # 加载触发条件
        trigger_conditions = load_trigger_conditions()
        condition_map = {}
        for condition in trigger_conditions:
            condition_map[condition["id"]] = condition["name"]
        condition_map["default"] = "默认"

        self.response_strategy_table.setRowCount(0)
        self.trigger_condition_combos = {}
        # 移除 self.jammer_type_combos，因为干扰机类型现在是只读标签
        
        for i, strategy_info in enumerate(target_strategies):
            # 处理不同格式的策略信息
            if isinstance(strategy_info, dict):
                strategy_name = strategy_info.get('name', '')
                jammer_type = strategy_info.get('jammer_type', '')
                condition_id = strategy_info.get('condition', 'default')
                condition_name = condition_map.get(condition_id, condition_id)
                trigger_value1 = strategy_info.get('trigger_value1', '')
                trigger_value2 = strategy_info.get('trigger_value2', '')
            else:
                # 兼容旧格式
                strategy_name = strategy_info
                jammer_type = ""
                condition_name = '默认'
                condition_id = 'default'  # 添加这一行，设置默认的 condition_id
                trigger_value1 = ''
                trigger_value2 = ''

            # 如果缺少 jammer_type，保存时自动补全：从封装配置推断
            if not jammer_type and strategy_name:
                inferred_type = self._infer_jammer_type_from_encapsulation(strategy_name)
                if inferred_type:
                    jammer_type = inferred_type
                    if isinstance(strategy_info, dict):
                        strategy_info['jammer_type'] = inferred_type
                    else:
                        # 将旧字符串格式升级为 dict 格式
                        strategy_info = {
                            'name': strategy_name,
                            'jammer_type': inferred_type,
                            'condition': condition_id,
                            'trigger_value1': trigger_value1,
                            'trigger_value2': trigger_value2
                        }
                        target_strategies[i] = strategy_info
            
            self.response_strategy_table.insertRow(i)
            self.response_strategy_table.setItem(i, 0, QTableWidgetItem(strategy_name))

            # 干扰机类型显示为只读标签（根据封装配置自动推断，不允许用户修改）
            jammer_type_display = {
                "radar": "🎯 雷达干扰机",
                "communication": "📡 通信干扰机",
                "": "（自动推断）"
            }.get(jammer_type, jammer_type)
            
            jammer_type_label = QTableWidgetItem(jammer_type_display)
            jammer_type_label.setFlags(jammer_type_label.flags() & ~Qt.ItemIsEditable)  # 设置为只读
            self.response_strategy_table.setItem(i, 1, jammer_type_label)

            # 为触发条件列创建下拉框
            trigger_combo = TriggerConditionComboBox()
            trigger_combo.set_selected_condition_id(condition_id)
            # 添加信号监听，当下拉框值改变时自动保存
            trigger_combo.currentIndexChanged.connect(lambda index, row=i: self.on_trigger_condition_changed(row))
            self.response_strategy_table.setCellWidget(i, 2, trigger_combo)
            self.trigger_condition_combos[i] = trigger_combo

            self.response_strategy_table.setItem(i, 3, QTableWidgetItem(str(trigger_value1)))
            self.response_strategy_table.setItem(i, 4, QTableWidgetItem(str(trigger_value2)))

        # 若自动补全过 jammer_type，则保存一次，避免下次仍缺字段
        strategies[target_name] = target_strategies
        save_response_strategies(strategies)

    def update_trigger_condition_description(self, condition_id):
        """更新触发条件描述显示"""
        trigger_conditions = load_trigger_conditions()
        
        # 查找对应的触发条件
        description = ""
        for condition in trigger_conditions:
            if condition["id"] == condition_id:
                description = f"触发条件名称: {condition['name']}\n"
                description += f"描述: {condition['description']}\n"
                
                # 添加参数信息
                if "parameters" in condition and condition["parameters"]:
                    description += "\n参数说明:\n"
                    for param in condition["parameters"]:
                        param_name = param.get("display_name", param.get("name", ""))
                        param_desc = param.get("description", "")
                        param_type = param.get("type", "")
                        param_unit = param.get("unit", "")
                        default_value = param.get("default_value", "")
                        
                        description += f"  - {param_name} ({param_type}"
                        if param_unit:
                            description += f", 单位: {param_unit}"
                        description += ")\n"
                        if param_desc:
                            description += f"    {param_desc}\n"
                        if default_value != "":
                            description += f"    默认值: {default_value}\n"
                break
        
        if condition_id == "default":
            description = "默认触发条件\n不使用任何特定触发条件，直接执行干扰策略。"
        
        self.trigger_condition_description.setText(description)

    def on_trigger_condition_changed(self, row):
        """触发条件下拉框值改变时的处理"""
        target_item = self.target_list.currentItem()
        if not target_item:
            return
        
        target_name = target_item.text()
        strategies = load_response_strategies()
        target_strategies = strategies.get(target_name, [])
        
        if 0 <= row < len(target_strategies):
            # 获取当前行的触发条件下拉框
            trigger_combo = self.trigger_condition_combos.get(row)
            if trigger_combo:
                # 检查是否是旧格式的字符串，如果是则转换为新的字典格式
                if isinstance(target_strategies[row], str):
                    strategy_name = target_strategies[row]
                    target_strategies[row] = {
                        'name': strategy_name,
                        'jammer_type': self._infer_jammer_type_from_encapsulation(strategy_name),
                        'condition': 'default',
                        'trigger_value1': '',
                        'trigger_value2': ''
                    }
                
                # 更新触发条件ID
                condition_id = trigger_combo.get_selected_condition_id()
                target_strategies[row]['condition'] = condition_id
                
                # 加载触发条件配置
                trigger_conditions = load_trigger_conditions()
                
                # 找到对应的触发条件
                current_condition = None
                for condition in trigger_conditions:
                    if condition['id'] == condition_id:
                        current_condition = condition
                        break
                
                # 填充默认参数值
                default_values = ['', '']
                if current_condition and 'parameters' in current_condition:
                    for i, param in enumerate(current_condition['parameters']):
                        if i < 2:  # 最多两个参数
                            default_value = param.get('default_value', '')
                            default_values[i] = str(default_value)
                
                # 更新表格中的触发条件值
                self.response_strategy_table.setItem(row, 3, QTableWidgetItem(default_values[0]))
                self.response_strategy_table.setItem(row, 4, QTableWidgetItem(default_values[1]))
                
                # 更新策略中的触发条件值
                target_strategies[row]['trigger_value1'] = default_values[0]
                target_strategies[row]['trigger_value2'] = default_values[1]
                
                # 更新触发条件描述显示
                self.update_trigger_condition_description(condition_id)
                
                # 保存到文件
                strategies[target_name] = target_strategies
                save_response_strategies(strategies)
    
    def on_table_cell_clicked(self, row, column):
        """表格单元格点击时的处理"""
        if column == 2:  # 点击触发条件列
            trigger_combo = self.trigger_condition_combos.get(row)
            if trigger_combo:
                # 更新触发条件描述显示
                self.update_trigger_condition_description(trigger_combo.get_selected_condition_id())
    
    def on_table_cell_changed(self, row, column):
        """表格单元格编辑完成时的处理"""
        print(f"[DEBUG] on_table_cell_changed called: row={row}, column={column}")
        target_item = self.target_list.currentItem()
        if not target_item:
            print(f"[DEBUG] No target item selected")
            return
        
        target_name = target_item.text()
        strategies = load_response_strategies()
        target_strategies = strategies.get(target_name, [])
        
        if 0 <= row < len(target_strategies):
            # 获取编辑后的单元格内容
            item = self.response_strategy_table.item(row, column)
            if item:
                print(f"[DEBUG] Cell text: {item.text()}, column={column}")
                # 检查是否是旧格式的字符串，如果是则转换为新的字典格式
                if isinstance(target_strategies[row], str):
                    strategy_name = target_strategies[row]
                    target_strategies[row] = {
                        'name': strategy_name,
                        'jammer_type': self._infer_jammer_type_from_encapsulation(strategy_name),
                        'condition': 'default',
                        'trigger_value1': '',
                        'trigger_value2': ''
                    }
                
                # 根据列号更新对应的字段
                if column == 0:  # 封装名称被修改，自动更新 jammer_type
                    new_name = item.text().strip()
                    target_strategies[row]['name'] = new_name
                    inferred_type = self._infer_jammer_type_from_encapsulation(new_name)
                    if inferred_type:
                        target_strategies[row]['jammer_type'] = inferred_type
                elif column == 3:  # 触发条件值1
                    new_value = item.text().strip()
                    print(f"[DEBUG] Trigger value 1 changed: {new_value}")
                    # 验证触发条件值
                    if not self.validate_trigger_value(row, 0, new_value):
                        print(f"[DEBUG] Validation failed for trigger value 1")
                        # 验证失败，恢复原值
                        original_value = target_strategies[row].get('trigger_value1', '')
                        item.setText(str(original_value))
                        return
                    target_strategies[row]['trigger_value1'] = new_value
                elif column == 4:  # 触发条件值2
                    new_value = item.text().strip()
                    print(f"[DEBUG] Trigger value 2 changed: {new_value}")
                    # 验证触发条件值
                    if not self.validate_trigger_value(row, 1, new_value):
                        print(f"[DEBUG] Validation failed for trigger value 2")
                        # 验证失败，恢复原值
                        original_value = target_strategies[row].get('trigger_value2', '')
                        item.setText(str(original_value))
                        return
                    target_strategies[row]['trigger_value2'] = new_value
                
                # 保存到文件
                strategies[target_name] = target_strategies
                save_response_strategies(strategies)
                self._reload_strategies_in_engines()  # 热更新策略配置
                print(f"[DEBUG] Strategy saved successfully")
    
    def validate_trigger_value(self, row, value_index, new_value):
        """验证触发条件值是否合理
        
        参数:
        ----------
        row : int
            表格行号
        value_index : int
            值索引 (0: 触发条件值1, 1: 触发条件值2)
        new_value : str
            新输入的值
            
        返回:
        ----------
        bool
            验证是否通过
        """
        print(f"[DEBUG] validate_trigger_value called: row={row}, value_index={value_index}, new_value={new_value}")
        
        # 从trigger_condition_combos字典中获取触发条件下拉框
        trigger_combo = self.trigger_condition_combos.get(row)
        if not trigger_combo:
            print(f"[DEBUG] No trigger combo found for row {row}")
            return True
        
        # 获取当前触发条件ID
        condition_id = trigger_combo.get_selected_condition_id()
        print(f"[DEBUG] Current condition ID: {condition_id}")
        
        # 如果是默认条件，不需要验证
        if condition_id == "default":
            print(f"[DEBUG] Default condition, skipping validation")
            return True
        
        # 加载触发条件配置
        trigger_conditions = load_trigger_conditions()
        print(f"[DEBUG] Loaded {len(trigger_conditions)} trigger conditions")
        
        # 找到对应的触发条件
        current_condition = None
        for condition in trigger_conditions:
            if condition['id'] == condition_id:
                current_condition = condition
                break
        
        if not current_condition:
            print(f"[DEBUG] Condition not found for ID: {condition_id}")
            return True
        
        # 验证值是否为空
        if not new_value:
            print(f"[DEBUG] New value is empty, skipping validation")
            return True
        
        # 验证值是否为数字
        try:
            value = float(new_value)
            print(f"[DEBUG] Converted value: {value}")
        except ValueError:
            print(f"[DEBUG] Value is not a number: {new_value}")
            QMessageBox.warning(self, "输入错误", "触发条件值必须是数字")
            return False
        
        # 获取对应的参数配置
        parameters = current_condition.get('parameters', [])
        print(f"[DEBUG] Found {len(parameters)} parameters")
        if 0 <= value_index < len(parameters):
            param = parameters[value_index]
            min_value = param.get('min_value', None)
            max_value = param.get('max_value', None)
            print(f"[DEBUG] Parameter: {param.get('display_name', param.get('name', ''))}, min={min_value}, max={max_value}")
            
            # 验证值是否在范围内
            if min_value is not None and value < min_value:
                print(f"[DEBUG] Value {value} < min {min_value}")
                QMessageBox.warning(self, "输入错误", 
                    f"{param.get('display_name', param.get('name', ''))} 不能小于 {min_value}{param.get('unit', '')}")
                return False
            
            if max_value is not None and value > max_value:
                print(f"[DEBUG] Value {value} > max {max_value}")
                QMessageBox.warning(self, "输入错误", 
                    f"{param.get('display_name', param.get('name', ''))} 不能大于 {max_value}{param.get('unit', '')}")
                return False
        
        print(f"[DEBUG] Validation passed")
        return True

    def add_target(self):
        name, ok = QInputDialog.getText(self, "添加目标", "请输入目标名称:")
        if ok and name.strip():
            strategies = load_response_strategies()
            if name.strip() in strategies:
                QMessageBox.warning(self, "警告", "该目标已存在")
                return
            strategies[name.strip()] = []
            save_response_strategies(strategies)
            self._reload_strategies_in_engines()  # 热更新策略配置
            self.load_response_strategies()
            self.target_list.setCurrentRow(self.target_list.count() - 1)

    def delete_target(self):
        selected = self.target_list.currentItem()
        if not selected:
            QMessageBox.warning(self, "警告", "请选择要删除的目标")
            return
        target_name = selected.text()
        reply = QMessageBox.question(self, "确认", f"确定要删除目标 '{target_name}' 吗?", QMessageBox.Yes | QMessageBox.No)
        if reply == QMessageBox.Yes:
            strategies = load_response_strategies()
            if target_name in strategies:
                del strategies[target_name]
                save_response_strategies(strategies)
                self._reload_strategies_in_engines()  # 热更新策略配置
                self.load_response_strategies()

    def add_response_strategy(self):
        target_item = self.target_list.currentItem()
        if not target_item:
            QMessageBox.warning(self, "警告", "请先选择目标")
            return

        # 动态弹出可用封装选择列表框
        from PyQt5.QtWidgets import QDialog, QVBoxLayout, QListWidget, QPushButton, QHBoxLayout, QLabel, QComboBox, QFormLayout
        
        dialog = QDialog(self)
        dialog.setWindowTitle("选择策略封装和触发条件")
        dialog.setMinimumSize(500, 400)
        
        layout = QVBoxLayout(dialog)
        
        label = QLabel("可用的策略封装:")
        layout.addWidget(label)
        
        # 加载可用的封装列表
        encapsulation_list = QListWidget()
        encapsulation_list.setSelectionMode(QListWidget.MultiSelection)
        
        # 加载所有封装配置
        ensure_encapsulation_dir()
        for filename in os.listdir(ENCAPSULATION_DIR):
            if filename.endswith('.json'):
                name = filename[:-5]
                encapsulation_list.addItem(name)
        
        layout.addWidget(encapsulation_list)
        
        # 添加触发条件选择
        condition_label = QLabel("触发条件:")
        layout.addWidget(condition_label)
        
        condition_layout = QFormLayout()
        
        # 加载触发条件
        trigger_conditions = load_trigger_conditions()
        
        # 触发条件下拉框
        condition_combo = QComboBox()
        condition_combo.addItem("默认", "default")
        for condition in trigger_conditions:
            condition_combo.addItem(condition["name"], condition["id"])
        
        condition_layout.addRow("选择条件:", condition_combo)
        
        # 添加触发条件描述显示区域
        condition_description = QTextEdit()
        condition_description.setReadOnly(True)
        condition_description.setMaximumHeight(120)
        condition_description.setPlaceholderText("选择触发条件后显示描述信息")
        condition_layout.addRow("描述:", condition_description)
        
        # 定义更新描述的函数
        def update_condition_description():
            condition_id = condition_combo.currentData()
            description = ""
            for condition in trigger_conditions:
                if condition["id"] == condition_id:
                    description = f"{condition['description']}\n\n"
                    # 添加参数信息
                    if "parameters" in condition and condition["parameters"]:
                        description += "参数说明:\n"
                        for param in condition["parameters"]:
                            param_name = param.get("display_name", param.get("name", ""))
                            param_desc = param.get("description", "")
                            param_type = param.get("type", "")
                            param_unit = param.get("unit", "")
                            default_value = param.get("default_value", "")
                            
                            description += f"  - {param_name} ({param_type}"
                            if param_unit:
                                description += f", 单位: {param_unit}"
                            description += ")\n"
                            if param_desc:
                                description += f"    {param_desc}\n"
                            if default_value != "":
                                description += f"    默认值: {default_value}\n"
                    break
            
            if condition_id == "default":
                description = "默认触发条件\n不使用任何特定触发条件，直接执行干扰策略。"
            
            condition_description.setText(description)
        
        # 连接下拉框的值改变信号
        condition_combo.currentIndexChanged.connect(update_condition_description)
        
        # 初始化显示默认描述
        update_condition_description()
        
        # 触发条件参数输入
        param1_label = QLabel("参数1:")
        param1_input = QLineEdit()
        param1_input.setPlaceholderText("请输入参数1")
        condition_layout.addRow(param1_label, param1_input)
        
        param2_label = QLabel("参数2:")
        param2_input = QLineEdit()
        param2_input.setPlaceholderText("请输入参数2")
        condition_layout.addRow(param2_label, param2_input)
        
        layout.addLayout(condition_layout)
        
        btn_layout = QHBoxLayout()
        ok_btn = QPushButton("确定")
        cancel_btn = QPushButton("取消")
        
        btn_layout.addWidget(ok_btn)
        btn_layout.addWidget(cancel_btn)
        layout.addLayout(btn_layout)
        
        # 存储选择结果
        selected_encapsulations = []
        selected_condition = "default"
        trigger_value1 = ""
        trigger_value2 = ""
        
        def on_ok():
            nonlocal selected_encapsulations, selected_condition, trigger_value1, trigger_value2
            selected_encapsulations = [item.text() for item in encapsulation_list.selectedItems()]
            selected_condition = condition_combo.currentData()
            trigger_value1 = param1_input.text().strip()
            trigger_value2 = param2_input.text().strip()
            dialog.accept()
        
        def on_cancel():
            dialog.reject()
        
        ok_btn.clicked.connect(on_ok)
        cancel_btn.clicked.connect(on_cancel)
        
        if dialog.exec_() == QDialog.Accepted:
            if not selected_encapsulations:
                QMessageBox.warning(self, "警告", "请选择要添加的策略封装")
                return
            
            target_name = target_item.text()
            strategies = load_response_strategies()

            for strategy_name in selected_encapsulations:
                # 检查是否已存在
                existing_strategies = strategies.get(target_name, [])
                exists = False
                for strategy in existing_strategies:
                    if isinstance(strategy, dict) and strategy.get('name') == strategy_name:
                        exists = True
                        break
                    elif isinstance(strategy, str) and strategy == strategy_name:
                        exists = True
                        break
                
                if not exists:
                    if target_name not in strategies:
                        strategies[target_name] = []
                    # 添加新格式的策略信息
                    inferred_type = self._infer_jammer_type_from_encapsulation(strategy_name)
                    strategies[target_name].append({
                        'name': strategy_name,
                        'jammer_type': inferred_type,
                        'condition': selected_condition,
                        'trigger_value1': trigger_value1,
                        'trigger_value2': trigger_value2
                    })

            save_response_strategies(strategies)
            self._reload_strategies_in_engines()  # 热更新策略配置
            self.on_target_selected(target_item)

    def remove_response_strategy(self):
        selected_rows = set()
        for item in self.response_strategy_table.selectedItems():
            selected_rows.add(item.row())
        
        if not selected_rows:
            QMessageBox.warning(self, "警告", "请选择要移除的策略")
            return
        
        target_item = self.target_list.currentItem()
        if not target_item:
            return

        target_name = target_item.text()
        strategies = load_response_strategies()
        target_strategies = strategies.get(target_name, [])

        # 按行号从大到小排序，避免删除时索引变化
        for row in sorted(selected_rows, reverse=True):
            if 0 <= row < len(target_strategies):
                del target_strategies[row]

        strategies[target_name] = target_strategies
        save_response_strategies(strategies)
        self._reload_strategies_in_engines()  # 热更新策略配置
        self.on_target_selected(target_item)

    def load_targeting_strategies(self):
        self.strategy_list.clear()
        data = load_targeting_strategies()
        strategies = data.get("strategies", [])

        for i, strategy in enumerate(strategies):
            item = QListWidgetItem()
            strategy_type = "一对一" if strategy.get("strategy_type", 0) == 0 else "多目标"
            item_text = f"{strategy.get('name', '')} | 目标: {strategy.get('target', '')} | 优先级: {strategy.get('priority', 0)} | 类型: {strategy_type} | 启用: {'是' if strategy.get('enabled', True) else '否'}"
            item.setText(item_text)
            item.setData(Qt.UserRole, strategy)
            if strategy.get("enabled", True):
                item.setForeground(QColor("green"))
            else:
                item.setForeground(QColor("red"))
            self.strategy_list.addItem(item)

    def delete_strategy_by_index(self, row):
        data = load_targeting_strategies()
        strategies = data.get("strategies", [])
        if 0 <= row < len(strategies):
            name = strategies[row].get("name", "")
            reply = QMessageBox.question(self, "确认", f"确定要删除策略 '{name}' 吗?", QMessageBox.Yes | QMessageBox.No)
            if reply == QMessageBox.Yes:
                del strategies[row]
                data["strategies"] = strategies
                save_targeting_strategies(data)
                self.load_targeting_strategies()

    def on_targeting_type_changed(self, index):
        """瞄准策略类型改变时的处理"""
        # 只在选中"多目标同时瞄准"时启用合并距离输入框
        is_merge_strategy = (self.targeting_type_combo.currentText() == "多目标同时瞄准")
        self.merge_distance_spinbox.setEnabled(is_merge_strategy)

    def add_targeting_strategy(self):
        name, ok1 = QInputDialog.getText(self, "添加策略", "请输入策略名称:")
        if not ok1 or not name.strip():
            return

        target, ok2 = QInputDialog.getText(self, "添加策略", "请输入目标名称:")
        if not ok2 or not target.strip():
            return

        priority, ok3 = QInputDialog.getInt(self, "添加策略", "请输入优先级:", 0, 0, 100)
        if not ok3:
            return

        data = load_targeting_strategies()
        strategies = data.get("strategies", [])

        strategies.append({
            "name": name.strip(),
            "target": target.strip(),
            "priority": priority,
            "enabled": True,
            "strategy_type": self.targeting_type_combo.currentIndex()
        })

        data["strategies"] = sorted(strategies, key=lambda x: x.get("priority", 0))
        save_targeting_strategies(data)
        self.load_targeting_strategies()

    def delete_targeting_strategy(self):
        selected_items = self.strategy_list.selectedItems()

        if not selected_items:
            QMessageBox.warning(self, "警告", "请选择要删除的策略")
            return

        reply = QMessageBox.question(self, "确认", f"确定要删除选中的 {len(selected_items)} 个策略吗?", QMessageBox.Yes | QMessageBox.No)
        if reply == QMessageBox.Yes:
            data = load_targeting_strategies()
            strategies = data.get("strategies", [])
            selected_names = [item.text().split(" | ")[0] for item in selected_items]
            new_strategies = [s for s in strategies if s.get("name", "") not in selected_names]
            data["strategies"] = new_strategies
            save_targeting_strategies(data)
            self.load_targeting_strategies()

    def save_all_configs(self):
        """保存所有配置，包括瞄准策略"""
        try:
            # 读取当前的 jammers_config.json
            jammers_config_path = os.path.join(WRITABLE_DIR, "jammers_config.json")
            if os.path.exists(jammers_config_path):
                with open(jammers_config_path, 'r', encoding='utf-8') as f:
                    config = json.load(f)
            else:
                config = {"jammers": []}
            
            # 更新瞄准策略配置
            strategy_type = self.targeting_type_combo.currentText()
            merge_distance = self.merge_distance_spinbox.value()
            
            # 将UI中的策略类型转换为代码中的策略类型
            strategy_type_map = {
                "一对一瞄准": "closest",
                "多目标同时瞄准": "merge",
                "就近瞄准": "nearest"
            }
            
            config["targeting_strategy"] = {
                "strategy_type": strategy_type_map.get(strategy_type, "closest"),
                "merge_distance": merge_distance
            }
            
            # 保存回文件
            with open(jammers_config_path, 'w', encoding='utf-8') as f:
                json.dump(config, f, ensure_ascii=False, indent=4)
            
            # 热更新引擎中的瞄准策略
            self._reload_targeting_strategy_in_engine(strategy_type_map.get(strategy_type, "closest"), merge_distance)
            
            QMessageBox.information(self, "成功", "所有配置已保存\n\n瞄准策略:\n"
                                   f"  类型: {strategy_type}\n"
                                   f"  合并距离: {merge_distance}m")
        except Exception as e:
            QMessageBox.warning(self, "错误", f"保存配置失败: {e}")

    def showEvent(self, event):
        super().showEvent(event)
        self.load_encapsulation_list()
        self.load_response_strategies()
        self._load_targeting_strategy_to_ui()
    
    def _load_targeting_strategy_to_ui(self):
        """从配置文件读取瞄准策略并显示到UI"""
        try:
            jammers_config_path = os.path.join(WRITABLE_DIR, "jammers_config.json")
            if os.path.exists(jammers_config_path):
                with open(jammers_config_path, 'r', encoding='utf-8') as f:
                    config = json.load(f)
                targeting_config = config.get("targeting_strategy", {})
                strategy_type_code = targeting_config.get("strategy_type", "closest")
                merge_distance = targeting_config.get("merge_distance", 1000.0)
                
                # 将代码策略类型映射回UI显示名称
                strategy_type_map_reverse = {
                    "closest": "一对一瞄准",
                    "merge": "多目标同时瞄准",
                    "nearest": "就近瞄准"
                }
                display_name = strategy_type_map_reverse.get(strategy_type_code, "一对一瞄准")
                
                # 设置下拉框
                idx = self.targeting_type_combo.findText(display_name)
                if idx >= 0:
                    self.targeting_type_combo.setCurrentIndex(idx)
                
                # 设置合并距离
                self.merge_distance_spinbox.setValue(float(merge_distance))
        except Exception as e:
            pass  # 静默忽略，使用默认值
    
    def _reload_strategies_in_engines(self):
        """热更新策略配置到运行中的引擎（StrategyEngine 和 StrategyExecutor）"""
        try:
            import sys
            for widget in sys.modules.get('__main__', type('', (), {'__dict__': {}})).__dict__.values():
                if isinstance(widget, type) and hasattr(widget, 'strategy_engine'):
                    if hasattr(widget.strategy_engine, 'reload_target_response_strategies'):
                        widget.strategy_engine.reload_target_response_strategies()
                        print("✅ StrategyEngine 策略配置已热更新")
                    if hasattr(widget, 'strategy_executor') and hasattr(widget.strategy_executor, 'reload_target_response_strategies'):
                        widget.strategy_executor.reload_target_response_strategies()
                        print("✅ StrategyExecutor 策略配置已热更新")
                    break
        except Exception as e:
            pass
    
    def _reload_targeting_strategy_in_engine(self, strategy_type: str, merge_distance: float):
        """热更新瞄准策略到运行中的引擎"""
        try:
            from PyQt5.QtWidgets import QApplication
            for widget in QApplication.topLevelWidgets():
                # 查找 MainWindow 实例（有 strategy_engine 属性）
                if hasattr(widget, 'strategy_engine') and hasattr(widget.strategy_engine, 'targeting_strategy'):
                    widget.strategy_engine.targeting_strategy = strategy_type
                    widget.strategy_engine.merge_distance = merge_distance
                    print(f"✅ 瞄准策略已热更新: 类型={strategy_type}, 合并距离={merge_distance}m")
                    return
                # 也检查 jammer_controller
                if hasattr(widget, 'jammer_controller') and hasattr(widget.jammer_controller, 'strategy_engine'):
                    se = widget.jammer_controller.strategy_engine
                    if hasattr(se, 'targeting_strategy'):
                        se.targeting_strategy = strategy_type
                        se.merge_distance = merge_distance
                        print(f"✅ 瞄准策略已热更新(via controller): 类型={strategy_type}, 合并距离={merge_distance}m")
                        return
        except Exception as e:
            print(f"热更新瞄准策略失败: {e}")


if __name__ == "__main__":
    """直接运行对话框"""
    app = QApplication(sys.argv)
    dialog = StrategyEncapsulationDialog()
    dialog.show()
    sys.exit(app.exec_())
