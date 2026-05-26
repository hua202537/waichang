# main_window_fixed.py
import sys
import json
import logging
import math
import os

import app_paths
import numpy as np
from datetime import datetime

os.environ['QT_QPA_PLATFORM_PLUGIN_PATH'] = os.path.join(app_paths.BUNDLED_DIR, 'bin', 'platforms')
import matplotlib
matplotlib.use('Qt5Agg')
import matplotlib.pyplot as plt
from matplotlib.backends.backend_qt5agg import FigureCanvasQTAgg as FigureCanvas
from matplotlib.figure import Figure
from matplotlib.patches import Wedge, Circle
from matplotlib.collections import PatchCollection

plt.rcParams['font.sans-serif'] = ['SimHei', 'Microsoft YaHei', 'DejaVu Sans']
plt.rcParams['axes.unicode_minus'] = False

from PyQt5.QtWidgets import (QApplication, QMainWindow, QWidget, QVBoxLayout, 
                              QHBoxLayout, QGridLayout, QLabel, QLineEdit, 
                              QPushButton, QGroupBox, QTextEdit, QCheckBox,
                              QMessageBox, QDoubleSpinBox, QScrollArea,
                              QFrame, QTabWidget, QTableWidget, QTableWidgetItem, 
                              QHeaderView, QDialog, QFormLayout, QComboBox, QSizePolicy,
                              QAbstractItemView)

# 配置日志级别为INFO，确保干扰机控制决策日志能够输出
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    datefmt='%Y-%m-%d %H:%M:%S'
)
logger = logging.getLogger(__name__)
from radar_ctl.radar_dialog import RadarStrategyDialog
from comm_nav_ctl.communication_jammer_dialog import CommunicationJammerDialog
from jamming_strategy_dialog import JammingStrategyDialog
from strategy_encapsulation_dialog import StrategyEncapsulationDialog
from PyQt5.QtCore import Qt, QTimer, QThread, pyqtSignal, pyqtSlot
from PyQt5.QtGui import QFont, QColor

from strategy_engine import StrategyEngine, JammerPosition, ControlCommand
from mqtt_client import MQTTClient
from radar_ctl.radar_controller import RadarStrategies
from radar_ctl.radar_dialog import RadarStrategyDialog
from jammer_connection_manager import JammerConnectionManager
from jammer_controller import JammerController

class AddJammerDialog(QDialog):
    """添加干扰机对话框"""
    
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("添加干扰机")
        self.setModal(True)
        self.setStyleSheet("""
            QDialog {
                background-color: #f5f5f5;
                border-radius: 8px;
            }
            QLabel {
                font-size: 12px;
                font-weight: 500;
                color: #333333;
            }
            QLineEdit, QComboBox, QDoubleSpinBox {
                background-color: white;
                border: 1px solid #dddddd;
                border-radius: 4px;
                padding: 6px 10px;
                font-size: 12px;
                color: #333333;
            }
            QLineEdit:focus, QComboBox:focus, QDoubleSpinBox:focus {
                border-color: #4CAF50;
                outline: none;
            }
            QPushButton {
                background-color: #4CAF50;
                color: white;
                border: none;
                border-radius: 4px;
                padding: 8px 16px;
                font-size: 12px;
                font-weight: 500;
            }
            QPushButton:hover {
                background-color: #45a049;
            }
            QPushButton#cancel_btn {
                background-color: #999999;
            }
            QPushButton#cancel_btn:hover {
                background-color: #777777;
            }
            QCheckBox {
                spacing: 5px;
            }
            QCheckBox::indicator {
                width: 18px;
                height: 18px;
                border: 1px solid #dddddd;
                border-radius: 3px;
                background-color: white;
            }
            QCheckBox::indicator:checked {
                background-color: #4CAF50;
                border-color: #4CAF50;
            }
            QCheckBox::indicator:checked::after {
                content: "";
                position: absolute;
                width: 5px;
                height: 9px;
                border: 2px solid white;
                border-left: none;
                border-top: none;
                transform: rotate(45deg);
                top: 3px;
                left: 6px;
            }
        """)
        self.init_ui()
    
    def init_ui(self):
        layout = QFormLayout()
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(12)
        
        # 干扰机ID
        self.id_edit = QLineEdit()
        self.id_edit.setPlaceholderText("例如: radar_1, comm_1")
        layout.addRow("干扰机ID:", self.id_edit)
        
        # 干扰机类型
        self.type_combo = QComboBox()
        self.type_combo.addItems(["radar", "communication"])
        layout.addRow("干扰机类型:", self.type_combo)
        
        # 新增：干扰模式
        self.mode_combo = QComboBox()
        self.mode_combo.addItems(["suppress", "deception"])
        layout.addRow("干扰模式:", self.mode_combo)
        
        # IP地址
        self.ip_edit = QLineEdit()
        self.ip_edit.setPlaceholderText("例如: 172.16.10.10")
        layout.addRow("IP地址:", self.ip_edit)
        
        # 经度
        self.lon_edit = QDoubleSpinBox()
        self.lon_edit.setRange(-180, 180)
        self.lon_edit.setDecimals(6)
        self.lon_edit.setValue(113.89523)
        layout.addRow("经度:", self.lon_edit)
        
        # 纬度
        self.lat_edit = QDoubleSpinBox()
        self.lat_edit.setRange(-90, 90)
        self.lat_edit.setDecimals(6)
        self.lat_edit.setValue(22.223115)
        layout.addRow("纬度:", self.lat_edit)
        
        # 高度
        self.alt_edit = QDoubleSpinBox()
        self.alt_edit.setRange(0, 10000)
        self.alt_edit.setDecimals(1)
        self.alt_edit.setValue(50.0)
        layout.addRow("高度(m):", self.alt_edit)
        
        # 方位角
        self.azimuth_edit = QDoubleSpinBox()
        self.azimuth_edit.setRange(0, 360)
        self.azimuth_edit.setDecimals(1)
        self.azimuth_edit.setValue(0.0)
        layout.addRow("方位角(度):", self.azimuth_edit)
        
        # 仰俯角
        self.elevation_edit = QDoubleSpinBox()
        self.elevation_edit.setRange(-90, 90)
        self.elevation_edit.setDecimals(1)
        self.elevation_edit.setValue(0.0)
        layout.addRow("仰俯角(度):", self.elevation_edit)
        
        # 激活状态
        self.active_check = QCheckBox()
        self.active_check.setChecked(False)
        layout.addRow("激活:", self.active_check)
        
        # 按钮
        button_layout = QHBoxLayout()
        button_layout.setSpacing(10)
        self.ok_btn = QPushButton("确定")
        self.ok_btn.clicked.connect(self.accept)
        self.cancel_btn = QPushButton("取消")
        self.cancel_btn.setObjectName("cancel_btn")
        self.cancel_btn.clicked.connect(self.reject)
        
        button_layout.addStretch()
        button_layout.addWidget(self.ok_btn)
        button_layout.addWidget(self.cancel_btn)
        layout.addRow("", button_layout)
        
        self.setLayout(layout)
        self.resize(450, 400)  # 增加高度以适应新样式
    
    def get_jammer_data(self):
        """获取干扰机数据"""
        return JammerPosition(
            jammer_id=self.id_edit.text().strip(),
            jammer_type=self.type_combo.currentText(),
            ip=self.ip_edit.text().strip(),  # 获取IP地址
            jamming_mode=self.mode_combo.currentText(),  # 新增：获取干扰模式
            longitude=self.lon_edit.value(),
            latitude=self.lat_edit.value(),
            altitude=self.alt_edit.value(),
            azimuth=0.0,  # 当前角度，初始为0，由控制指令实时更新
            elevation=0.0,  # 当前角度，初始为0，由控制指令实时更新
            default_azimuth=self.azimuth_edit.value(),  # 安装时的默认方位角
            default_elevation=self.elevation_edit.value(),  # 安装时的默认仰俯角
            is_active=self.active_check.isChecked()
        )

