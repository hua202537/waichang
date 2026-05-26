## 工程概览

本工程是一个用于**干扰机控制与策略选择**的应用，包含：

- **UI 层**：基于 PyQt5 的主窗口与配置对话框（`main_window.py` 等），负责操作入口和态势展示。
- **业务控制层**：`jammer_controller.py` 负责协调 UI、策略引擎、MQTT、连接管理器。
- **策略与控制引擎层**：
  - `strategy_engine.py`：当前主链路的策略 + 设备控制引擎（面向真实雷达/通导设备）。
  - `strategy_executor.py`：基于配置文件的 MQTT 策略执行引擎（尚未接入 UI 主链路）。
- **设备控制层**：`radar_ctl/*`、`comm_nav_ctl/*` 中对雷达与通导设备的封装。
- **MQTT 与策略封装**：`mqtt_client.py` 与 `strategy_encapsulations/*` 负责数据接入和策略配置。

---

## 核心模块与职责

- **入口与 UI 层**
  - `main_window.py`
    - 主程序入口（`if __name__ == "__main__": main()`）。
    - `MainWindow` 负责：
      - 创建 `StrategyEngine`、`JammerController`、`MQTTClient`、`JammerConnectionManager`。
      - 初始化 UI（系统控制、干扰机管理、态势图显示等）。
      - 响应“开启干扰”“策略配置”“MQTT 连接”等按钮事件。
      - 接收 MQTT 消息并转交给业务层处理。

- **业务控制层**
  - `jammer_controller.py`
    - `JammerController`：UI 与策略/设备之间的业务中枢：
      - 管理干扰机（增删改、激活/禁用）。
      - 统一实现系统启停（`start_system`/`stop_system`）、干扰开关（`toggle_jamming`）。
      - 处理融合数据（`process_mqtt_message`），驱动 `StrategyEngine` 更新目标、生成转向命令。
      - 通过 MQTT 发布 `jammer_steering/{id}` 主题下发转向控制。

- **策略与控制引擎层（主链路）**
  - `strategy_engine.py`
    - `StrategyEngine`：
      - 维护干扰机列表 `self.jammers` 及其位置/模式/连接信息。
      - 管理干扰开关：`enable_jamming` / `disable_jamming` / `is_jamming_active`。
      - 实现干扰模式开关逻辑：
        - `generate_jamming_commands` / `start_jamming_all` / `stop_jamming_all`。
        - 根据干扰机类型调用 `_start_radar_jamming` / `_start_comm_jamming` / `stop_jamming_with_config`。
      - 处理融合数据：
        - `process_fusion_data` → 解析目标 → `update_targets`。
        - `select_best_target` / `generate_steering_commands` → 供 `JammerController` 下发转向控制。
      - 高级自动控制：
        - `load_target_response_strategies`、`auto_control_jammer_by_target` 结合策略封装文件，按目标类型选择干扰模式并下发控制。

- **策略执行引擎层（备用链路）**
  - `strategy_executor.py`
    - `StrategyExecutor`：
      - 从 `strategy_encapsulations/response_strategies/*.json` 加载：
        - 目标响应策略（目标类型 → 策略集合）。
        - 触发条件（`trigger_conditions.json` + `条件/*.py` 动态模块）。
      - 整体流程：
        - `parse_mqtt_data`：解析 MQTT JSON，生成 `TargetInfo` 列表。
        - `get_strategies_for_target`：按目标类型查出策略集合。
        - `select_best_jammer`：按距离和类型匹配选择最合适干扰机。
        - `evaluate_condition`：按配置或动态条件模块判断是否触发。
        - `generate_control_command`：计算方位角/俯仰角并构造 `ControlCommand`。
        - `send_control_command`：目前仅记录日志，实际设备下发尚未实现。
    - `get_strategy_executor()` 提供单例，被 `mqtt_client.py` 使用，但主 UI 未消费其 `command_generated` 信号。

