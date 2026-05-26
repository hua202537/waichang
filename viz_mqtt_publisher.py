import json
from dataclasses import asdict, is_dataclass
from datetime import datetime, timedelta
from typing import Any, Dict, Iterable, Optional


def _now_bj_time_str() -> str:
    # 北京时间字符串，格式：YYYY-MM-DD HH:MM:SS
    bj_time = datetime.utcnow() + timedelta(hours=8)
    return bj_time.strftime("%Y-%m-%d %H:%M:%S")


def _safe_json_dumps(obj: Any) -> str:
    def default(o: Any):
        if is_dataclass(o):
            return asdict(o)
        if hasattr(o, "__dict__"):
            return dict(o.__dict__)
        return str(o)

    return json.dumps(obj, ensure_ascii=False, default=default)


class VizMqttPublisher:
    """
    与可视化对接的 MQTT 发布器（只做“发布”，不参与控制逻辑）。

    约定 topic 前缀：viz/
    - viz_jammers_snapshot
    - viz_targets_snapshot
    - viz_events_steering
    - viz_events_jamming_params
    """

    def __init__(self, mqtt_client, topic_prefix: str = "viz"):
        self.mqtt_client = mqtt_client
        self.topic_prefix = topic_prefix.strip("/ ")

    def _topic(self, suffix: str) -> str:
        suffix = suffix.strip("/ ").replace("/", "_")
        return f"{self.topic_prefix}_{suffix}"

    def publish_jammers_snapshot(self, jammers: Iterable[Any], connection_manager: Any = None) -> bool:
        items = []
        for j in jammers:
            item = {
                "jammer_id": getattr(j, "jammer_id", ""),
                "jammer_type": getattr(j, "jammer_type", ""),
                "ip": getattr(j, "ip", ""),
                "longitude": getattr(j, "longitude", None),
                "latitude": getattr(j, "latitude", None),
                "altitude": getattr(j, "altitude", None),
                "is_active": bool(getattr(j, "is_active", False)),
                "azimuth": getattr(j, "azimuth", None),
                "elevation": getattr(j, "elevation", None),
                "default_azimuth": getattr(j, "default_azimuth", None),
                "default_elevation": getattr(j, "default_elevation", None),
                "power": getattr(j, "power", None),
                "jamming_mode": getattr(j, "jamming_mode", None),
            }
            if connection_manager and item["jammer_id"]:
                try:
                    item["connected"] = bool(connection_manager.is_connected(item["jammer_id"]))
                except Exception:
                    item["connected"] = None
            items.append(item)

        payload = {
            "time_str": _now_bj_time_str(),
            "jammers": items,
        }
        return bool(self.mqtt_client and self.mqtt_client.publish(self._topic("jammers/snapshot"), _safe_json_dumps(payload)))

    def publish_targets_snapshot(self, targets: Any) -> bool:
        payload = {"time_str": _now_bj_time_str(), "targets": targets}
        return bool(self.mqtt_client and self.mqtt_client.publish(self._topic("targets/snapshot"), _safe_json_dumps(payload)))

    def publish_steering_event(
        self,
        jammer_id: str,
        azimuth: float,
        elevation: float,
        *,
        target_id: Optional[Any] = None,
        target_location: Optional[Dict[str, float]] = None,
        source: str = "auto",
        success: Optional[bool] = None,
        extra: Optional[Dict[str, Any]] = None,
    ) -> bool:
        # 按可视化约定，steering 主题仅发送核心字段
        payload: Dict[str, Any] = {
            "time_str": _now_bj_time_str(),
            "type": "steering",
            "source": source,
            "jammer_id": jammer_id,
            "azimuth": float(azimuth),
            "elevation": float(elevation),
            "target_id": target_id,
            "target_location": target_location,
        }
        return bool(self.mqtt_client and self.mqtt_client.publish(self._topic("events/steering"), _safe_json_dumps(payload)))

    def _select_params_by_mode(self, mode: str, params: Dict[str, Any]) -> Dict[str, Any]:
        if not isinstance(params, dict):
            return {}

        mode_key = str(mode or "").lower()
        common_keys = {"channel", "power_db"}
        mode_param_map = {
            "suppression": {"center_freq_hz"},
            "barrage": {"center_freq_hz", "bandwidth_hz", "comb_spacing_hz"},
            "frequency_hopping": {"center_freq_hz", "bandwidth_hz", "sweep_step_hz", "dwell_time_us"},
            "navigation_deception": {"target_lat", "target_lon", "target_alt", "deception_mode", "power_db"},
        }

        # 兼容同义模式
        if mode_key == "suppress":
            mode_key = "suppression"

        keys = common_keys.union(mode_param_map.get(mode_key, set()))
        selected = {k: params[k] for k in keys if k in params}

        # 若预置键都拿不到，回退为完整参数，避免丢信息
        return selected if selected else dict(params)

    def publish_jamming_params_event(
        self,
        jammer_id: str,
        jammer_type: str,
        mode: str,
        params: Dict[str, Any],
        *,
        strategy_name: Optional[str] = None,
        target_id: Optional[Any] = None,
        target_location: Optional[Dict[str, float]] = None,
        success: Optional[bool] = None,
        source: str = "auto",
    ) -> bool:
        selected_params = self._select_params_by_mode(str(mode), params)
        payload: Dict[str, Any] = {
            "time_str": _now_bj_time_str(),
            "type": "jamming_params",
            "source": source,
            "jammer_id": jammer_id,
            "jammer_type": jammer_type,
            "mode": str(mode),
            "params": selected_params,
            "strategy_name": strategy_name,
            "target_id": target_id,
            "target_location": target_location,
            "success": bool(success) if success is not None else False,
        }
        return bool(self.mqtt_client and self.mqtt_client.publish(self._topic("events/jamming_params"), _safe_json_dumps(payload)))

