"""User-contributed protocol for Huawei product 2JN5 (720智能空气净化器 3s, KJ500F-E500A).

设备类型: 空气净化器 (WiFi)。依据: .storage/huawei_smarthome/profiles/2JN5.json
         + 实机 service_states (devId 前缀 41312bce...)。

实机上报(2026-12-13):
    switch       {"on": 0}           mode {"mode": 1}
    fan          {"speed": 0, "gear": 0}
    childLockSwitch {"on": 0}        anionSwitch {"on": 0}
    UVSwitch     {"on": 0}           screenSwitch {"on": 1}
    keytoneSwitch {"on": 1}          faultDetection {"code": 0, "status": 0}
    filterElement1 {"alarm":0,"name":"","leftTime":72,"leftPercentage":15,"id":0}
    tvoc         {"outdoorPm25": 7, "level": 1}
    pm25         {"current": 3, "level": 1}
    cav          {"current": 6.1551}      ← 浮点, 不能取整
    cmw          {"weight": 3960}
    stbyMonitor  {"onTVOCValue":2,"offTVOCValue":1,"city":"...","onPm25Value":35,"offPm25Value":25}
    temperature  {"current": 2640}        ← ⚠️ 百分度! 2640 = 26.40℃ (Profile min=-4000 max=10000)
    humidity     {"current": 75}

与近亲 2M5L(KJ400F-C400i) 的差异:
  * 2JN5 有 UVSwitch / anionSwitch (2M5L 无);
  * screenSwitch.on 实机是 1 (2M5L 是 6), 此处按 0..255 亮度 number 处理,
    档位语义未实测, 不做成 select;
  * temperature.current 是百分度(需 /100), 2M5L 没有温度字段;
  * 无 airQuality / userInformations / monitoringSwitch 服务。

本适配器暴露: 电源+风速+模式 fan 主实体, 各附属开关, PM2.5/TVOC/CO₂/温湿度
传感器, 滤芯寿命与告警, 待机监测阈值。写入通道未实测(首版)。
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from .api import EntitySpec
from .context import DeviceContext

_FAN_LEVELS = {0: "自动", 1: "1档", 2: "2档", 3: "3档", 4: "4档"}
_MODE_LEVELS = {0: "手动", 1: "自动", 2: "睡眠", 100: "节能"}
_PM25_LEVELS = {1: "优", 2: "良", 3: "差"}
_TVOC_LEVELS = {1: "L1", 2: "L2", 3: "L3"}
_FAULT_CODES = {0: "正常", 100: "仓门未关闭", 101: "滤芯剩余10%", 102: "滤芯耗尽"}


def _number(value: Any) -> int | float | None:
    if isinstance(value, bool) or value is None:
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return int(number) if number.is_integer() else number


def _bool(value: Any) -> bool | None:
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        if value.casefold() in {"1", "true", "on"}:
            return True
        if value.casefold() in {"0", "false", "off"}:
            return False
    if isinstance(value, (int, float)):
        return bool(value)
    return None


def _has_data(context: DeviceContext, sid: str, field: str | None = None) -> bool:
    if not context.has_service(sid):
        return False
    state = context.service_state(sid)
    if field is None:
        return bool(state)
    return field in state


def _switch_spec(key: str, name: str, sid: str, icon: str) -> EntitySpec:
    async def turn_on(device: DeviceContext, _data: dict[str, Any]) -> None:
        await device.async_send_service(sid, {"on": 1})

    async def turn_off(device: DeviceContext, _data: dict[str, Any]) -> None:
        await device.async_send_service(sid, {"on": 0})

    return EntitySpec(
        platform="switch",
        key=key,
        name=name,
        state=lambda device: {"is_on": _bool(device.value(sid, "on"))},
        metadata={"icon": icon},
        actions={"turn_on": turn_on, "turn_off": turn_off},
    )


def _sensor_spec(key, name, sid, field, unit=None, device_class=None, state_class=None, icon=None):
    metadata: dict[str, Any] = {}
    if unit:
        metadata["unit"] = unit
    if device_class:
        metadata["device_class"] = device_class
    if state_class:
        metadata["state_class"] = state_class
    if icon:
        metadata["icon"] = icon
    return EntitySpec(
        platform="sensor",
        key=key,
        name=name,
        state=lambda device: {"native_value": _number(device.value(sid, field))},
        metadata=metadata,
    )


def _enum_sensor_spec(key, name, sid, field, table, icon=None):
    return EntitySpec(
        platform="sensor",
        key=key,
        name=name,
        state=lambda device: {"native_value": table.get(_number(device.value(sid, field)))},
        metadata={"icon": icon} if icon else {},
    )


class Product2JN5Adapter:
    prod_id = "2JN5"

    def entities(self, context: DeviceContext) -> tuple[EntitySpec, ...]:
        if context.profile is None:
            return ()
        specs: list[EntitySpec] = []

        if _has_data(context, "switch", "on"):
            async def fan_on(device: DeviceContext, data: dict[str, Any]) -> None:
                pct = data.get("percentage")
                if pct is not None:
                    gear = 0 if pct <= 1 else max(1, min(4, int(round(float(pct) / 25))))
                    await device.async_send_service("fan", {"gear": gear})
                await device.async_send_service("switch", {"on": 1})

            async def fan_off(device: DeviceContext, _data: dict[str, Any]) -> None:
                await device.async_send_service("switch", {"on": 0})

            async def set_percentage(device: DeviceContext, data: dict[str, Any]) -> None:
                pct = data.get("percentage")
                if pct is None:
                    return
                gear = 0 if float(pct) <= 1 else max(1, min(4, int(round(float(pct) / 25))))
                await device.async_send_service("fan", {"gear": gear})

            async def set_preset(device: DeviceContext, data: dict[str, Any]) -> None:
                label = data.get("preset_mode")
                code = next((k for k, v in _MODE_LEVELS.items() if v == label), None)
                if code is not None:
                    await device.async_send_service("mode", {"mode": code})

            def fan_state(device: DeviceContext) -> dict[str, Any]:
                gear = _number(device.value("fan", "gear"))
                mode = _number(device.value("mode", "mode"))
                return {
                    "is_on": _bool(device.value("switch", "on")),
                    "percentage": None if gear is None else (0 if gear == 0 else int(gear * 25)),
                    "preset_mode": _MODE_LEVELS.get(mode),
                }

            specs.append(
                EntitySpec(
                    platform="fan",
                    key="purifier",
                    name="空气净化器",
                    state=fan_state,
                    metadata={
                        "supports_percentage": True,
                        "percentage_step": 25,
                        "preset_modes": list(_MODE_LEVELS.values()),
                    },
                    actions={
                        "turn_on": fan_on,
                        "turn_off": fan_off,
                        "set_percentage": set_percentage,
                        "set_preset_mode": set_preset,
                    },
                )
            )

        for key, name, sid, icon in [
            ("uv", "UV杀菌", "UVSwitch", "mdi:lightbulb-uv"),
            ("anion", "负离子", "anionSwitch", "mdi:atom"),
            ("child_lock", "童锁", "childLockSwitch", "mdi:lock"),
            ("keytone", "按键音", "keytoneSwitch", "mdi:volume-high"),
        ]:
            if _has_data(context, sid, "on"):
                specs.append(_switch_spec(key, name, sid, icon))

        # screenSwitch.on 实机为 1；Profile 无枚举，按 0-255 亮度建 number
        if _has_data(context, "screenSwitch", "on"):
            async def set_screen(device: DeviceContext, data: dict[str, Any]) -> None:
                value = data.get("value")
                if value is not None:
                    await device.async_send_service(
                        "screenSwitch", {"on": max(0, min(255, int(value)))}
                    )

            specs.append(
                EntitySpec(
                    platform="number",
                    key="screen_brightness",
                    name="屏幕亮度",
                    state=lambda device: {"native_value": _number(device.value("screenSwitch", "on"))},
                    metadata={"min": 0, "max": 255, "step": 1, "icon": "mdi:brightness-6"},
                    actions={"set_value": set_screen},
                )
            )

        if _has_data(context, "pm25", "current"):
            specs.append(_sensor_spec("pm25", "PM2.5", "pm25", "current", "µg/m³", "pm25", "measurement"))
        if _has_data(context, "pm25", "level"):
            specs.append(_enum_sensor_spec("pm25_level", "PM2.5等级", "pm25", "level", _PM25_LEVELS, "mdi:air-filter"))
        if _has_data(context, "tvoc", "outdoorPm25"):
            specs.append(_sensor_spec("outdoor_pm25", "室外PM2.5", "tvoc", "outdoorPm25", "µg/m³", "pm25", "measurement"))
        if _has_data(context, "tvoc", "level"):
            specs.append(_enum_sensor_spec("tvoc_level", "TVOC等级", "tvoc", "level", _TVOC_LEVELS, "mdi:molecule"))
        if _has_data(context, "cav", "current"):
            specs.append(_sensor_spec("cav", "CAV", "cav", "current", None, None, "measurement", "mdi:cloud-outline"))
        if _has_data(context, "cmw", "weight"):
            specs.append(_sensor_spec("cmw", "CMW", "cmw", "weight", None, None, "measurement"))

        # ⚠️ temperature.current 是百分度: 2640 -> 26.4℃
        if _has_data(context, "temperature", "current"):
            specs.append(
                EntitySpec(
                    platform="sensor",
                    key="temperature",
                    name="温度",
                    state=lambda device: {
                        "native_value": round(float(v) / 100, 2)
                        if (v := _number(device.value("temperature", "current"))) is not None
                        else None
                    },
                    metadata={"unit": "°C", "device_class": "temperature", "state_class": "measurement"},
                )
            )
        if _has_data(context, "humidity", "current"):
            specs.append(_sensor_spec("humidity", "湿度", "humidity", "current", "%", "humidity", "measurement"))

        if _has_data(context, "filterElement1", "leftPercentage"):
            specs.append(_sensor_spec("filter_left", "滤芯剩余寿命", "filterElement1", "leftPercentage", "%", None, None, "mdi:air-filter"))
        if _has_data(context, "filterElement1", "leftTime"):
            specs.append(_sensor_spec("filter_hours", "滤芯剩余时长", "filterElement1", "leftTime", "h", None, None, "mdi:timer-outline"))
        if _has_data(context, "filterElement1", "alarm"):
            specs.append(
                EntitySpec(
                    platform="binary_sensor",
                    key="filter_alarm",
                    name="滤芯更换提醒",
                    state=lambda device: {"is_on": _bool(device.value("filterElement1", "alarm")) is True},
                    metadata={"device_class": "problem", "icon": "mdi:air-filter"},
                )
            )
        if _has_data(context, "faultDetection", "code"):
            specs.append(_enum_sensor_spec("fault_code", "故障状态", "faultDetection", "code", _FAULT_CODES, "mdi:alert-circle-outline"))
        if _has_data(context, "faultDetection", "status"):
            specs.append(
                EntitySpec(
                    platform="binary_sensor",
                    key="device_fault",
                    name="设备故障",
                    state=lambda device: {"is_on": _number(device.value("faultDetection", "status")) == 1},
                    metadata={"device_class": "problem"},
                )
            )

        return tuple(specs)


ADAPTER = Product2JN5Adapter()