class JammerConfigWindow(QMainWindow):
    """干扰机配置窗口"""
    
    def __init__(self, strategy_engine, parent=None):
        super().__init__(parent)
        self.strategy_engine = strategy_engine
        self.parent_window = parent
        self.connection_manager = JammerConnectionManager()
        
        if parent and hasattr(parent, 'controller'):
            mqtt_client = parent.mqtt_client if hasattr(parent, 'mqtt_client') else None
            self.controller = JammerController(
                strategy_engine,
                self.connection_manager,
                mqtt_client
            )
        else:
            self.controller = None
        
        self.setStyleSheet("""
            QMainWindow {
                background-color: #f5f5f5;
            }
            QWidget {
                background-color: #f5f5f5;
            }
            QTableWidget {
                background-color: white;
                border: 1px solid #dddddd;
                border-radius: 4px;
                gridline-color: #f0f0f0;
            }
            QTableWidget::item {
                padding: 8px;
                border-bottom: 1px solid #f0f0f0;
            }
            QTableWidget::item:selected {
                background-color: #e3f2fd;
                color: #1976D2;
            }
            QHeaderView::section {
                background-color: #f5f5f5;
                padding: 8px;
                border: 1px solid #dddddd;
                font-weight: 500;
                color: #333333;
            }
            QHeaderView::section:horizontal {
                border-bottom: 2px solid #4CAF50;
            }
            QPushButton {
                background-color: #4CAF50;
                color: white;
                border: none;
                border-radius: 4px;
                padding: 8px 16px;
                font-size: 12px;
                font-weight: 500;
                margin: 2px;
            }
            QPushButton:hover {
                background-color: #45a049;
            }
            QPushButton#refresh_btn {
                background-color: #2196F3;
            }
            QPushButton#refresh_btn:hover {
                background-color: #1976D2;
            }
            QPushButton#add_btn {
                background-color: #4CAF50;
            }
            QPushButton#add_btn:hover {
                background-color: #45a049;
            }
            QPushButton#edit_btn {
                background-color: #FFC107;
                color: #333333;
            }
            QPushButton#edit_btn:hover {
                background-color: #FFB300;
            }
            QPushButton#remove_btn {
                background-color: #F44336;
            }
            QPushButton#remove_btn:hover {
                background-color: #D32F2F;
            }
            QPushButton#activate_btn {
                background-color: #9C27B0;
            }
            QPushButton#activate_btn:hover {
                background-color: #7B1FA2;
            }
            QPushButton#config_btn {
                background-color: #17a2b8;
                color: white;
                border: none;
                border-radius: 3px;
                padding: 5px 10px;
                font-size: 11px;
            }
            QPushButton#config_btn:hover {
                background-color: #138496;
            }
        """)
        self.init_ui()
    
    def init_ui(self):
        self.setWindowTitle("干扰机配置管理")
        self.setGeometry(200, 200, 1000, 600)
        self.setMinimumSize(900, 500)
        
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        
        layout = QVBoxLayout(central_widget)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(15)
        
        # 干扰机列表表格
        self.jammer_table = QTableWidget()
        self.jammer_table.setColumnCount(9)
        self.jammer_table.setHorizontalHeaderLabels([
            "选择", "ID", "类型", "经度", "纬度", "高度", "方位角", "仰俯角", "激活"
        ])
        self.jammer_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.jammer_table.setAlternatingRowColors(True)
        self.jammer_table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.jammer_table.setSelectionBehavior(QAbstractItemView.SelectRows)
        
        layout.addWidget(self.jammer_table)
        
        # 按钮布局
        button_layout = QHBoxLayout()
        button_layout.setSpacing(10)
        
        self.add_btn = QPushButton("添加干扰机")
        self.add_btn.setObjectName("add_btn")
        self.add_btn.clicked.connect(self.add_jammer)
        button_layout.addWidget(self.add_btn)
        
        self.edit_btn = QPushButton("编辑选中")
        self.edit_btn.setObjectName("edit_btn")
        self.edit_btn.clicked.connect(self.edit_jammer)
        button_layout.addWidget(self.edit_btn)
        
        self.remove_btn = QPushButton("移除选中")
        self.remove_btn.setObjectName("remove_btn")
        self.remove_btn.clicked.connect(self.remove_jammer)
        button_layout.addWidget(self.remove_btn)
        
        self.activate_btn = QPushButton("激活/禁用")
        self.activate_btn.setObjectName("activate_btn")
        self.activate_btn.clicked.connect(self.toggle_active)
        button_layout.addWidget(self.activate_btn)
        
        button_layout.addStretch()
        layout.addLayout(button_layout)
        
        # 初始刷新
        self.refresh_jammer_list()
    
    def refresh_jammer_list(self):
        """刷新干扰机列表"""
        jammers = self.parent_window.controller.get_all_jammers()
        
        # 更新表格列数，增加IP、干扰模式和配置列
        self.jammer_table.setColumnCount(12)  # 增加2列
        self.jammer_table.setHorizontalHeaderLabels([
            "选择", "ID", "类型", "IP", "干扰模式", "经度", "纬度", "高度", "默认方位角", "默认仰俯角", "激活", "配置"
        ])
        
        self.jammer_table.setRowCount(len(jammers))
        
        for i, jammer in enumerate(jammers):
            # 选择框
            checkbox = QTableWidgetItem()
            checkbox.setCheckState(Qt.Unchecked)
            self.jammer_table.setItem(i, 0, checkbox)
            
            # 其他信息
            self.jammer_table.setItem(i, 1, QTableWidgetItem(jammer.jammer_id))
            jammer_type_cn = {"radar": "雷达干扰机", "communication": "通信干扰机"}.get(jammer.jammer_type, jammer.jammer_type)
            self.jammer_table.setItem(i, 2, QTableWidgetItem(jammer_type_cn))
            self.jammer_table.setItem(i, 3, QTableWidgetItem(jammer.ip if jammer.ip else ""))
            self.jammer_table.setItem(i, 4, QTableWidgetItem(jammer.jamming_mode))  # 新增：干扰模式
            self.jammer_table.setItem(i, 5, QTableWidgetItem(f"{jammer.longitude:.6f}"))
            self.jammer_table.setItem(i, 6, QTableWidgetItem(f"{jammer.latitude:.6f}"))
            self.jammer_table.setItem(i, 7, QTableWidgetItem(f"{jammer.altitude:.1f}"))
            # 显示安装时的默认角度，而不是实时角度
            self.jammer_table.setItem(i, 8, QTableWidgetItem(f"{jammer.default_azimuth:.1f}"))
            self.jammer_table.setItem(i, 9, QTableWidgetItem(f"{jammer.default_elevation:.1f}"))
            
            # 激活状态
            active_item = QTableWidgetItem("是" if jammer.is_active else "否")
            active_item.setForeground(QColor("green") if jammer.is_active else QColor("red"))
            self.jammer_table.setItem(i, 10, active_item)  # 列索引增加1
            
            # 配置按钮（雷达和通导干扰机类型）
            if jammer.jammer_type in ['radar', 'communication']:
                config_btn = QPushButton("配置")
                config_btn.setObjectName("config_btn")
                
                # 直接传递jammer_id给配置方法，无需勾选
                if jammer.jammer_type == 'radar':
                    config_btn.clicked.connect(lambda checked, row=i: self.open_radar_config_direct(row))
                else:
                    config_btn.clicked.connect(lambda checked, row=i: self.open_communication_config_direct(row))
                
                self.jammer_table.setCellWidget(i, 11, config_btn)
    
    def get_selected_jammer_ids(self):
        """获取选中的干扰机ID"""
        selected_ids = []
        for i in range(self.jammer_table.rowCount()):
            checkbox = self.jammer_table.item(i, 0)
            if checkbox and checkbox.checkState() == Qt.Checked:
                jammer_id = self.jammer_table.item(i, 1).text()
                selected_ids.append(jammer_id)
        return selected_ids
    
    def add_jammer(self):
        """添加干扰机"""
        dialog = AddJammerDialog(self)
        if dialog.exec_() == QDialog.Accepted:
            jammer_data = {
                'jammer_id': dialog.id_edit.text().strip(),
                'jammer_type': dialog.type_combo.currentText(),
                'ip': dialog.ip_edit.text().strip(),
                'jamming_mode': dialog.mode_combo.currentText(),
                'longitude': dialog.lon_edit.value(),
                'latitude': dialog.lat_edit.value(),
                'altitude': dialog.alt_edit.value(),
                'default_azimuth': dialog.azimuth_edit.value(),
                'default_elevation': dialog.elevation_edit.value(),
                'is_active': dialog.active_check.isChecked()
            }
            
            result = self.controller.add_jammer(jammer_data)
            if result.success:
                QMessageBox.information(self, "成功", result.message)
                self.refresh_jammer_list()
            else:
                QMessageBox.warning(self, "警告", result.message)
    
    def edit_jammer(self):
        """编辑干扰机"""
        selected_ids = self.get_selected_jammer_ids()
        if len(selected_ids) != 1:
            QMessageBox.warning(self, "警告", "请选择一个干扰机进行编辑")
            return
        
        jammer_id = selected_ids[0]
        jammer = self.parent_window.controller.get_jammer(jammer_id)
        if not jammer:
            QMessageBox.warning(self, "警告", f"找不到干扰机: {jammer_id}")
            return
        
        dialog = AddJammerDialog(self)
        dialog.id_edit.setText(jammer.jammer_id)
        dialog.id_edit.setReadOnly(True)
        dialog.type_combo.setCurrentText(jammer.jammer_type)
        dialog.mode_combo.setCurrentText(jammer.jamming_mode)
        dialog.ip_edit.setText(jammer.ip)
        dialog.lon_edit.setValue(jammer.longitude)
        dialog.lat_edit.setValue(jammer.latitude)
        dialog.alt_edit.setValue(jammer.altitude)
        dialog.azimuth_edit.setValue(jammer.default_azimuth)
        dialog.elevation_edit.setValue(jammer.default_elevation)
        dialog.active_check.setChecked(jammer.is_active)
        
        if dialog.exec_() == QDialog.Accepted:
            jammer_data = {
                'jammer_id': dialog.id_edit.text().strip(),
                'jammer_type': dialog.type_combo.currentText(),
                'ip': dialog.ip_edit.text().strip(),
                'jamming_mode': dialog.mode_combo.currentText(),
                'longitude': dialog.lon_edit.value(),
                'latitude': dialog.lat_edit.value(),
                'altitude': dialog.alt_edit.value(),
                'default_azimuth': dialog.azimuth_edit.value(),
                'default_elevation': dialog.elevation_edit.value(),
                'is_active': dialog.active_check.isChecked()
            }
            
            # 直接更新干扰机数据，无论是否激活
            result = self.controller.update_jammer(jammer_data, jammer)
            if result.success:
                QMessageBox.information(self, "成功", result.message)
                self.refresh_jammer_list()
                
                if self.parent_window and hasattr(self.parent_window, 'update_map'):
                    self.parent_window.update_map()
            else:
                QMessageBox.warning(self, "警告", result.message)
    
    def remove_jammer(self):
        """移除干扰机"""
        selected_ids = self.get_selected_jammer_ids()
        if not selected_ids:
            QMessageBox.warning(self, "警告", "请选择要移除的干扰机")
            return
        
        reply = QMessageBox.question(
            self, "确认删除",
            f"确定要删除 {len(selected_ids)} 个干扰机吗？",
            QMessageBox.Yes | QMessageBox.No
        )
        
        if reply == QMessageBox.Yes:
            result = self.controller.remove_jammers(selected_ids)
            if result.success:
                QMessageBox.information(self, "成功", result.message)
                self.refresh_jammer_list()
            else:
                QMessageBox.warning(self, "警告", result.message)
    
    def toggle_active(self):
        """切换激活状态"""
        selected_ids = self.get_selected_jammer_ids()
        if not selected_ids:
            QMessageBox.warning(self, "警告", "请选择要操作的干扰机")
            return
        
        result = self.controller.toggle_jammer_active(selected_ids)
        if result.success:
            QMessageBox.information(self, "成功", result.message)
            self.refresh_jammer_list()
            
            if self.parent_window and hasattr(self.parent_window, 'update_map'):
                self.parent_window.update_map()
        else:
            QMessageBox.warning(self, "警告", result.message)
    
    def open_radar_config_by_selection(self):
        """通过勾选方式打开雷达策略配置对话框"""
        # 获取选中的雷达干扰机
        selected_ids = self.get_selected_jammer_ids()
        
        if not selected_ids:
            QMessageBox.warning(self, "警告", "请先选择要配置的干扰机")
            return
        
        if len(selected_ids) > 1:
            QMessageBox.warning(self, "警告", "请选择一个干扰机进行配置")
            return
        
        jammer_id = selected_ids[0]
        jammer = self.parent_window.controller.get_jammer(jammer_id)
        
        if not jammer:
            QMessageBox.warning(self, "警告", "未找到选中的干扰机")
            return
        
        if jammer.jammer_type != 'radar':
            QMessageBox.warning(self, "警告", "该功能仅支持雷达类型干扰机")
            return
        
        # 从jammer_id中提取设备号
        try:
            device_num = int(jammer_id.split('_')[-1])
        except (ValueError, IndexError):
            device_num = 1
        
        # 从干扰机对象中获取IP地址
        device_ip = jammer.ip if jammer.ip else '172.16.10.32'
        
        # 设置设备信息到连接管理器
        self.connection_manager.set_device_info(jammer_id, device_num, device_ip)
        print(f"[主窗口] 设置设备信息: {jammer_id} -> 设备号: {device_num}, IP: {device_ip}")
        
        # 传递jammer_id给对话框，使用全局连接状态
        dialog = RadarStrategyDialog(self, jammer_id=jammer_id)
        dialog.show()

    def open_radar_config_direct(self, row_index):
        """直接通过行索引打开雷达策略配置对话框"""
        if row_index >= self.jammer_table.rowCount():
            QMessageBox.warning(self, "警告", "无效的行索引")
            return
        
        # 从表格中获取jammer_id
        jammer_id_item = self.jammer_table.item(row_index, 1)
        if not jammer_id_item:
            QMessageBox.warning(self, "警告", "无法获取干扰机ID")
            return
        
        jammer_id = jammer_id_item.text()
        jammer = self.parent_window.controller.get_jammer(jammer_id)
        
        if not jammer:
            QMessageBox.warning(self, "警告", f"未找到干扰机: {jammer_id}")
            return
        
        if jammer.jammer_type != 'radar':
            QMessageBox.warning(self, "警告", "该功能仅支持雷达类型干扰机")
            return
        
        # 从jammer_id中提取设备号
        try:
            device_num = int(jammer_id.split('_')[-1])
        except (ValueError, IndexError):
            device_num = 1
        
        # 从干扰机对象中获取IP地址
        device_ip = jammer.ip if jammer.ip else '172.16.10.32'
        
        # 设置设备信息到连接管理器
        self.connection_manager.set_device_info(jammer_id, device_num, device_ip)
        print(f"[主窗口] 设置设备信息: {jammer_id} -> 设备号: {device_num}, IP: {device_ip}")
        
        # 传递jammer_id给对话框，使用全局连接状态
        dialog = RadarStrategyDialog(self, jammer_id=jammer_id)
        dialog.show()

    def open_communication_config_by_selection(self):
        """通过勾选方式打开通讯干扰机配置对话框"""
        # 获取选中的通导干扰机
        selected_ids = self.get_selected_jammer_ids()
        
        if not selected_ids:
            QMessageBox.warning(self, "警告", "请先选择要配置的干扰机")
            return
        
        if len(selected_ids) > 1:
            QMessageBox.warning(self, "警告", "请选择一个干扰机进行配置")
            return
        
        jammer_id = selected_ids[0]
        jammer = self.strategy_engine.get_jammer(jammer_id)
        
        if not jammer:
            QMessageBox.warning(self, "警告", "未找到选中的干扰机")
            return
        
        if jammer.jammer_type != 'communication':
            QMessageBox.warning(self, "警告", "该功能仅支持通讯干扰机类型")
            return
        
        # 传递jammer_id给对话框
        # 设置设备IP到连接管理器，确保连接使用正确的IP
        from jammer_connection_manager import JammerConnectionManager
        _conn_mgr = JammerConnectionManager()
        _conn_mgr.set_jammer_type(jammer_id, 'communication')
        _conn_mgr.set_device_info(jammer_id, 1, jammer.ip)
        # 打开对话框前重新加载配置，确保读取最新的IP
        self.controller.reload_jammer_config()
        
        dialog = CommunicationJammerDialog(self, jammer_id=jammer_id)
        dialog.show()

    def open_communication_config_direct(self, row_index):
        """直接通过行索引打开通讯干扰机配置对话框"""
        if row_index >= self.jammer_table.rowCount():
            QMessageBox.warning(self, "警告", "无效的行索引")
            return
        
        # 从表格中获取jammer_id
        jammer_id_item = self.jammer_table.item(row_index, 1)
        if not jammer_id_item:
            QMessageBox.warning(self, "警告", "无法获取干扰机ID")
            return
        
        jammer_id = jammer_id_item.text()
        jammer = self.parent_window.controller.get_jammer(jammer_id)
        
        if not jammer:
            QMessageBox.warning(self, "警告", f"未找到干扰机: {jammer_id}")
            return
        
        if jammer.jammer_type != 'communication':
            QMessageBox.warning(self, "警告", "该功能仅支持通讯干扰机类型")
            return
        
        # 传递jammer_id给对话框
        # 设置设备IP到连接管理器，确保连接使用正确的IP
        from jammer_connection_manager import JammerConnectionManager
        _conn_mgr = JammerConnectionManager()
        _conn_mgr.set_jammer_type(jammer_id, 'communication')
        _conn_mgr.set_device_info(jammer_id, 1, jammer.ip)
        # 打开对话框前重新加载配置，确保读取最新的IP
        self.controller.reload_jammer_config()
        
        dialog = CommunicationJammerDialog(self, jammer_id=jammer_id)
        dialog.show()

