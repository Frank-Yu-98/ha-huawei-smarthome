"""User-contributed protocol for Huawei product A0CP (格力智能空调, 型号 111a).

设备类型: 智能空调 (WiFi), 本家四台(主卧/次卧/客厅/书房)。
依据: .storage/huawei_smarthome/profiles/A0CP.json + 实机 service_states
      (devId 前缀 26e61fc0 / 3fe5a649 / 69cac10d / f77b98b3)。

实机上报(次卧):
    switch        {"on": 0}           1=开 0=关
    mode          {"mode": 1}         Profile: 1=自动 2=制冷 3=制热 4=通风 5=除湿
    temperature   {"target": 16}      16..32 ℃
    fan           {"direction": 1, "gear": 0}
        direction: 1=固定 2=左右扫风 3=上下扫风 4=左右+上下
        gear:      0=自动 1=低风 2=中低风 3=中风 4=中高风 5=高风

本适配器暴露:
   1. climate 主实体: HVAC off/auto/cool/dry/fan_only/heat, 目标温度 16-32,
      风速 6 档, 扫风 4 档
   2. 无 current_temperature —— Profile 与实机均无室温上报

写入通道未实测(首版)。⚠️ 与 294P(红外空调伴侣)不同: 294P 要把 power+mode
   连发两条; 本机 switch.on 是独立服务, 只发 mode 不会自动开机, 故 HVAC 切换时
   若当前关机则先发 switch.on=1 再发 mode。首次使用请逐项验证。
"""

from __future__ import annotations

from typing import Any

from homeassistant.components.climate import HVACMode

from .api import EntitySpec
from .context import DeviceContext

_SWITCH_SID = "switch"
_MODE_SID = "mode"
_TEMP_SID = "temperature"
_FAN_SID = "fan"
_TEMP_MIN = 16
_TEMP_MAX = 32

_HVAC_TO_MODE = {
    HVACMode.AUTO: 1,
    HVACMode.COOL: 2,
    HVACMode.HEAT: 3,
    HVACMode.FAN_ONLY: 4,
    HVACMode.DRY: 5,
}
_MODE_TO_HVAC = {v: k for k, v in _HVAC_TO_MODE.items()}

_FAN_MODES = {0: "自动", 1: "低风", 2: "中低风", 3: "中风", 4: "中高风", 5: "高风"}
_FAN_TO_CODE = {v: k for k, v in _FAN_MODES.items()}

_SWING_MODES = {1: "关闭", 2: "左右扫风", 3: "上下扫风", 4: "左右+上下"}
_SWING_TO_CODE = {v: k for k, v in _SWING_MODES.items()}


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


class ProductA0CPAdapter:
    prod_id = "A0CP"

    def entities(self, context: DeviceContext) -> tuple[EntitySpec, ...]:
        if context.profile is None or not context.has_service(_SWITCH_SID):
            return ()

        async def turn_on(device: DeviceContext, _data: dict[str, Any]) -> None:
            await device.async_send_service(_SWITCH_SID, {"on": 1})

        async def turn_off(device: DeviceContext, _data: dict[str, Any]) -> None:
            await device.async_send_service(_SWITCH_SID, {"on": 0})

        async def set_temperature(device: DeviceContext, data: dict[str, Any]) -> None:
            value = data.get("temperature")
            if value is None:
                return
            value = int(max(_TEMP_MIN, min(_TEMP_MAX, int(value))))
            await device.async_send_service(_TEMP_SID, {"target": value})

        async def set_hvac_mode(device: DeviceContext, data: dict[str, Any]) -> None:
            mode = data.get("hvac_mode")
            if mode == HVACMode.OFF:
                await device.async_send_service(_SWITCH_SID, {"on": 0})
                return
            code = _HVAC_TO_MODE.get(mode)
            if code is None:
                return
            if _bool(device.value(_SWITCH_SID, "on")) is not True:
                await device.async_send_service(_SWITCH_SID, {"on": 1})
            await device.async_send_service(_MODE_SID, {"mode": code})

        async def set_fan_mode(device: DeviceContext, data: dict[str, Any]) -> None:
            code = _FAN_TO_CODE.get(data.get("fan_mode"))
            if code is not None:
                await device.async_send_service(_FAN_SID, {"gear": code})

        async def set_swing_mode(device: DeviceContext, data: dict[str, Any]) -> None:
            code = _SWING_TO_CODE.get(data.get("swing_mode"))
            if code is not None:
                await device.async_send_service(_FAN_SID, {"direction": code})

        def climate_state(device: DeviceContext) -> dict[str, Any]:
            is_on = _bool(device.value(_SWITCH_SID, "on"))
            mode_code = _number(device.value(_MODE_SID, "mode"))
            state: dict[str, Any] = {
                "hvac_mode": HVACMode.OFF if is_on is False else _MODE_TO_HVAC.get(mode_code, HVACMode.AUTO),
                "target_temperature": _number(device.value(_TEMP_SID, "target")),
            }
            if context.has_service(_FAN_SID):
                state["fan_mode"] = _FAN_MODES.get(_number(device.value(_FAN_SID, "gear")))
                state["swing_mode"] = _SWING_MODES.get(_number(device.value(_FAN_SID, "direction")))
            return state

        return (
            EntitySpec(
                platform="climate",
                key="ac",
                name=None,
                state=climate_state,
                metadata={
                    "hvac_modes": [HVACMode.OFF, *list(_HVAC_TO_MODE.keys())],
                    "fan_modes": list(_FAN_MODES.values()),
                    "swing_modes": list(_SWING_MODES.values()),
                    "min_temp": _TEMP_MIN,
                    "max_temp": _TEMP_MAX,
                    "temperature_unit": "°C",
                },
                actions={
                    "turn_on": turn_on,
                    "turn_off": turn_off,
                    "set_temperature": set_temperature,
                    "set_hvac_mode": set_hvac_mode,
                    "set_fan_mode": set_fan_mode,
                    "set_swing_mode": set_swing_mode,
                },
            ),
        )


ADAPTER = ProductA0CPAdapter()