- **设备控制层**
  - `radar_ctl/radar_strategies.py`
    - 封装雷达干扰模式（压制、欺骗、单音、噪声等），提供：
      - `start_blanket_jamming` / `stop_blanket_jamming`
      - `start_tone_jamming` / `stop_tone_jamming`
      - `start_deception_jamming` / `stop_deception_jamming`
    - 被 `StrategyEngine` 和部分 demo 代码调用。
  - `comm_nav_ctl/PanTiltController.py`
    - 通导设备控制封装：
      - 转台控制：`set_angle` 等。
      - 干扰控制：`start_suppression_with_config` / `start_blocking_interference` / `stop_interference` 等。
    - 由 `StrategyEngine` 通过 `self.pan_tilt_controllers` 管理并调用。

- **MQTT 与策略封装**
  - `mqtt_client.py`
    - `MQTTClient`：
      - 连接指定 broker，订阅 `pg_data_processor_finish` 主题。
      - 通过 `message_received` 信号把消息推给 `MainWindow.on_mqtt_message`。
      - 可选自动策略执行：`auto_execute_strategy=True` 时调用 `StrategyExecutor.process_mqtt_message`，并通过 `command_generated` 信号发出策略层控制指令（目前 UI 未处理）。
      - 将收到的原始消息按时间戳保存到 `mqtt_data/`。
  - `strategy_encapsulation_dialog.py` / `jamming_strategy_dialog.py`
    - 提供策略封装配置 UI，对 `strategy_encapsulations` 下的 JSON 文件进行增删改。

---

## UI → 策略 → 控制 调用链（主链路）

主链路不依赖 `StrategyExecutor`，而是直接通过 `StrategyEngine` 落到具体设备控制：

```mermaid
flowchart LR
  uiMain["MainWindow(UI)"] --> jammerCtrl["JammerController"]
  jammerCtrl --> stratEng["StrategyEngine"]
  stratEng --> radarStrat["RadarStrategies"]
  stratEng --> panTilt["PanTiltController"]
  mqttClient["MQTTClient"] --> uiMain
  mqttClient --> jammerCtrl
```

- **系统启动链路**
  - `MainWindow.start_system` →
  - `JammerController.start_system`：
    - 检查有无激活干扰机 + MQTT 是否已连接。
    - 标记 `is_system_running=True`，调用 `StrategyEngine.start_jammers()`（当前主要为占位）。

- **“开启干扰”按钮链路**
  - UI：
    - `MainWindow.jamming_btn` / `MainWindow.jamming_control_btn` 点击 →
    - `MainWindow.toggle_jamming`：根据按钮选中状态决定 `enable`。
  - 业务逻辑：
    - `JammerController.toggle_jamming(enable)`：
      - 更新 `self.is_jamming_enabled`。
      - 若 `enable=True`：
        - `StrategyEngine.enable_jamming()` 设置开关标志。
        - `StrategyEngine.start_jamming_all()` → `generate_jamming_commands(enable=True)`：
          - 对每个激活干扰机调用 `start_jamming_with_config`：
            - 雷达：`_start_radar_jamming` → 调用 `RadarStrategies.start_*`。
            - 通导：`_start_comm_jamming` → 调用 `PanTiltController` 相关方法。
          - 产生一批 `ControlCommand(power=1.0)`。
        - `JammerController._send_jamming_command(cmd)`：
          - 雷达：再次调用 `RadarStrategies.start_blanket_jamming/stop_blanket_jamming`（目前有一定重复）。
          - 通导：`PanTiltController.start_suppression_with_config/stop_interference`。
      - 若 `enable=False`：
        - `StrategyEngine.disable_jamming()`。
        - `StrategyEngine.stop_jamming_all()` → 对每个激活干扰机调用 `stop_jamming_with_config` 停止对应模式。
        - 同样通过 `_send_jamming_command` 下发停止命令。

