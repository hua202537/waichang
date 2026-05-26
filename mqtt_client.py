# mqtt_client_fixed.py
import time
import threading
import json
import logging
from typing import Optional, Callable
import paho.mqtt.client as mqtt
from PyQt5.QtCore import QObject, pyqtSignal, pyqtSlot, QTimer

# 导入策略执行引擎
from strategy_executor import get_strategy_executor

# 创建logger
logger = logging.getLogger(__name__)


class MQTTClient(QObject):
    """修复的MQTT客户端（使用PyQt信号，支持消息节流）"""
    
    # 定义信号
    connection_changed = pyqtSignal(bool)
    message_received = pyqtSignal(str, str)
    log_message = pyqtSignal(str, str)  # level, message
    command_generated = pyqtSignal(list)  # 新增：控制指令生成信号
    _start_timer = pyqtSignal()  # 用于跨线程启动定时器的信号
    
    def __init__(self):
        super().__init__()
        
        self.client = mqtt.Client()
        self.connected = False
        self.running = False
        self.thread = None
        
        # MQTT配置
        self.broker = "172.16.10.10"
        self.port = 1883
        # 只处理白名单内的 sensor_type（默认仅 AA00）
        self.allowed_sensor_types = {"AA00"}
        # AA02 频率缓存：按“目标ID+目标类别”区分，支持多目标同时缓存
        # key: "{target_id}|{target_class}"
        self._rf_cache_by_target = {}
        self.default_subscribe_topics = [
            "pg_data_processor_finish",
            "viz_events_steering",
            "viz_events_jamming_params",
        ]
        self._subscribe_mid_topic = {}
        self.username = "1"
        self.password = "1"
        self.client.username_pw_set(self.username, self.password)
        # 设置回调
        self.client.on_connect = self._on_connect
        self.client.on_message = self._on_message
        self.client.on_disconnect = self._on_disconnect
        self.client.on_subscribe = self._on_subscribe
        self.client.on_publish = self._on_publish
        
        # ========== 消息节流配置 ==========
        self._latest_message = None  # 存储最新消息
        self._message_count = 0  # 统计收到的消息数量
        self._dropped_count = 0  # 统计丢弃的消息数量
        self._last_send_time = 0  # 上次发送信号的时间
        self._message_buffer = {"topic": "", "message": ""}  # 消息缓冲区
        
        # 创建定时器用于节流发送（默认50ms间隔，即每秒最多20条）
        self._throttle_timer = QTimer()
        self._throttle_timer.timeout.connect(self._send_throttled_message)
        self._throttle_interval_ms = 50  # 50ms
        
        # 连接跨线程启动定时器的信号
        self._start_timer.connect(self._on_start_timer)
        
        # ========== 策略执行引擎 ==========
        self.strategy_executor = get_strategy_executor()
        self.auto_execute_strategy = False  # 已由 main_window 的 jammer_controller 统一处理，禁用此处的独立执行
    
    def set_throttle_interval(self, interval_ms: int):
        """设置消息节流间隔（毫秒）
        
        Args:
            interval_ms: 发送间隔，值越小处理越及时但可能堆积
                         推荐值: 50-100ms (每秒10-20条)
        """
        self._throttle_interval_ms = max(10, interval_ms)  # 最小10ms
        if self._throttle_timer.isActive():
            self._throttle_timer.setInterval(self._throttle_interval_ms)
        print(f"[MQTT] 消息节流间隔设置为: {self._throttle_interval_ms}ms")
    
    def _on_message(self, client, userdata, msg):
        """消息回调 - 带节流逻辑"""
        try:
            message = msg.payload.decode('utf-8')
            
            # 保存原始数据到文件
            self.save_mqtt_message(msg.topic, message)
            
            # 转换消息格式以兼容新协议
            converted_message = self._convert_message_format(msg.topic, message)
            if not converted_message:
                # 被 sensor_type 白名单过滤后，直接忽略
                return
            
            # ========== 消息节流逻辑 ==========
            self._message_count += 1
            
            # 更新最新消息缓冲区（覆盖旧消息）
            self._message_buffer["topic"] = msg.topic
            self._message_buffer["message"] = converted_message
            
            # 通过信号在主线程中启动定时器（解决跨线程问题）
            self._start_timer.emit()
            
        except Exception as e:
            self.log_message.emit("ERROR", f"❌ 消息解码失败: {str(e)}")

    def _convert_message_format(self, topic: str, message: str) -> str:
        """转换消息格式以兼容新协议
        
        Args:
            message: 原始消息
            
        Returns:
            str: 转换后的消息
        """
        try:
            data = json.loads(message)

            def _to_float(v):
                try:
                    return float(v)
                except (TypeError, ValueError):
                    return None

            def _target_key(target_id, target_class):
                return f"{target_id}|{str(target_class or '').strip()}"
            
            # 对融合主题做 sensor_type 白名单过滤（新旧格式统一生效）
            if topic == "pg_data_processor_finish" and self.allowed_sensor_types:
                sensor_type = str(data.get("sensor_type", "")).strip()
                if not sensor_type:
                    self.log_message.emit(
                        "INFO",
                        f"⏭️ 忽略缺少sensor_type的融合消息（允许: {sorted(self.allowed_sensor_types)}）"
                    )
                    return ""
                # AA02：仅提取并缓存频率，不进入干扰/转向流程
                if sensor_type == "AA02":
                    signal_info = data.get("signal_info", [])
                    updated = 0
                    for sig in signal_info:
                        target_id = sig.get("target_id")
                        target_class = sig.get("target_class", "")
                        rf_ghz = _to_float(sig.get("rf"))
                        if target_id is None or rf_ghz is None:
                            continue
                        key = _target_key(target_id, target_class)
                        new_pa = _to_float(sig.get("pa")) or 0.0
                        old = self._rf_cache_by_target.get(key)
                        # 同目标多路信号时，优先保留功率更高的一条
                        if old and old.get("pa", 0.0) > new_pa:
                            continue
                        self._rf_cache_by_target[key] = {
                            "rf_ghz": rf_ghz,
                            "rf_hz": rf_ghz * 1e9,
                            "target_id": target_id,
                            "target_class": target_class,
                            "pa": new_pa,
                            "ts": time.time(),
                        }
                        updated += 1
                    self.log_message.emit("INFO", f"🧠 记录AA02频率信息: {updated}条（仅缓存，不触发干扰）")
                    return ""
                if sensor_type not in self.allowed_sensor_types:
                    self.log_message.emit(
                        "INFO",
                        f"⏭️ 忽略非白名单sensor_type: {sensor_type}（允许: {sorted(self.allowed_sensor_types)}）"
                    )
                    return ""
                # AA00：把已缓存的 AA02 频率信息合并到目标上，供后续策略优选
                for target in data.get("target_info", []):
                    tid = target.get("id")
                    if tid is None:
                        continue
                    tclass = target.get("class", "")
                    # 先按“目标ID+类别”精确匹配，再回退到“同目标ID任意类别”
                    cache = self._rf_cache_by_target.get(_target_key(tid, tclass))
                    if not cache:
                        prefix = f"{tid}|"
                        for k, v in self._rf_cache_by_target.items():
                            if k.startswith(prefix):
                                cache = v
                                break
                    if cache:
                        target["rf_ghz"] = cache.get("rf_ghz")
                        target["rf_hz"] = cache.get("rf_hz")

            # 检测消息格式版本
            if self._is_new_format(data):
                # 新格式，转换为系统兼容的格式
                converted_data = self._convert_to_system_format(data)
                return json.dumps(converted_data, ensure_ascii=False)
            else:
                # 旧格式，直接返回
                return message
                
        except Exception as e:
            self.log_message.emit("ERROR", f"❌ 消息格式转换失败: {str(e)}")
            return message
    
    def _is_new_format(self, data: dict) -> bool:
        """检测是否为新格式消息
        
        Args:
            data: 消息数据
            
        Returns:
            bool: 是否为新格式
        """
        # 检查是否包含新格式的特征字段
        new_format_keys = ['target_info', 'sensor_type', 'sensor_list', 'sensor_group_id']
        return all(key in data for key in new_format_keys)
    
    def _convert_to_system_format(self, data: dict) -> dict:
        """将新格式转换为系统兼容的格式
        
        Args:
            data: 新格式数据
            
        Returns:
            dict: 系统兼容格式
        """
        # 系统兼容格式转换
        converted = {
            "time": data.get('time', int(time.time())),
            "sensor_type": data.get('sensor_type', "AA00"),
            "sensor_list": data.get('sensor_list', []),
            "sensor_group_id": data.get('sensor_group_id', 1),
            "target_number": data.get('target_number', 0),
            "target_info": []
        }
        
        # 处理目标信息
        for target in data.get('target_info', []):
            converted_target = {
                "type": target.get('type', "未知"),
                "class": target.get('class', ""),
                "id": target.get('id', 0),
                "location": target.get('location', [0.0, 0.0, 0.0]),
                "speed": target.get('speed', [0.0, 0.0, 0.0]),
                "acceleration": target.get('acceleration', []),
                "threat_value": target.get('threat_value', 0.0),
                "threat_grade": target.get('threat_grade', ""),
                "function": target.get('function', ""),
                "features": target.get('features', ""),
                "rf_ghz": target.get('rf_ghz'),
                "rf_hz": target.get('rf_hz'),
            }
            converted["target_info"].append(converted_target)
        
        return converted
    
    @pyqtSlot()
    def _on_start_timer(self):
        """在主线程中启动定时器"""
        if not self._throttle_timer.isActive():
            self._throttle_timer.start(self._throttle_interval_ms)
            #print(f"[MQTT] 启动节流定时器，间隔: {self._throttle_interval_ms}ms")

    def _send_throttled_message(self):
        """定时发送最新消息（节流核心逻辑）"""
        try:
            # 发送缓冲区中的最新消息
            if self._message_buffer["message"]:
                topic = self._message_buffer["topic"]
                message = self._message_buffer["message"]
                
                #print(f"[MQTT] 发送节流消息: topic={topic}, 收到计数={self._message_count}")
                
                # 发出信号（PyQt会自动处理线程间通信）
                self.message_received.emit(topic, message)
                
                # ========== 执行策略引擎 ==========
                if self.auto_execute_strategy:
                    try:
                        commands = self.strategy_executor.process_mqtt_message(message)
                        if commands:
                            # 发出控制指令信号
                            self.command_generated.emit(commands)
                            self.log_message.emit("INFO", 
                                f"🎯 策略执行完成，生成 {len(commands)} 条控制指令")
                    except Exception as e:
                        logger.error(f"策略执行失败: {e}")
                        self.log_message.emit("ERROR", f"❌ 策略执行失败: {str(e)}")
                
                # 统计丢弃的消息
                if self._message_count > 1:
                    dropped = self._message_count - 1
                    self.log_message.emit("INFO", 
                        f"📊 消息节流: 收到{self._message_count}条, 丢弃{dropped}条, 处理1条")
                
                # 重置计数器
                self._message_count = 0
                
                # 清空缓冲区
                self._message_buffer = {"topic": "", "message": ""}
                
                # 如果缓冲区为空，停止定时器以节省资源
            else:
                self._throttle_timer.stop()
                
        except Exception as e:
            self.log_message.emit("ERROR", f"❌ 发送节流消息失败: {str(e)}")

    def set_config(self, broker: str, port: int):
        """设置MQTT配置"""
        self.broker = broker
        self.port = port
    
    def _on_connect(self, client, userdata, flags, rc):
        """连接回调"""
        if rc == 0:
            self.connected = True
            self.connection_changed.emit(True)
            self.log_message.emit("INFO", f"✅ MQTT连接成功")
            # 订阅主题（支持多主题）
            for topic in self.default_subscribe_topics:
                result, mid = client.subscribe(topic, qos=1)
                if result == mqtt.MQTT_ERR_SUCCESS:
                    self._subscribe_mid_topic[mid] = topic
                    self.log_message.emit("DEBUG", f"发送订阅请求: {topic}，消息ID: {mid}")
                else:
                    self.log_message.emit("ERROR", f"订阅失败: {topic}，错误码: {result}")
        else:
            error_messages = {
                1: "不正确的协议版本",
                2: "无效的客户端标识符",
                3: "服务器不可用",
                4: "错误的用户名或密码",
                5: "未经授权"
            }
            error_msg = error_messages.get(rc, f"未知错误码: {rc}")
            self.log_message.emit("ERROR", f"❌ MQTT连接失败: {error_msg}")
    
    def save_mqtt_message(self, topic: str, message: str):
        """保存MQTT原始消息到文件（毫秒级时间戳）"""
        try:
            import os
            from datetime import datetime
            import json
            
            # 创建保存目录
            save_dir = "mqtt_data"
            os.makedirs(save_dir, exist_ok=True)
            
            # 生成毫秒级时间戳文件名
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")[:-3]  # 精确到毫秒
            filename = f"{timestamp}_{topic.replace('/', '_')}.json"
            filepath = os.path.join(save_dir, filename)
            
            # 构造保存的数据
            data_to_save = {
                "topic": topic,
                "timestamp": datetime.now().isoformat(),
                "message": json.loads(message) if message else {},
                "size_bytes": len(message)
            }
            
            # 保存到文件
            with open(filepath, 'w', encoding='utf-8') as f:
                json.dump(data_to_save, f, ensure_ascii=False, indent=2)
            
            
        except json.JSONDecodeError:
            # 如果消息不是JSON，保存为文本格式
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")[:-3]
            filename = f"{timestamp}_{topic.replace('/', '_')}.txt"
            filepath = os.path.join(save_dir, filename)
            
            with open(filepath, 'w', encoding='utf-8') as f:
                f.write(f"Topic: {topic}\n")
                f.write(f"Timestamp: {datetime.now().isoformat()}\n")
                f.write(f"Size: {len(message)} bytes\n")
                f.write("\n" + "="*50 + "\n\n")
                f.write(message)
                
            self.log_message.emit("DEBUG", f"📥 保存MQTT消息到: {filename}")
            
        except Exception as e:
            self.log_message.emit("ERROR", f"保存MQTT消息失败: {str(e)}")
    
    def _on_disconnect(self, client, userdata, rc):
        """断开连接回调"""
        self.connected = False
        self.connection_changed.emit(False)
        if rc == 0:
            self.log_message.emit("INFO", "🔌 MQTT连接正常断开")
        else:
            self.log_message.emit("WARNING", f"⚠️ MQTT连接意外断开")
    
    def _on_subscribe(self, client, userdata, mid, granted_qos):
        """订阅成功回调"""
        topic = self._subscribe_mid_topic.pop(mid, "unknown_topic")
        qos = granted_qos[0] if granted_qos else "?"
        self.log_message.emit("INFO", f"📡 已订阅主题: {topic} (QoS: {qos})")
    
    def _on_publish(self, client, userdata, mid):
        """发布成功回调"""
        pass  # 可以添加日志记录
    
    def _run_mqtt_loop(self):
        """运行MQTT循环"""
        try:
            self.log_message.emit("INFO", f"🔗 正在连接到MQTT服务器: {self.broker}:{self.port}")
            self.client.connect(self.broker, self.port, 60)
            self.client.loop_forever()
        except Exception as e:
            self.log_message.emit("ERROR", f"❌ MQTT连接异常: {str(e)}")
            self.connected = False
            self.connection_changed.emit(False)
    
    def connect(self):
        """连接MQTT服务器"""
        if self.thread and self.thread.is_alive():
            self.log_message.emit("WARNING", "MQTT客户端已在运行")
            return
        
        try:
            self.running = True
            self.thread = threading.Thread(target=self._run_mqtt_loop, daemon=True)
            self.thread.start()
            return True
        except Exception as e:
            self.log_message.emit("ERROR", f"❌ 启动MQTT线程失败: {str(e)}")
            return False
    
    def subscribe(self, topic: str, qos: int = 1) -> bool:
        """订阅主题"""
        if self.connected:
            result, mid = self.client.subscribe(topic, qos)
            return result == mqtt.MQTT_ERR_SUCCESS
        return False
    
    def publish(self, topic: str, message: str) -> bool:
        """发布消息"""
        if self.connected:
            try:
                result = self.client.publish(topic, message, qos=1)
                if result.rc == mqtt.MQTT_ERR_SUCCESS:
                    return True
                else:
                    self.log_message.emit("ERROR", f"发布失败，错误码: {result.rc}")
                    return False
            except Exception as e:
                self.log_message.emit("ERROR", f"发布消息异常: {str(e)}")
                return False
        else:
            self.log_message.emit("WARNING", "MQTT未连接，无法发布消息")
            return False
    
    def disconnect(self):
        """断开MQTT连接"""
        self.running = False
        if self.connected:
            try:
                self.client.disconnect()
                self.log_message.emit("INFO", "已发送断开连接请求")
            except Exception as e:
                self.log_message.emit("ERROR", f"断开连接异常: {str(e)}")
    
    def is_connected(self) -> bool:
        """检查是否连接"""
        return self.connected
    
    def set_auto_execute_strategy(self, enabled: bool):
        """设置是否自动执行策略
        
        Args:
            enabled: 是否启用自动执行
        """
        self.auto_execute_strategy = enabled
        status = "启用" if enabled else "禁用"
        self.log_message.emit("INFO", f"🔄 自动策略执行已{status}")
    
    def update_jammer_status(self, jammer_id: str, is_active: bool):
        """更新干扰机状态
        
        Args:
            jammer_id: 干扰机ID
            is_active: 是否激活
        """
        if self.strategy_executor:
            self.strategy_executor.update_jammer_status(jammer_id, is_active)
            status = "激活" if is_active else "空闲"
            self.log_message.emit("INFO", f"📡 干扰机 {jammer_id} 状态更新为: {status}")
    
    def reload_strategies(self):
        """重新加载策略配置"""
        if self.strategy_executor:
            self.strategy_executor._load_response_strategies()
            self.strategy_executor._load_trigger_conditions()
            self.strategy_executor._load_condition_modules()
            self.log_message.emit("INFO", "🔄 策略配置已重新加载")