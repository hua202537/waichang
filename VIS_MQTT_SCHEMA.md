# 可视化 MQTT 对接说明（与当前代码一致）

## 1) 订阅主题

- `viz_events_steering`
- `viz_events_jamming_params`

## 2) 时间字段

- 字段名：`time_str`
- 格式：`YYYY-MM-DD HH:MM:SS`
- 时区：北京时间（UTC+8）

## 3) 前端最小映射

### 3.1 `viz_events_steering`

最小必用字段：

- `jammer_id`
- `azimuth`
- `elevation`
- `target_id`
- `time_str`

### 3.2 `viz_events_jamming_params`

最小必用字段：

- `jammer_id`
- `mode`
- `params`
- `success`
- `time_str`

## 4) 消息格式（真实发送）

### 4.1 `viz_events_steering`

```json
{
  "time_str": "2026-04-21 14:30:12",
  "type": "steering",
  "source": "distance_pointing",
  "jammer_id": "comm_1",
  "azimuth": 123.4,
  "elevation": 12.3,
  "target_id": 10001,
  "target_location": {
    "lon": 112.8756,
    "lat": 28.3534,
    "alt": 295.7317
  }
}
```

字段说明：

- `type` 固定为 `steering`
- `source` 表示触发来源（如 `default_pointing` / `distance_pointing` / `signal_strength_pointing` / `threat_level_pointing` / `success_rate_pointing`）
- 本主题当前不发送 `success`、`extra`

### 4.2 `viz_events_jamming_params`

```json
{
  "time_str": "2026-04-21 14:30:12",
  "type": "jamming_params",
  "source": "strategy_engine",
  "jammer_id": "comm_1",
  "jammer_type": "communication",
  "mode": "frequency_hopping",
  "params": {
    "channel": 1,
    "center_freq_hz": 5788250000.0,
    "bandwidth_hz": 100000000.0,
    "sweep_step_hz": 500000.0,
    "dwell_time_us": 50.0,
    "power_db": 4.0
  },
  "strategy_name": "某策略名称",
  "target_id": null,
  "target_location": {
    "lon": 112.8756,
    "lat": 28.3534,
    "alt": 295.7317
  },
  "success": true
}
```

字段说明：

- `type` 固定为 `jamming_params`
- `params` 会按 `mode` 选择对应参数后发送，规则如下：
  - `suppression`：`channel`, `center_freq_hz`, `power_db`
  - `barrage`：`channel`, `center_freq_hz`, `bandwidth_hz`, `comb_spacing_hz`, `power_db`
  - `frequency_hopping`：`channel`, `center_freq_hz`, `bandwidth_hz`, `sweep_step_hz`, `dwell_time_us`, `power_db`
  - `navigation_deception`：`target_lat`, `target_lon`, `target_alt`, `deception_mode`, `power_db`
  - 若上述字段都不存在：回退发送原始 `params`

## 5) 联调建议

1. 先订阅 `viz_events_steering`，确认角度事件连续收到
2. 再订阅 `viz_events_jamming_params`，确认 `mode/params/success`
3. 前端按“最小映射”先打通，再按需使用扩展字段

# 可视化 MQTT 对接说明（精简版）

仅保留以下两个主题：

- `viz_events_steering`
- `viz_events_jamming_params`

---

## 1. 时间字段约定

两个主题统一使用：

- `time_str`
- 格式：`YYYY-MM-DD HH:MM:SS`
- 时区：北京时间（UTC+8）
- 示例：`2026-04-21 14:30:12`

---

## 2. 前端字段映射（最终）

### 2.1 `viz_events_steering`

前端只取这 5 个字段：

- `jammer_id`
- `azimuth`
- `elevation`
- `target_id`
- `time_str`

### 2.2 `viz_events_jamming_params`

前端只取这 5 个字段：

- `jammer_id`
- `mode`
- `params`
- `success`
- `time_str`

---

## 3. 消息格式

### 3.1 主题：`viz_events_steering`

用途：干扰机转向事件（跟随目标后的方位角/俯仰角）。

示例：

```json
{
  "time_str": "2026-04-21 14:30:12",
  "type": "steering",
  "source": "distance_pointing",
  "jammer_id": "comm_1",
  "azimuth": 123.4,
  "elevation": 12.3,
  "target_id": 10001,
  "target_location": {
    "lon": 112.8756,
    "lat": 28.3534,
    "alt": 295.7317
  }
}
```

说明：

- 前端重点字段按第 2.1 节取值即可。
- 其余字段（`event/source/target_location/extra`）可选使用。

---