- **MQTT 融合数据驱动转向链路**
  - `MQTTClient._on_message`：
    - 接收并节流 MQTT 消息 → 发射 `message_received(topic, message)` 信号。
  - `MainWindow.on_mqtt_message`：
    - 对 `topic == "pg_data_processor_finish"`：调用 `process_fusion_data_silently(message)`。
  - `MainWindow.process_fusion_data_silently` →
    - `JammerController.process_mqtt_message(message)`：
      - 清理/解析 JSON。
      - `StrategyEngine.process_fusion_data("pg_data_processor_finish", json.dumps(data))`：
        - 存档数据到 `DataStorage`。
        - 解析为 `TargetInfo` 列表，保存到 `StrategyEngine.current_targets`。
      - 生成 UI 显示用的简化 `current_targets`，若目标类型为“四旋翼”且系统运行中：
        - `StrategyEngine.auto_control_jammer_by_target(…)`：
          - 结合 `target_response_strategies.json` / 封装配置决定干扰模式和设备。
      - 若系统运行中：
        - `_generate_and_send_steering_commands`：
          - `StrategyEngine.generate_steering_commands()`：
            - 对每个激活干扰机选择最佳目标，计算方位角/俯仰角，生成 `ControlCommand(power=0)`。
          - `_send_steering_command`：
            - 通过 MQTT 发布 `jammer_steering/{jammer_id}`，并更新 `jammer.azimuth/elevation`。

- **第二条 MQTT → 策略 → 控制 链（当前未接主链）**
  - `MQTTClient._send_throttled_message` 中：
    - 若 `auto_execute_strategy=True`：
      - 调用 `StrategyExecutor.process_mqtt_message(message)`：
        - 内部完成“解析目标 → 选策略 → 选干扰机 → 评估条件 → 生成 `ControlCommand` → `send_control_command`（仅日志）”。
      - 若生成了指令列表 `commands`：通过 `command_generated` 信号发出。
  - 当前 `MainWindow` **没有连接** `command_generated`，因此这条链路对真实设备没有直接影响，仅用于日志/逻辑验证。

---

## 主链路 vs 非主链路代码分类（含疑似无用 / demo 代码）

为便于维护，这里将代码按是否在“UI → JammerController → StrategyEngine → 设备”主链路中使用进行分类。

- **主链路核心代码（实际运行必需）**
  - `main_window.py`
  - `jammer_controller.py`
  - `strategy_engine.py`
  - `mqtt_client.py`
  - `radar_ctl/radar_strategies.py`
  - `comm_nav_ctl/PanTiltController.py`
  - `jammer_connection_manager.py`
  - `strategy_encapsulation_dialog.py`
  - `jamming_strategy_dialog.py`
  - `strategy_encapsulations/*` 中的 JSON 配置及 `条件/*.py`（动态条件模块本身有用，`__main__` 测试部分仅用于调试）。

- **备用/规划中的功能**
  - `strategy_executor.py`
    - 逻辑结构完整但未接到主 UI，仅通过 `MQTTClient.command_generated` 信号向外暴露控制指令。
    - 适合作为未来“自动策略模式”的决策层，建议与 `StrategyEngine` / `JammerController` 通过统一的 `ControlCommand` 接口集成。

- **demo / 示例 / 测试代码（非主链路，可视为低风险修改对象）**
  - 独立示例控制系统与策略执行器：
    - `jammer_control.py`：`JammerControlSystem` + `main()`，构造一组干扰机与目标，演示周期性控制循环。
    - `jamming_strategy_executor.py`：早期版干扰策略执行器，功能与 `strategy_engine.py + radar_strategies.py` 部分重叠。
  - MQTT 仿真与服务脚本：
    - `mqtt_target_simulator.py`：模拟目标并通过 MQTT 推送。
    - `mqtt_serve.py`：MQTT 服务端/桥接示例。
  - 厂家/设备示例代码：
    - `radar_ctl/radar_code1/jammingmode_example.py`
    - `radar_ctl/radar_code1/blanketmode_example.py`
    - `radar_ctl/radar_code1/sinnoise_example.py`
    - `radar_ctl/radar_code1/pulsemode_example.py`
    - `radar_ctl/radar_code1/pantilt_example.py`
    - `radar_ctl/radar_code1/realtimemode_example.py`
    - `radar_ctl/radar_code2/jammingmode_example.py`
    - `radar_ctl/radar_code2/blanketmode_example.py`
    - `radar_ctl/radar_code2/pantilt_example.py`
    - `radar_ctl/radar_code1/ signaledge_ui_api.py`
    - `radar_ctl/radar_code2/signaledge_ui_api.py`
  - 通导 API 与条件模块中的测试入口：
    - `comm_nav_ctl/tongdao_api.py` 中的 `if __name__ == "__main__":` 测试代码。
    - `strategy_encapsulations/条件/*.py` 中的 `if __name__ == "__main__":` 测试代码。
  - `strategy_engine.py` 内联的测试函数：
    - `test_strategy_engine()` 及对应的 `if __name__ == "__main__":` 区块，仅用于策略引擎离线验证。