class MainWindow(QMainWindow):
    """主窗口"""
    
    def __init__(self):
        super().__init__()
        
        # 初始化策略引擎
        self.strategy_engine = StrategyEngine()
        
        # 初始化连接管理器
        self.connection_manager = JammerConnectionManager()
        
        # 初始化MQTT客户端
        self.mqtt_client = MQTTClient()
        
        # 初始化业务逻辑控制器
        self.controller = JammerController(
            self.strategy_engine,
            self.connection_manager,
            self.mqtt_client
        )
        
        # 初始化UI
        self.init_ui()
        
        # 连接信号
        self.init_connections()
        
        # 启动更新定时器
        self.timer = QTimer()
        self.timer.timeout.connect(self.update_display)
        self.timer.start(1000)
        
        self.log_message("INFO", "🚀 干扰机控制系统启动完成")
    
    def init_ui(self):
        """初始化UI"""
        self.setWindowTitle("干扰机控制系统")
        self.setGeometry(100, 100, 1200, 900)
        self.setMinimumSize(1000, 600)
        
        # 设置样式
        self.setStyleSheet("""
            QMainWindow {
                background-color: #f8f9fa;
            }
            QWidget {
                background-color: #f8f9fa;
                font-family: 'Microsoft YaHei', 'Segoe UI', Arial, sans-serif;
            }
            QGroupBox {
                font-weight: bold;
                border: 2px solid #e0e0e0;
                border-radius: 8px;
                margin-top: 12px;
                padding-top: 12px;
                font-size: 13px;
                color: #2c3e50;
                background-color: white;
            }
            QGroupBox::title {
                subcontrol-origin: margin;
                left: 15px;
                padding: 0 8px;
                color: #34495e;
            }
            QPushButton {
                background-color: #3498db;
                color: white;
                border: none;
                padding: 10px 20px;
                border-radius: 6px;
                font-weight: 500;
                min-width: 100px;
                font-size: 13px;
            }
            QPushButton:hover {
                background-color: #2980b9;
            }
            QPushButton:pressed {
                background-color: #21618c;
            }
            QPushButton:disabled {
                background-color: #bdc3c7;
                color: #ecf0f1;
            }
            QPushButton.success {
                background-color: #27ae60;
            }
            QPushButton.success:hover {
                background-color: #229954;
            }
            QPushButton.danger {
                background-color: #e74c3c;
            }
            QPushButton.danger:hover {
                background-color: #c0392b;
            }
            QPushButton.warning {
                background-color: #f39c12;
            }
            QPushButton.warning:hover {
                background-color: #e67e22;
            }
            QPushButton.info {
                background-color: #17a2b8;
            }
            QPushButton.info:hover {
                background-color: #138496;
            }
            QLineEdit, QDoubleSpinBox, QSpinBox {
                padding: 8px 12px;
                border: 2px solid #e0e0e0;
                border-radius: 6px;
                font-size: 13px;
                background-color: white;
                color: #2c3e50;
            }
            QLineEdit:focus, QDoubleSpinBox:focus, QSpinBox:focus {
                border-color: #3498db;
                outline: none;
            }
            QLineEdit:disabled, QDoubleSpinBox:disabled {
                background-color: #f5f5f5;
                color: #95a5a6;
            }
            QLabel {
                font-size: 13px;
                color: #2c3e50;
            }
            QTextEdit {
                font-size: 12px;
                font-family: 'Consolas', 'Courier New', monospace;
                border: 2px solid #e0e0e0;
                border-radius: 6px;
                padding: 8px;
                background-color: white;
            }
            QTabWidget::pane {
                border: 2px solid #e0e0e0;
                border-radius: 8px;
                background-color: white;
            }
            QTabBar::tab {
                background-color: #ecf0f1;
                color: #7f8c8d;
                padding: 10px 20px;
                margin-right: 2px;
                border-top-left-radius: 6px;
                border-top-right-radius: 6px;
                font-size: 13px;
                font-weight: 500;
            }
            QTabBar::tab:selected {
                background-color: white;
                color: #3498db;
                border-bottom: 3px solid #3498db;
            }
            QTabBar::tab:hover:!selected {
                background-color: #d5dbdb;
            }
            QComboBox {
                padding: 8px 12px;
                border: 2px solid #e0e0e0;
                border-radius: 6px;
                font-size: 13px;
                background-color: white;
                color: #2c3e50;
                min-width: 100px;
            }
            QComboBox:focus {
                border-color: #3498db;
            }
            QComboBox::drop-down {
                border: none;
                width: 30px;
            }
            QComboBox::down-arrow {
                image: none;
                border-left: 5px solid transparent;
                border-right: 5px solid transparent;
                border-top: 6px solid #7f8c8d;
                margin-right: 10px;
            }
            QCheckBox {
                spacing: 8px;
                font-size: 13px;
                color: #2c3e50;
            }
            QCheckBox::indicator {
                width: 20px;
                height: 20px;
                border: 2px solid #e0e0e0;
                border-radius: 4px;
                background-color: white;
            }
            QCheckBox::indicator:checked {
                background-color: #3498db;
                border-color: #3498db;
            }
            QCheckBox::indicator:hover {
                border-color: #3498db;
            }
            QTableWidget {
                background-color: white;
                border: 2px solid #e0e0e0;
                border-radius: 8px;
                gridline-color: #f0f0f0;
                font-size: 12px;
            }
            QTableWidget::item {
                padding: 8px;
                border-bottom: 1px solid #f0f0f0;
            }
            QTableWidget::item:selected {
                background-color: #e3f2fd;
                color: #1976D2;
            }
            QHeaderView::section {
                background-color: #f8f9fa;
                padding: 10px;
                border: 1px solid #e0e0e0;
                font-weight: 600;
                color: #2c3e50;
                font-size: 12px;
            }
            QHeaderView::section:horizontal {
                border-bottom: 3px solid #3498db;
            }
            QScrollBar:vertical {
                border: none;
                background-color: #f8f9fa;
                width: 12px;
                margin: 0;
            }
            QScrollBar::handle:vertical {
                background-color: #bdc3c7;
                min-height: 30px;
                border-radius: 6px;
            }
            QScrollBar::handle:vertical:hover {
                background-color: #95a5a6;
            }
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
                height: 0;
            }
            QScrollBar:horizontal {
                border: none;
                background-color: #f8f9fa;
                height: 12px;
                margin: 0;
            }
            QScrollBar::handle:horizontal {
                background-color: #bdc3c7;
                min-width: 30px;
                border-radius: 6px;
            }
            QScrollBar::handle:horizontal:hover {
                background-color: #95a5a6;
            }
            QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {
                width: 0;
            }
        """)
        
        # 创建中心部件
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        
        # 主布局
        main_layout = QVBoxLayout(central_widget)
        main_layout.setSpacing(10)
        main_layout.setContentsMargins(15, 15, 15, 15)
        
        # 创建标签页
        self.tab_widget = QTabWidget()
        
        # 标签页1: 系统控制
        control_tab = QWidget()
        self.setup_control_tab(control_tab)
        self.tab_widget.addTab(control_tab, "系统控制")
        
        # 标签页2: 干扰机状态
        status_tab = QWidget()
        self.setup_status_tab(status_tab)
        self.tab_widget.addTab(status_tab, "干扰机状态")
        
        main_layout.addWidget(self.tab_widget)
        
        # 干扰机配置管理区域
        self.setup_jammer_management(main_layout)
    
    def setup_jammer_management(self, parent_layout):
        """设置干扰机配置管理区域"""
        jammer_group = QGroupBox("� 干扰机配置管理")
        jammer_layout = QVBoxLayout()
        jammer_layout.setSpacing(12)
        jammer_layout.setContentsMargins(15, 25, 15, 15)
        
        # 干扰机列表表格
        self.jammer_table = QTableWidget()
        self.jammer_table.setColumnCount(11)
        self.jammer_table.setHorizontalHeaderLabels([
            "选择", "ID", "类型", "IP", "经度", "纬度", "高度", "方位角", "仰俯角", "激活", "配置"
        ])
        self.jammer_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.jammer_table.setAlternatingRowColors(True)
        self.jammer_table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.jammer_table.setMinimumHeight(250)
        
        jammer_layout.addWidget(self.jammer_table)
        
        # 按钮布局
        button_layout = QHBoxLayout()
        button_layout.setSpacing(10)
        
        self.add_jammer_btn = QPushButton("➕ 添加干扰机")
        self.add_jammer_btn.setProperty("class", "success")
        self.add_jammer_btn.clicked.connect(self.add_jammer_main)
        self.add_jammer_btn.setMinimumHeight(38)
        button_layout.addWidget(self.add_jammer_btn)
        
        self.edit_jammer_btn = QPushButton("✏️ 编辑选中")
        self.edit_jammer_btn.setProperty("class", "warning")
        self.edit_jammer_btn.clicked.connect(self.edit_jammer_main)
        self.edit_jammer_btn.setMinimumHeight(38)
        button_layout.addWidget(self.edit_jammer_btn)
        
        self.remove_jammer_btn = QPushButton("🗑️ 移除选中")
        self.remove_jammer_btn.setProperty("class", "danger")
        self.remove_jammer_btn.clicked.connect(self.remove_jammer_main)
        self.remove_jammer_btn.setMinimumHeight(38)
        button_layout.addWidget(self.remove_jammer_btn)
        
        self.activate_jammer_btn = QPushButton("⚡ 激活/禁用")
        self.activate_jammer_btn.setProperty("class", "info")
        self.activate_jammer_btn.clicked.connect(self.toggle_jammer_active_main)
        self.activate_jammer_btn.setMinimumHeight(38)
        button_layout.addWidget(self.activate_jammer_btn)
        
        button_layout.addStretch()
        jammer_layout.addLayout(button_layout)
        
        jammer_group.setLayout(jammer_layout)
        parent_layout.addWidget(jammer_group)
        
        # 初始刷新干扰机列表
        self.refresh_jammer_list_main()
    
    def update_map(self):
        """更新地图显示"""
        try:
            # 清除整个图形，避免坐标轴重叠
            self.map_figure.clear()
            ax = self.map_figure.add_subplot(111)
            
            all_jammers = self.strategy_engine.get_all_jammers()
            active_jammers = [j for j in all_jammers if j.is_active]
            
            #print(f"[地图] 总干扰机数: {len(all_jammers)}, 激活数: {len(active_jammers)}")
            # for j in all_jammers:
            #     print(f"  - {j.jammer_id}: active={j.is_active}, lon={j.longitude}, lat={j.latitude}")
            
            jammers = active_jammers
            targets = self.controller.get_current_targets()
            
            if not jammers and not targets:
                ax.set_xlim(-1, 1)
                ax.set_ylim(-1, 1)
                self.map_canvas.draw()
                return
            
            all_lons = []
            all_lats = []
            
            for jammer in jammers:
                all_lons.append(jammer.longitude)
                all_lats.append(jammer.latitude)
            
            if all_lons and all_lats:
                center_lon = sum(all_lons) / len(all_lons)
                center_lat = sum(all_lats) / len(all_lats)
                
                lon_range = max(all_lons) - min(all_lons)
                lat_range = max(all_lats) - min(all_lats)
                
                if lon_range < 0.0001:
                    lon_range = 0.0001
                if lat_range < 0.0001:
                    lat_range = 0.0001
                
                scale_km = self.map_scale_km if hasattr(self, 'map_scale_km') else 10
                scale_deg = scale_km / 111.0
                margin = scale_deg * 0.9
                
                ax.set_xlim(center_lon - margin, center_lon + margin)
                ax.set_ylim(center_lat - margin, center_lat + margin)
                
                label_offset = scale_deg * 0.15
            else:
                ax.set_xlim(-1, 1)
                ax.set_ylim(-1, 1)
                label_offset = 0.15
            
            ax.set_title('干扰机与目标态势图')
            ax.grid(True, alpha=0.3)
            ax.set_aspect('equal')
            
            for jammer in jammers:
                lon = jammer.longitude
                lat = jammer.latitude
                azimuth = jammer.azimuth if hasattr(jammer, 'azimuth') else jammer.default_azimuth
                elevation = jammer.elevation if hasattr(jammer, 'elevation') else jammer.default_elevation
                power = jammer.power if hasattr(jammer, 'power') and jammer.power > 0 else 0.1
                
                if jammer.jammer_type == 'radar':
                    color = '#e74c3c'
                else:
                    color = '#3498db'
                edge_color = color
                
                elevation_rad = math.radians(elevation)
                
                max_length_km = 5.0
                min_length_km = 0.5
                length_km = max_length_km * math.cos(elevation_rad)
                if length_km < min_length_km:
                    length_km = min_length_km
                radius = length_km / 111.0
                
                max_spread_angle = 30.0
                min_spread_angle = 360.0
                spread_angle = max_spread_angle + (min_spread_angle - max_spread_angle) * (1 - math.cos(elevation_rad))
                spread_angle = min(spread_angle, min_spread_angle)
                
                matplot_azimuth = (90 - azimuth) % 360
                
                wedge_angle = spread_angle
                theta1 = matplot_azimuth - wedge_angle / 2
                theta2 = matplot_azimuth + wedge_angle / 2
                
                wedge = Wedge((lon, lat), radius, theta1, theta2, 
                             facecolor=color, edgecolor=edge_color, 
                             alpha=0.4, linewidth=2)
                ax.add_patch(wedge)
                
                ax.plot(lon, lat, 'o', color=color, markersize=10, 
                       markeredgecolor=edge_color, markeredgewidth=2)
                
                offset_x = label_offset * np.cos(np.radians(matplot_azimuth))
                offset_y = label_offset * np.sin(np.radians(matplot_azimuth))
                
                ax.annotate(jammer.jammer_id, (lon, lat), 
                           xytext=(lon + offset_x * 3, lat + offset_y * 3),
                           fontsize=8, ha='center',
                           bbox=dict(boxstyle='round,pad=0.3', facecolor=color, alpha=0.7))
            
            for target in targets:
                if hasattr(target, 'location'):
                    lon = target.location.longitude
                    lat = target.location.latitude
                    altitude = target.location.altitude
                    
                    ax.plot(lon, lat, '^', color='#2ecc71', markersize=12, 
                           markeredgecolor='#27ae60', markeredgewidth=2)
                    
                    target_id = getattr(target, 'target_id', getattr(target, 'id', '未知'))
                    ax.annotate(f'{target_id}\n{altitude:.0f}m', (lon, lat),
                               xytext=(lon + label_offset, lat + label_offset),
                               fontsize=7, ha='left',
                               bbox=dict(boxstyle='round,pad=0.2', facecolor='#2ecc71', alpha=0.7))
            
            self.map_canvas.draw()
            
        except Exception as e:
            print(f"更新地图失败: {str(e)}")
    
    def toggle_jamming(self):
        """开启/关闭干扰"""
        # 获取发送信号的按钮
        sender = self.sender()
        
        # 确定当前状态（根据发送信号的按钮）
        if sender == self.jamming_btn:
            is_checked = self.jamming_btn.isChecked()
        elif sender == self.jamming_control_btn:
            is_checked = self.jamming_control_btn.isChecked()
        else:
            is_checked = self.jamming_btn.isChecked()
        
        result = self.controller.toggle_jamming(is_checked)
        
        if result.success:
            # 更新两个按钮的状态
            if is_checked:
                self.jamming_btn.setText("⚡ 关闭干扰")
                self.jamming_btn.setProperty("class", "danger")
                self.jamming_btn.setChecked(True)
                
                self.jamming_control_btn.setText("⚡ 关闭干扰")
                self.jamming_control_btn.setProperty("class", "danger")
                self.jamming_control_btn.setChecked(True)
                
                self.log_message("INFO", result.message)
            else:
                self.jamming_btn.setText("⚡ 开启干扰")
                self.jamming_btn.setProperty("class", "success")
                self.jamming_btn.setChecked(False)
                
                self.jamming_control_btn.setText("⚡ 开启干扰")
                self.jamming_control_btn.setProperty("class", "success")
                self.jamming_control_btn.setChecked(False)
                
                self.log_message("INFO", result.message)
        else:
            self.log_message("ERROR", result.message)
        
        # 刷新两个按钮的样式
        self.jamming_btn.style().unpolish(self.jamming_btn)
        self.jamming_btn.style().polish(self.jamming_btn)
        self.jamming_control_btn.style().unpolish(self.jamming_control_btn)
        self.jamming_control_btn.style().polish(self.jamming_control_btn)
    
    def send_jamming_command(self, command: ControlCommand):
        """发送干扰控制指令（只控制干扰模式开关，不控制转向）"""
        try:
            jammer = self.strategy_engine.get_jammer(command.jammer_id)
            if not jammer:
                return False
            
            if jammer.jammer_type == 'radar':
                from radar_strategies import RadarStrategies
                radar_strategies = RadarStrategies()
                if command.power > 0:
                    success, msg = radar_strategies.start_blanket_jamming()
                    logger.info(f"雷达干扰机 {command.jammer_id} 干扰启动: {msg}")
                else:
                    success, msg = radar_strategies.stop_blanket_jamming()
                    logger.info(f"雷达干扰机 {command.jammer_id} 干扰停止: {msg}")
                return success
            elif jammer.jammer_type == 'communication':
                if command.jammer_id in self.strategy_engine.pan_tilt_controllers:
                    controller = self.strategy_engine.pan_tilt_controllers[command.jammer_id]
                    if command.power > 0:
                        result = controller.start_suppression_with_config()
                        logger.info(f"通讯干扰机 {command.jammer_id} 干扰启动: {result}")
                    else:
                        result = controller.stop_interference()
                        logger.info(f"通讯干扰机 {command.jammer_id} 干扰停止: {result}")
                    return result
            
            return False
        except Exception as e:
            logger.error(f"发送干扰指令失败: {str(e)}")
            return False
    
    def update_map_scale(self):
        """更新地图比例尺"""
        scale_text = self.scale_combo.currentText()
        scale_km = int(scale_text.replace('km', ''))
        self.map_scale_km = scale_km
        self.update_map()
    
    def setup_control_tab(self, tab):
        """设置控制标签页"""
        layout = QVBoxLayout(tab)
        layout.setSpacing(15)
        layout.setContentsMargins(20, 20, 20, 20)
        
        # MQTT配置组
        mqtt_group = QGroupBox("📡 MQTT配置")
        mqtt_layout = QHBoxLayout()
        mqtt_layout.setSpacing(10)
        mqtt_layout.setContentsMargins(15, 25, 15, 15)
        
        server_label = QLabel("服务器:")
        server_label.setStyleSheet("font-weight: 500; color: #34495e;")
        mqtt_layout.addWidget(server_label)
        self.mqtt_broker_edit = QLineEdit("127.0.0.1")
        self.mqtt_broker_edit.setMinimumHeight(35)
        self.mqtt_broker_edit.setMinimumWidth(130)
        mqtt_layout.addWidget(self.mqtt_broker_edit)
        
        port_label = QLabel("端口:")
        port_label.setStyleSheet("font-weight: 500; color: #34495e;")
        mqtt_layout.addWidget(port_label)
        self.mqtt_port_edit = QLineEdit("1883")
        self.mqtt_port_edit.setMinimumHeight(35)
        self.mqtt_port_edit.setFixedWidth(80)
        mqtt_layout.addWidget(self.mqtt_port_edit)
        
        self.mqtt_connect_btn = QPushButton("🔗 连接MQTT")
        self.mqtt_connect_btn.setProperty("class", "success")
        self.mqtt_connect_btn.clicked.connect(self.toggle_mqtt_connection)
        self.mqtt_connect_btn.setMinimumHeight(38)
        self.mqtt_connect_btn.setMinimumWidth(130)
        mqtt_layout.addWidget(self.mqtt_connect_btn)
        
        self.mqtt_status_label = QLabel("● 状态: 未连接")
        self.mqtt_status_label.setStyleSheet("color: #e74c3c; font-weight: bold; font-size: 14px;")
        mqtt_layout.addWidget(self.mqtt_status_label)
        
        mqtt_layout.addStretch()
        mqtt_group.setLayout(mqtt_layout)
        layout.addWidget(mqtt_group)
        
        # 系统控制组
        system_group = QGroupBox("⚙️ 系统控制")
        system_layout = QHBoxLayout()
        system_layout.setSpacing(12)
        system_layout.setContentsMargins(15, 25, 15, 15)
        
        self.system_btn = QPushButton("▶ 启动系统")
        self.system_btn.setFixedSize(140, 45)
        self.system_btn.setProperty("class", "success")
        self.system_btn.clicked.connect(self.toggle_system)
        system_layout.addWidget(self.system_btn)
        
        self.jamming_control_btn = QPushButton("⚡ 开启干扰")
        self.jamming_control_btn.setProperty("class", "success")
        self.jamming_control_btn.setCheckable(True)
        self.jamming_control_btn.setChecked(False)
        self.jamming_control_btn.clicked.connect(self.toggle_jamming)
        self.jamming_control_btn.setMinimumHeight(40)
        system_layout.addWidget(self.jamming_control_btn)
        
        self.strategy_btn = QPushButton("🎯 策略配置")
        self.strategy_btn.setProperty("class", "info")
        self.strategy_btn.clicked.connect(self.open_strategy_config)
        self.strategy_btn.setMinimumHeight(40)
        system_layout.addWidget(self.strategy_btn)
        
        self.export_btn = QPushButton("📊 导出数据")
        self.export_btn.clicked.connect(self.export_data)
        self.export_btn.setMinimumHeight(40)
        system_layout.addWidget(self.export_btn)
        
        system_layout.addStretch()
        system_group.setLayout(system_layout)
        layout.addWidget(system_group)
        
        # 系统状态组
        status_group = QGroupBox("📊 系统状态")
        status_layout = QVBoxLayout()
        status_layout.setSpacing(10)
        status_layout.setContentsMargins(15, 25, 15, 15)
        
        # 状态信息行
        status_info_layout = QHBoxLayout()
        status_info_layout.setSpacing(15)
        
        self.system_status_label = QLabel("● 系统: 停止")
        self.system_status_label.setStyleSheet("color: #e74c3c; font-weight: bold; font-size: 14px;")
        status_info_layout.addWidget(self.system_status_label)
        
        self.target_count_label = QLabel("🎯 目标数量: 0")
        self.target_count_label.setStyleSheet("font-size: 14px; font-weight: 500;")
        status_info_layout.addWidget(self.target_count_label)
        
        self.active_jammers_label = QLabel("📡 活动干扰机: 0")
        self.active_jammers_label.setStyleSheet("font-size: 14px; font-weight: 500;")
        status_info_layout.addWidget(self.active_jammers_label)
        
        self.data_received_label = QLabel("📥 数据接收: 0")
        self.data_received_label.setStyleSheet("font-size: 14px; font-weight: 500;")
        status_info_layout.addWidget(self.data_received_label)
        
        self.command_sent_label = QLabel("📤 指令发送: 0")
        self.command_sent_label.setStyleSheet("font-size: 14px; font-weight: 500;")
        status_info_layout.addWidget(self.command_sent_label)
        
        status_info_layout.addStretch()
        status_layout.addLayout(status_info_layout)
        
        # 日志框
        self.system_log_text = QTextEdit()
        self.system_log_text.setReadOnly(True)
        self.system_log_text.setMaximumHeight(200)
        self.system_log_text.setStyleSheet("""
            QTextEdit {
                background-color: #ffffff;
                color: #ecf0f1;
                border: 2px solid #34495e;
                border-radius: 6px;
                padding: 8px;
                font-family: 'Consolas', 'Courier New', monospace;
                font-size: 11px;
            }
        """)
        status_layout.addWidget(self.system_log_text)
        
        status_group.setLayout(status_layout)
        layout.addWidget(status_group)
        
        layout.addStretch()
    
    def setup_status_tab(self, tab):
        """设置状态标签页 - 包含干扰机与目标态势图"""
        layout = QVBoxLayout(tab)
        layout.setSpacing(15)
        layout.setContentsMargins(20, 20, 20, 20)
        
        # 地图显示区域
        map_group = QGroupBox("🗺️ 干扰机与目标态势图")
        map_layout = QVBoxLayout()
        map_layout.setSpacing(12)
        map_layout.setContentsMargins(15, 25, 15, 15)
        
        self.map_figure = Figure(figsize=(10, 6), dpi=100)
        self.map_canvas = FigureCanvas(self.map_figure)
        self.map_canvas.setMinimumSize(800, 400)
        self.map_canvas.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        
        self.map_scale_km = 10
        self.scale_combo = QComboBox()
        self.scale_combo.addItems(["5km", "10km", "20km"])
        self.scale_combo.setCurrentText("10km")
        self.scale_combo.currentIndexChanged.connect(self.update_map_scale)
        self.scale_combo.setMinimumHeight(35)
        
        map_layout.addWidget(self.map_canvas)
        
        map_buttons = QHBoxLayout()
        map_buttons.setSpacing(12)
        
        scale_label = QLabel("📍 地图范围:")
        scale_label.setStyleSheet("font-weight: 500; font-size: 13px;")
        map_buttons.addWidget(scale_label)
        map_buttons.addWidget(self.scale_combo)
        
        self.jamming_btn = QPushButton("⚡ 开启干扰")
        self.jamming_btn.setCheckable(True)
        self.jamming_btn.setChecked(False)
        self.jamming_btn.clicked.connect(self.toggle_jamming)
        self.jamming_btn.setProperty("class", "success")
        self.jamming_btn.setMinimumHeight(38)
        self.jamming_btn.setMinimumWidth(120)
        map_buttons.addWidget(self.jamming_btn)
        
        map_buttons.addStretch()
        map_layout.addLayout(map_buttons)
        
        map_group.setLayout(map_layout)
        layout.addWidget(map_group)
        
        self.current_targets = []
        self.jammer_positions = []
        
        self.update_map()
    
    def init_connections(self):
        """初始化信号连接"""
        # MQTT信号
        self.mqtt_client.connection_changed.connect(self.on_mqtt_connection_changed)
        self.mqtt_client.message_received.connect(self.on_mqtt_message)
        self.mqtt_client.log_message.connect(self.log_message)
    
    @pyqtSlot(bool)
    def on_mqtt_connection_changed(self, connected):
        """MQTT连接状态变化"""
        if connected:
            self.mqtt_status_label.setText("● 状态: 已连接")
            self.mqtt_status_label.setStyleSheet("color: #27ae60; font-weight: bold; font-size: 14px;")
            self.mqtt_connect_btn.setText("❌ 断开连接")
            self.mqtt_connect_btn.setProperty("class", "danger")
        else:
            self.mqtt_status_label.setText("● 状态: 未连接")
            self.mqtt_status_label.setStyleSheet("color: #e74c3c; font-weight: bold; font-size: 14px;")
            self.mqtt_connect_btn.setText("🔗 连接MQTT")
            self.mqtt_connect_btn.setProperty("class", "success")
        
        # 刷新按钮样式
        self.mqtt_connect_btn.style().unpolish(self.mqtt_connect_btn)
        self.mqtt_connect_btn.style().polish(self.mqtt_connect_btn)
    
    @pyqtSlot(str, str)
    def on_mqtt_message(self, topic, message):
        """处理MQTT消息"""
        print(f"[MainWindow] 收到MQTT消息: topic={topic}")
        if topic == "pg_data_processor_finish":
            # 静默处理数据
            print(f"[MainWindow] 调用 process_fusion_data_silently")
            self.process_fusion_data_silently(message)
        elif topic == "viz_events_steering":
            self.process_viz_steering_event(message)
        elif topic == "viz_events_jamming_params":
            self.process_viz_jamming_params_event(message)
        else:
            self.log_message("WARNING", f"收到未知主题: {topic}")

    def process_viz_steering_event(self, message: str):
        """处理可视化 steering 事件，避免被当成未知主题。"""
        try:
            data = json.loads(message) if isinstance(message, str) else (message or {})
            jammer_id = data.get("jammer_id", "unknown")
            azimuth = data.get("azimuth", None)
            elevation = data.get("elevation", None)
            source = data.get("source", "unknown")
            self.log_message(
                "INFO",
                f"[viz] steering事件: jammer={jammer_id}, azimuth={azimuth}, elevation={elevation}, source={source}"
            )
        except Exception as e:
            self.log_message("WARNING", f"[viz] steering 事件解析失败: {str(e)}")

    def process_viz_jamming_params_event(self, message: str):
        """处理可视化 jamming_params 事件，避免被当成未知主题。"""
        try:
            data = json.loads(message) if isinstance(message, str) else (message or {})
            jammer_id = data.get("jammer_id", "unknown")
            mode = data.get("mode", "unknown")
            success = data.get("success", False)
            source = data.get("source", "unknown")
            self.log_message(
                "INFO",
                f"[viz] jamming_params事件: jammer={jammer_id}, mode={mode}, success={success}, source={source}"
            )
        except Exception as e:
            self.log_message("WARNING", f"[viz] jamming_params 事件解析失败: {str(e)}")
    
    def open_radar_strategy(self):
        """打开雷达策略配置对话框"""
        dialog = RadarStrategyDialog(self)
        dialog.show()
    
    def log_message(self, level, message):
        """记录日志"""
        try:
            timestamp = datetime.now().strftime("%H:%M:%S")
            log_entry = f"[{timestamp}] [{level}] {message}"
            print(log_entry)
            
            # 输出到系统日志框
            if hasattr(self, 'system_log_text'):
                # 根据日志级别设置颜色
                if level == "INFO":
                    color = "#3498db"
                elif level == "WARNING":
                    color = "#f39c12"
                elif level == "ERROR":
                    color = "#e74c3c"
                else:
                    color = "#ecf0f1"
                
                # 添加带颜色的日志条目
                self.system_log_text.append(f'<span style="color: {color};">[{timestamp}] [{level}] {message}</span>')
                
                # 自动滚动到底部
                scrollbar = self.system_log_text.verticalScrollBar()
                scrollbar.setValue(scrollbar.maximum())
        except Exception as e:
            print(f"日志记录失败: {str(e)}")
    
    def toggle_mqtt_connection(self):
        """切换MQTT连接状态"""
        if self.mqtt_client.is_connected():
            self.disconnect_mqtt()
        else:
            self.connect_mqtt()
    
    def connect_mqtt(self):
        """连接MQTT服务器"""
        broker = self.mqtt_broker_edit.text()
        port_text = self.mqtt_port_edit.text()
        
        try:
            port = int(port_text)
        except ValueError:
            self.log_message("ERROR", f"端口号无效: {port_text}")
            return
        
        result = self.controller.connect_mqtt(broker, port)
        if result.success:
            self.log_message("INFO", result.message)
        else:
            self.log_message("ERROR", result.message)
    
    def disconnect_mqtt(self):
        """断开MQTT连接"""
        result = self.controller.disconnect_mqtt()
        if result.success:
            self.log_message("INFO", result.message)
        else:
            self.log_message("ERROR", result.message)
    
    def toggle_system(self):
        """切换系统运行状态（启动/停止）"""
        if self.controller.is_system_running:
            self.stop_system()
        else:
            self.start_system()
    
    def start_system(self):
        """启动系统"""
        result = self.controller.start_system()
        if result.success:
            self.system_status_label.setText("● 系统: 运行中")
            self.system_status_label.setStyleSheet("color: #27ae60; font-weight: bold; font-size: 14px;")
            
            self.system_btn.setText("⏹ 停止系统")
            self.system_btn.setProperty("class", "danger")
            self.system_btn.style().unpolish(self.system_btn)
            self.system_btn.style().polish(self.system_btn)
            
            self.log_message("INFO", "✅ 系统启动成功")
            self.log_message("INFO", f"📡 系统运行中，{result.data.get('active_count', 0)}个干扰机已激活")
        else:
            self.log_message("ERROR", result.message)
    
    def stop_system(self):
        """停止系统"""
        result = self.controller.stop_system()
        if result.success:
            self.system_status_label.setText("● 系统: 停止")
            self.system_status_label.setStyleSheet("color: #e74c3c; font-weight: bold; font-size: 14px;")
            
            self.system_btn.setText("▶ 启动系统")
            self.system_btn.setProperty("class", "success")
            self.system_btn.style().unpolish(self.system_btn)
            self.system_btn.style().polish(self.system_btn)
            
            self.log_message("INFO", "🛑 系统已停止")
        else:
            self.log_message("ERROR", result.message)
    
    def open_jammer_config(self):
        """打开干扰机配置窗口"""
        self.config_window = JammerConfigWindow(self.strategy_engine, self)
        self.config_window.show()
    
    def refresh_jammer_list_main(self):
        """刷新主界面干扰机列表"""
        jammers = self.controller.get_all_jammers()
        
        self.jammer_table.setRowCount(len(jammers))
        
        for i, jammer in enumerate(jammers):
            checkbox = QTableWidgetItem()
            checkbox.setCheckState(Qt.Unchecked)
            self.jammer_table.setItem(i, 0, checkbox)
            
            self.jammer_table.setItem(i, 1, QTableWidgetItem(jammer.jammer_id))
            jammer_type_cn = {"radar": "雷达干扰机", "communication": "通信干扰机"}.get(jammer.jammer_type, jammer.jammer_type)
            self.jammer_table.setItem(i, 2, QTableWidgetItem(jammer_type_cn))
            self.jammer_table.setItem(i, 3, QTableWidgetItem(jammer.ip if jammer.ip else ""))
            self.jammer_table.setItem(i, 4, QTableWidgetItem(f"{jammer.longitude:.6f}"))
            self.jammer_table.setItem(i, 5, QTableWidgetItem(f"{jammer.latitude:.6f}"))
            self.jammer_table.setItem(i, 6, QTableWidgetItem(f"{jammer.altitude:.1f}"))
            self.jammer_table.setItem(i, 7, QTableWidgetItem(f"{jammer.default_azimuth:.1f}"))
            self.jammer_table.setItem(i, 8, QTableWidgetItem(f"{jammer.default_elevation:.1f}"))
            
            active_item = QTableWidgetItem("是" if jammer.is_active else "否")
            active_item.setForeground(QColor("#27ae60") if jammer.is_active else QColor("#e74c3c"))
            self.jammer_table.setItem(i, 9, active_item)
            
            # 配置按钮
            if jammer.jammer_type in ['radar', 'communication']:
                config_btn = QPushButton("⚙️ 配置")
                config_btn.setProperty("class", "info")
                config_btn.setMinimumHeight(32)
                
                if jammer.jammer_type == 'radar':
                    config_btn.clicked.connect(lambda checked, row=i: self.open_radar_config_from_main(row))
                else:
                    config_btn.clicked.connect(lambda checked, row=i: self.open_communication_config_from_main(row))
                
                self.jammer_table.setCellWidget(i, 10, config_btn)
    
    def get_selected_jammer_ids_main(self):
        """获取主界面选中的干扰机ID"""
        selected_ids = []
        for i in range(self.jammer_table.rowCount()):
            checkbox = self.jammer_table.item(i, 0)
            if checkbox and checkbox.checkState() == Qt.Checked:
                jammer_id = self.jammer_table.item(i, 1).text()
                selected_ids.append(jammer_id)
        return selected_ids
    
    def add_jammer_main(self):
        """主界面添加干扰机"""
        dialog = AddJammerDialog(self)
        if dialog.exec_() == QDialog.Accepted:
            jammer_data = {
                'jammer_id': dialog.id_edit.text().strip(),
                'jammer_type': dialog.type_combo.currentText(),
                'ip': dialog.ip_edit.text().strip(),
                'jamming_mode': dialog.mode_combo.currentText(),
                'longitude': dialog.lon_edit.value(),
                'latitude': dialog.lat_edit.value(),
                'altitude': dialog.alt_edit.value(),
                'default_azimuth': dialog.azimuth_edit.value(),
                'default_elevation': dialog.elevation_edit.value(),
                'is_active': dialog.active_check.isChecked()
            }
            
            result = self.controller.add_jammer(jammer_data)
            if result.success:
                QMessageBox.information(self, "成功", result.message)
                self.refresh_jammer_list_main()
                self.update_map()
            else:
                QMessageBox.warning(self, "警告", result.message)
    
    def edit_jammer_main(self):
        """主界面编辑干扰机"""
        selected_ids = self.get_selected_jammer_ids_main()
        if len(selected_ids) != 1:
            QMessageBox.warning(self, "警告", "请选择一个干扰机进行编辑")
            return
        
        jammer_id = selected_ids[0]
        jammer = self.strategy_engine.get_jammer(jammer_id)
        if not jammer:
            QMessageBox.warning(self, "警告", f"找不到干扰机: {jammer_id}")
            return
        
        dialog = AddJammerDialog(self)
        dialog.id_edit.setText(jammer.jammer_id)
        dialog.id_edit.setReadOnly(True)
        dialog.type_combo.setCurrentText(jammer.jammer_type)
        dialog.mode_combo.setCurrentText(jammer.jamming_mode)
        dialog.ip_edit.setText(jammer.ip)
        dialog.lon_edit.setValue(jammer.longitude)
        dialog.lat_edit.setValue(jammer.latitude)
        dialog.alt_edit.setValue(jammer.altitude)
        dialog.azimuth_edit.setValue(jammer.default_azimuth)
        dialog.elevation_edit.setValue(jammer.default_elevation)
        dialog.active_check.setChecked(jammer.is_active)
        
        if dialog.exec_() == QDialog.Accepted:
            jammer_data = {
                'jammer_id': dialog.id_edit.text().strip(),
                'jammer_type': dialog.type_combo.currentText(),
                'ip': dialog.ip_edit.text().strip(),
                'jamming_mode': dialog.mode_combo.currentText(),
                'longitude': dialog.lon_edit.value(),
                'latitude': dialog.lat_edit.value(),
                'altitude': dialog.alt_edit.value(),
                'default_azimuth': dialog.azimuth_edit.value(),
                'default_elevation': dialog.elevation_edit.value(),
                'is_active': dialog.active_check.isChecked()
            }
            
            result = self.controller.update_jammer(jammer_data, jammer)
            if result.success:
                QMessageBox.information(self, "成功", result.message)
                self.refresh_jammer_list_main()
                self.update_map()
            else:
                QMessageBox.warning(self, "警告", result.message)
    
    def remove_jammer_main(self):
        """主界面移除干扰机"""
        selected_ids = self.get_selected_jammer_ids_main()
        if not selected_ids:
            QMessageBox.warning(self, "警告", "请选择要移除的干扰机")
            return
        
        reply = QMessageBox.question(
            self, "确认删除",
            f"确定要删除 {len(selected_ids)} 个干扰机吗？",
            QMessageBox.Yes | QMessageBox.No
        )
        
        if reply == QMessageBox.Yes:
            result = self.controller.remove_jammers(selected_ids)
            if result.success:
                QMessageBox.information(self, "成功", result.message)
                self.refresh_jammer_list_main()
                self.update_map()
            else:
                QMessageBox.warning(self, "警告", result.message)
    
    def toggle_jammer_active_main(self):
        """主界面切换干扰机激活状态"""
        selected_ids = self.get_selected_jammer_ids_main()
        if not selected_ids:
            QMessageBox.warning(self, "警告", "请选择要操作的干扰机")
            return
        
        result = self.controller.toggle_jammer_active(selected_ids)
        if result.success:
            QMessageBox.information(self, "成功", result.message)
            self.refresh_jammer_list_main()
            self.update_map()
        else:
            QMessageBox.warning(self, "警告", result.message)
    
    def open_radar_config_from_main(self, row_index):
        """从主界面打开雷达策略配置对话框"""
        if row_index >= self.jammer_table.rowCount():
            QMessageBox.warning(self, "警告", "无效的行索引")
            return
        
        jammer_id_item = self.jammer_table.item(row_index, 1)
        if not jammer_id_item:
            QMessageBox.warning(self, "警告", "无法获取干扰机ID")
            return
        
        jammer_id = jammer_id_item.text()
        jammer = self.controller.get_jammer(jammer_id)
        
        if not jammer:
            QMessageBox.warning(self, "警告", f"未找到干扰机: {jammer_id}")
            return
        
        if jammer.jammer_type != 'radar':
            QMessageBox.warning(self, "警告", "该功能仅支持雷达类型干扰机")
            return
        
        try:
            device_num = int(jammer_id.split('_')[-1])
        except (ValueError, IndexError):
            device_num = 1
        
        device_ip = jammer.ip if jammer.ip else '172.16.10.32'
        
        self.connection_manager.set_device_info(jammer_id, device_num, device_ip)
        
        dialog = RadarStrategyDialog(self, jammer_id=jammer_id)
        dialog.show()
    
    def open_communication_config_from_main(self, row_index):
        """从主界面打开通讯干扰机配置对话框"""
        if row_index >= self.jammer_table.rowCount():
            QMessageBox.warning(self, "警告", "无效的行索引")
            return
        
        jammer_id_item = self.jammer_table.item(row_index, 1)
        if not jammer_id_item:
            QMessageBox.warning(self, "警告", "无法获取干扰机ID")
            return
        
        jammer_id = jammer_id_item.text()
        jammer = self.controller.get_jammer(jammer_id)
        
        if not jammer:
            QMessageBox.warning(self, "警告", f"未找到干扰机: {jammer_id}")
            return
        
        if jammer.jammer_type != 'communication':
            QMessageBox.warning(self, "警告", "该功能仅支持通讯干扰机类型")
            return
        
        # 设置设备IP到连接管理器，确保连接使用正确的IP
        from jammer_connection_manager import JammerConnectionManager
        _conn_mgr = JammerConnectionManager()
        _conn_mgr.set_jammer_type(jammer_id, 'communication')
        _conn_mgr.set_device_info(jammer_id, 1, jammer.ip)
        # 打开对话框前重新加载配置，确保读取最新的IP
        self.controller.reload_jammer_config()
        
        dialog = CommunicationJammerDialog(self, jammer_id=jammer_id)
        dialog.show()
    
    def process_fusion_data_silently(self, message):
        """静默处理融合数据 - 根据目标类型自动控制干扰机"""
        result = self.controller.process_mqtt_message(message)
        
        if result.success:
            if result.data:
                target_count = result.data.get('target_count', 0)
                self.target_count_label.setText(f"目标数量: {target_count}")
                
                self.update_map()
        else:
            self.log_message("ERROR", result.message)
    
    def update_display(self):
        """更新显示"""
        # 从控制器获取统计信息
        stats = self.controller.get_statistics()
        
        # 更新活动干扰机数量
        self.active_jammers_label.setText(f"📡 活动干扰机: {stats['active_jammer_count']}")
        
        # 更新数据接收统计
        self.data_received_label.setText(f"📥 数据接收: {stats['data_received_count']}")
        self.command_sent_label.setText(f"📤 指令发送: {stats['command_sent_count']}")
        
        # 更新目标数量
        self.target_count_label.setText(f"🎯 目标数量: {stats['target_count']}")
        
        # 切换到地图tab时自动更新
        if self.tab_widget.currentIndex() == 1:
            self.update_map()
    
    def export_data(self):
        """导出数据"""
        try:
            filename = f"干扰机数据_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
            result = self.controller.export_data(filename)
            if result.success:
                self.log_message("INFO", result.message)
            else:
                self.log_message("ERROR", result.message)
        except Exception as e:
            self.log_message("ERROR", f"导出数据失败: {str(e)}")
    
    def export_log(self):
        """导出日志"""
        try:
            filename = f"系统日志_{datetime.now().strftime('%Y%m%d_%H%M%S')}.txt"
            with open(filename, 'w', encoding='utf-8') as f:
                f.write(self.log_text.toPlainText())
            self.log_message("INFO", f"✅ 日志已导出到: {filename}")
        except Exception as e:
            self.log_message("ERROR", f"导出日志失败: {str(e)}")
    
    def closeEvent(self, event):
        """窗口关闭事件"""
        if self.controller.is_system_running:
            self.stop_system()
        
        self.mqtt_client.disconnect()
        self.log_message("INFO", "👋 系统关闭完成")
        event.accept()
    
    def open_strategy_config(self):
        """打开策略配置对话框"""
        try:
            dialog = StrategyEncapsulationDialog(self)
            dialog.exec_()
        except Exception as e:
            self.log_message("ERROR", f"打开策略配置对话框失败: {str(e)}")

def main():
    """主程序入口"""
    app = QApplication(sys.argv)
    
    # 设置字体
    font = QFont("Microsoft YaHei", 9)
    app.setFont(font)
    
    # 设置应用程序样式
    app.setStyle("Fusion")
    
    window = MainWindow()
    window.show()
    
    sys.exit(app.exec_())

if __name__ == "__main__":
    main()