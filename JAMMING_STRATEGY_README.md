# 干扰策略执行系统 - 使用说明

## 1. 系统架构

```
┌─────────────────────────────────────────────────────────────────┐
│                        MQTT消息接收                              │
│                    (pg_data_processor_finish)                    │
└──────────────────────────────┬──────────────────────────────────┘
                               │
                               ▼
┌─────────────────────────────────────────────────────────────────┐
│                    JammingStrategyExecutor                       │
│  ┌─────────────────┐    ┌─────────────────────────────────────┐ │
│  │ parse_mqtt_msg  │───▶│  解析目标信息，识别目标类型          │ │
│  └─────────────────┘    └─────────────────────────────────────┘ │
│  ┌─────────────────┐    ┌─────────────────────────────────────┐ │
│  │ select_best     │───▶│  根据距离选择最近的干扰机            │ │
│  │ _jammer         │    └─────────────────────────────────────┘ │
│  └─────────────────┘    ┌─────────────────────────────────────┐ │
│  ┌─────────────────┐    │  从jamming_strategies.json读取策略  │ │
│  │ get_strategy    │───▶│                                     │ │
│  └─────────────────┘    └─────────────────────────────────────┘ │
└──────────────────────────┬──────────────────────────────────────┘
                           │
                           ▼
┌─────────────────────────────────────────────────────────────────┐
│                     RadarStrategies                              │
│  ┌─────────────────┐    ┌─────────────────────────────────────┐ │
│  │ execute_jamming │───▶│  执行实际的干扰控制                  │ │
│  │ _strategy       │    │  connect() → set_params() → ...     │ │
│  └─────────────────┘    └─────────────────────────────────────┘ │
└─────────────────────────────────────────────────────────────────┘
```

## 2. 文件说明

| 文件 | 说明 |
|------|------|
| `jamming_strategies.json` | 干扰策略配置文件，定义目标-干扰机-模式-参数映射 |
| `radar_strategies.py` | 雷达干扰策略类，包含策略加载和执行逻辑 |
| `jamming_strategy_executor.py` | MQTT消息处理与策略执行集成模块 |

## 3. 集成到主程序

### 3.1 基本用法

```python
from jamming_strategy_executor import JammingStrategyExecutor, TargetInfo, JammerInfo

# 1. 创建执行器
executor = JammingStrategyExecutor()

# 2. 添加干扰机
executor.add_jammer(JammerInfo(
    id="radar_jammer_1",
    name="雷达干扰机1号",
    jammer_type="radar",
    location=[112.8700, 28.3500, 0]
))

# 3. 模拟MQTT消息处理
def on_mqtt_message_received(topic, payload):
    # 解析消息
    executor.parse_mqtt_message(payload)
    
    # 处理目标，生成干扰命令
    results = executor.process_targets()
    
    # 打印摘要
    executor.print_summary()
    
    # 获取控制命令
    commands = executor.generate_control_commands()
    
    return commands
```

### 3.2 完整的MQTT回调示例

```python
import paho.mqtt.client as mqtt
from jamming_strategy_executor import JammingStrategyExecutor

class JammerControlSystem:
    def __init__(self):
        self.executor = JammingStrategyExecutor()
        
        # 添加干扰机
        self.executor.add_jammer(JammerInfo(
            id="radar_jammer_1",
            name="雷达干扰机1号",
            jammer_type="radar",
            location=[112.8700, 28.3500, 0]
        ))
        
        self.executor.add_jammer(JammerInfo(
            id="comm_jammer_1",
            name="通信干扰机1号",
            jammer_type="communication",
            location=[112.8800, 28.3550, 0]
        ))
    
    def on_message(self, client, userdata, msg):
        """MQTT消息回调"""
        try:
            import json
            payload = json.loads(msg.payload.decode())
            
            # 解析并处理目标
            targets = self.executor.parse_mqtt_message(payload)
            
            if targets:
                # 生成干扰策略
                results = self.executor.process_targets()
                
                # 执行干扰控制（连接设备时）
                # success, msg = self.executor.execute_all_commands(connect_devices=True)
                
                # 或仅获取命令
                commands = self.executor.generate_control_commands()
                
                # 发送到干扰机执行
                for cmd in commands:
                    self.send_jamming_command(cmd)
        
        except Exception as e:
            print(f"处理MQTT消息失败: {e}")
    
    def send_jamming_command(self, command):
        """发送干扰控制命令到干扰机"""
        # 这里实现发送到干扰机的逻辑
        print(f"发送命令: {command}")

# 使用
system = JammerControlSystem()
client = mqtt.Client()
client.on_message = system.on_message
client.connect("mqtt_broker_ip", 1883)
client.subscribe("pg_data_processor_finish")
client.loop_forever()
```

## 4. 配置文件结构

`jamming_strategies.json` 采用层级结构：

```json
{
  "四旋翼": {
    "雷达干扰机": {
      "suppress": {
        "rf_atten": "10",
        "center_freq": "3e9"
      }
    },
    "通信干扰机": {
      "suppress": {
        "rf_atten": "10",
        "center_freq": "3e9"
      }
    }
  },
  "战斗机": {
    "雷达干扰机": {
      "suppress": { "rf_atten": "0", "center_freq": "3e9" },
      "deception": { "slice_length": 100, "center_freq": "3e9" }
    },
    ...
  }
}
```

## 5. 策略参数说明

### 5.1 压制干扰 (suppress)
- `rf_atten`: 射频衰减 (dB)
- `center_freq`: 中心频率 (Hz)
- `pulse_rep_freq`: 脉冲重复频率 (Hz)

### 5.2 欺骗干扰 (deception)
- `slice_length`: 切片长度
- `receive_delay`: 接收延迟 (ms)
- `emit_delay`: 发射延迟 (ms)
- `repeated_times`: 重复次数
- `center_freq`: 中心频率 (Hz)

## 6. 运行演示

```bash
# 运行集成演示
python jamming_strategy_executor.py

# 运行单元测试
python test_radar_strategies.py
```

## 7. 扩展功能

### 7.1 添加新的目标类型

编辑 `jamming_strategies.json`，添加新的目标类型配置：

```json
{
  "新型目标": {
    "雷达干扰机": {
      "suppress": {
        "rf_atten": "0",
        "center_freq": "3e9"
      }
    }
  }
}
```

### 7.2 添加新的干扰模式

在 `radar_strategies.py` 的 `select_jamming_mode` 方法中添加新模式支持。

### 7.3 自定义干扰机选择策略

重写 `select_best_jammer` 方法，实现自定义的干扰机选择逻辑（如基于功率、可用性、距离等）。