> 建议：将上述 demo/测试文件在 README 或本文件中明确标注为“示例/测试代码”，生产部署时可不随主程序发布或放入单独的 `examples/` 目录中。

---

## 策略模块分析：StrategyEngine vs StrategyExecutor

- **`StrategyEngine` 的定位**
  - 面向**实装设备**，紧耦合雷达/通导 API：
    - 负责处理目标/干扰机的几何关系（距离、方位角、仰俯角）。
    - 结合策略封装配置生成实际下发的干扰模式指令（调用 `RadarStrategies`、`PanTiltController` 等）。
  - “策略”的表现形式主要是：
    - 从封装 JSON 读取模式与参数（频率、带宽、功率、延迟等）。
    - 在 `auto_control_jammer_by_target` 中通过 `target_response_strategies.json` 将目标类型映射到封装名称，再驱动干扰机转向 + 开干扰。

- **`StrategyExecutor` 的定位**
  - 更偏向“**决策/推理层**”：
    - 输入：MQTT 消息中的目标集。
    - 决策：根据目标类型找到响应策略集合，为每个策略评估触发条件，选择最合适的干扰机。
    - 输出：统一的 `ControlCommand`（`jammer_id`、`target_id`、方位角、仰俯角、功率、策略名称）。
  - 当前缺陷：
    - `send_control_command` 仅记录日志，缺少真实的网络/设备调用。
    - 其生成的 `ControlCommand` 未被主控层（`JammerController`/`StrategyEngine`）统一消费。

- **建议的分层与集成方式**
  - 将系统划分为三层：
    - **决策层（Decision / Strategy Layer）**：
      - 以 `StrategyExecutor` 为核心，负责“选目标 + 选干扰机 + 选模式 + 评估条件”。
      - 对外只输出统一的 `ControlCommand` 与“干扰动作描述”（例如：针对目标 X，干扰机 Y，采用模式 Z）。
    - **执行层（Execution Layer）**：
      - 由 `StrategyEngine`、`RadarStrategies`、`PanTiltController` 组成。
      - 接收 `ControlCommand` 或更高层的动作描述，将其翻译成设备 API 调用。
      - 统一检查干扰开关状态与安全约束（见下一节的状态机设计）。
    - **编排层（Orchestration / Application Layer）**：
      - 由 `JammerController` + `MainWindow` 组成，负责模式切换（手动/自动）、系统启停与 UI 展示。
  - 集成方向：
    - 将 `MQTTClient.command_generated` 信号连接到 `JammerController` 新增的处理入口，例如：
      - `JammerController.on_strategy_commands_generated(commands: List[StrategyExecutor.ControlCommand])`
    - 在该入口中，将 `StrategyExecutor.ControlCommand` 映射/转换为 `strategy_engine.ControlCommand` 或直接调用 `StrategyEngine` 的“执行层接口”（例如新增 `apply_decision_command`）。
    - 所有设备下发仍通过 `StrategyEngine` 路径完成，以便统一维护状态与安全逻辑。

---

## 干扰开关状态机与安全控制设计

在当前实现中，干扰开关逻辑主要由布尔量 `is_jamming_enabled` + `toggle_jamming` 驱动，建议引入一个小型状态机以增强可控性与安全性。

- **状态定义**
  - `Idle`：系统未运行或没有激活干扰机，禁止发射。
  - `Armed`：系统已运行、干扰机激活，允许“预备状态”（例如仅转向、设备上电但未打开功放）。
  - `Jamming`：实际辐射干扰打开状态，需满足一系列安全前提条件。