### 3.2 主题：`viz_events_jamming_params`

用途：干扰模式与参数事件（策略执行后下发的参数信息）。

示例：

```json
{
  "time_str": "2026-04-21 14:30:12",
  "event": "jamming_params",
  "source": "strategy_engine",
  "jammer_id": "comm_1",
  "jammer_type": "communication",
  "mode": "frequency_hopping",
  "params": {
    "_mode": "frequency_hopping",
    "channel": 1,
    "center_freq_hz": 5788250000.0,
    "bandwidth_hz": 100000000.0,
    "sweep_step_hz": 500000.0,
    "dwell_time_us": 50.0,
    "power_db": 4.0
  },
  "strategy_name": "某策略名称",
  "target_id": null,
  "target_location": {
    "lon": 112.8756,
    "lat": 28.3534,
    "alt": 295.7317
  },
  "success": true
}
```

说明：

- 前端重点字段按第 2.2 节取值即可。
- 其余字段（`event/source/jammer_type/strategy_name/target_location`）可选使用。

---

## 4. 联调步骤（建议）

1. 可视化先只订阅：`viz_events_steering`
2. 确认角度事件正常后，再订阅：`viz_events_jamming_params`
3. 按第 2 节做字段映射对齐即可

---

## 5. 字段逐行解释（用于前端对接）

### 5.1 `viz_events_steering` 字段解释

示例：

```json
{
  "time_str": "2026-04-21 14:30:12",
  "event": "steering",
  "source": "distance_pointing",
  "jammer_id": "comm_1",
  "azimuth": 123.4,
  "elevation": 12.3,
  "target_id": 10001,
  "target_location": {
    "lon": 112.8756,
    "lat": 28.3534,
    "alt": 295.7317
  },
  "success": true,
  "extra": {
    "distance_m": 1234.5
  }
}
```

- `time_str`：消息生成时间（北京时间）。
- `type`：事件类型，固定为 `steering`。
- `source`：触发来源（如 `distance_pointing`、`threat_level_pointing`）。
- `jammer_id`：干扰机ID。
- `azimuth`：方位角（单位：度）。
- `elevation`：俯仰角（单位：度）。
- `target_id`：关联目标ID（可能为空）。
- `target_location`：目标位置对象（可能为空）。
  - `lon`：目标经度。
  - `lat`：目标纬度。
  - `alt`：目标高度（米）。

前端最小取值字段：

- `jammer_id`
- `azimuth`
- `elevation`
- `target_id`
- `time_str`

### 5.2 `viz_events_jamming_params` 字段解释

示例：

```json
{
  "time_str": "2026-04-21 14:30:12",
  "type": "jamming_params",
  "source": "strategy_engine",
  "jammer_id": "comm_1",
  "jammer_type": "communication",
  "mode": "frequency_hopping",
  "params": {
    "channel": 1,
    "center_freq_hz": 5788250000.0,
    "bandwidth_hz": 100000000.0,
    "sweep_step_hz": 500000.0,
    "dwell_time_us": 50.0,
    "power_db": 4.0
  },
  "strategy_name": "某策略名称",
  "target_id": null,
  "target_location": {
    "lon": 112.8756,
    "lat": 28.3534,
    "alt": 295.7317
  },
  "success": true
}
```

- `time_str`：消息生成时间（北京时间）。
- `type`：事件类型，固定为 `jamming_params`。
- `source`：消息来源模块（当前通常为 `strategy_engine`）。
- `jammer_id`：干扰机ID。
- `jammer_type`：干扰机类型（`communication` / `radar`）。
- `mode`：干扰模式（如 `frequency_hopping`、`suppression`）。
- `params`：本次模式参数字典（会按 `mode` 选择对应字段发送）。
  - `suppression`：`channel:int`, `center_freq_hz:float`, `power_db:float`
  - `barrage`：`channel:int`, `center_freq_hz:float`, `bandwidth_hz:float`, `comb_spacing_hz:float`, `power_db:float`
  - `frequency_hopping`：`channel:int`, `center_freq_hz:float`, `bandwidth_hz:float`, `sweep_step_hz:float`, `dwell_time_us:float`, `power_db:float`
  - `navigation_deception`：`target_lat:float`, `target_lon:float`, `target_alt:float`, `deception_mode:string`, `power_db:float`
- `strategy_name`：命中的策略名称（可能为空）。
- `target_id`：关联目标ID（可能为空）。
- `target_location`：关联目标位置（可能为空）。
- `success`：本次参数下发是否成功。

前端最小取值字段：

- `jammer_id`
- `mode`
- `params`
- `success`
- `time_str`