- **状态转换建议**
  - `Idle -> Armed`：
    - 前提：
      - `JammerController.start_system()` 成功。
      - 至少有一个激活干扰机。
      - 可选：设备自检 OK（温度/电流/功放告警正常）。
  - `Armed -> Jamming`：
    - 由“开启干扰”按钮触发：
      - `JammerController.toggle_jamming(True)` 在内部检查：
        - 当前状态为 `Armed`。
        - `StrategyEngine` 报告无关键故障（可通过新增接口暴露）。
        - 所有即将执行干扰的参数校验通过（频率/功率/带宽合法且在安全范围）。
  - `Jamming -> Armed`：
    - 由“关闭干扰”按钮触发或出现告警时自动降级。
  - 任何状态 → `Idle`：
    - 系统停止或硬件故障时强制回到 `Idle`。

- **在代码中的落地点（设计）**
  - 在 `strategy_engine.py` 中新增简单的状态枚举与存储（例如 `self.jamming_state`），并用线程锁保护。
  - 为 `JammerController.toggle_jamming` 增加前置检查：
    - 若当前不是 `Armed`，则拒绝进入 `Jamming` 并在 UI 输出原因。
  - 在 `_start_radar_jamming` / `_start_comm_jamming` 中增加参数合法性判定：
    - 频率范围、带宽、功率、占空比等超过阈值时拒绝执行，并通过日志/错误消息返回。
  - 将未来来自 `StrategyExecutor` 的命令统一交由 `StrategyEngine` 执行时，同样查询状态机与安全条件：
    - 例如：只允许在 `Jamming` 状态下真正打开功放，在 `Armed` 状态下只允许转向与设备上电。

---

## 测试与验证计划（代码层面与联调层面）

为验证策略逻辑与干扰开关功能，建议按以下层次设计测试：

- **单元测试 / 逻辑测试（离线、无硬件）**
  - 针对 `StrategyEngine`：
    - `select_best_target`：构造不同类型与位置的目标，验证雷达型干扰机优先选中空中/雷达目标，通导型干扰机优先选中通信/导航目标。
    - `generate_steering_commands`：给定固定干扰机与目标坐标，断言输出方位角/仰俯角是否在预期范围。
    - `auto_control_jammer_by_target`：在 mock 的 `connection_manager`/`mqtt_client` 下，验证调用路径与封装策略选择是否正确。
  - 针对 `StrategyExecutor`：
    - 用小型 JSON 配置和 MQTT 消息样本验证：
      - 目标类型 → 策略集合映射正确。
      - 条件评估逻辑正确（包括动态条件模块）。
      - `select_best_jammer` 对不同策略名称能正确过滤雷达/通导干扰机。
    - 将 `send_control_command` 替换为可注入的回调（或 mock），断言调用参数正确。

- **仿真 / 回放测试（不接硬件）**
  - 使用 `mqtt_target_simulator.py` 或新增“日志回放脚本”：
    - 将保存于 `mqtt_data/` 下的消息按时间顺序重放。
    - 观察 UI 中的目标数量、干扰机转向情况、干扰开关状态变化。
  - 重点场景：
    - 无目标 / 多目标 / 目标闪现与快速出界。
    - 目标类型切换（例如从“未知”变为“四旋翼”）时策略是否稳定。
    - 多台干扰机同时参与时的选取与分工情况。

- **联调与安全演练（接真实硬件）**
  - 在 `StrategyEngine` 增加“仿真模式”开关：
    - 仿真模式下只打印将要执行的设备命令，不真正调用底层 API。
  - 联调步骤建议：
    1. 在仿真模式下，连接真实 MQTT 与设备网络，验证所有角度与模式计算正确。
    2. 启用真实转向但关闭功放，观察云台动作与目标跟踪的准确性。
    3. 在受控环境下按从简到繁的顺序打开功放：
       - 单目标、单干扰机；
       - 单目标、多干扰机协同；
       - 多目标、自动策略模式。
    4. 对硬件告警（温度/电流/通讯失败等）设计回退策略，验证系统能及时从 `Jamming` 降级到 `Armed`/`Idle`。

---

## 总结

通过以上结构梳理与设计：

- 已经明确了**主调用链**（`MainWindow` → `JammerController` → `StrategyEngine` → 设备）与备用策略链（`StrategyExecutor`）。
- 将 demo/测试/示例代码从主逻辑中**逻辑隔离**，便于后续重构与发布裁剪。
- 为“策略决策 vs 设备执行”的解耦、干扰开关**状态机与安全控制**以及分层测试方案提供了具体落地思路，可作为后续代码修改与联调的设计依据。

