"""User-contributed protocol for Huawei product 264S (雷士智能吸顶灯).

设备类型: 吸顶灯/吊灯 (WHXD120W/F-03), 本家三台(主卧/次卧/客厅)。
依据: .storage/huawei_smarthome/profiles/264S.json + 实机 service_states
      (devId 前缀 0fb17769 / 9abc6172 / 090ec797)。

实机上报:
    switch.on            {"on": 1}             1=开 0=关
    brightness.brightness{"brightness": 100}   1..100 (Profile min=1 max=100)
    cct.colorTemperature {"colorTemperature": 3000}   3000..5700 K
    colourMode.mode      {"mode": 1}           1=单色 4=设备预置模式 (只读)
    lightMode.mode       {"mode": 1}           1休闲 2观影 7睡眠 8阅读 100冬暖 101夏凉

本适配器暴露:
   1. light 主实体: 开关 + 亮度(1-100↔0-255) + 色温 3000-5700K
   2. select 灯光模式 (6 个预置, 写 lightMode.mode)
写入通道未实测(首版), 首次使用请逐项验证。
"""

from __future__ import annotations

from typing import Any

from .api import EntitySpec
from .context import DeviceContext

_SWITCH_SID = "switch"
_BRIGHT_SID = "brightness"
_CCT_SID = "cct"
_MODE_SID = "lightMode"
_BRIGHT_MIN = 1
_BRIGHT_MAX = 100
_CCT_MIN = 3000
_CCT_MAX = 5700

_LIGHT_MODES = {
    1: "休闲模式",
    2: "观影模式",
    7: "睡眠模式",
    8: "阅读模式",
    100: "冬暖模式",
    101: "夏凉模式",
}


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


def _number(value: Any) -> int | float | None:
    if isinstance(value, bool) or value is None:
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return int(number) if number.is_integer() else number


def _to_ha_brightness(value: Any) -> int | None:
    number = _number(value)
    if number is None:
        return None
    return int(round(number * 255 / _BRIGHT_MAX))


def _to_dev_brightness(value: Any) -> int:
    if not isinstance(value, (int, float)):
        return _BRIGHT_MIN
    return max(_BRIGHT_MIN, min(_BRIGHT_MAX, int(round(value * 100 / 255))))


class Product264SAdapter:
    prod_id = "264S"

    def entities(self, context: DeviceContext) -> tuple[EntitySpec, ...]:
        if context.profile is None or not context.has_service(_SWITCH_SID):
            return ()

        specs: list[EntitySpec] = []

        async def turn_on(device: DeviceContext, data: dict[str, Any]) -> None:
            writes: list[tuple[str, dict[str, Any]]] = []
            brightness = data.get("brightness")
            if brightness is not None:
                writes.append((_BRIGHT_SID, {"brightness": _to_dev_brightness(brightness)}))
            kelvin = data.get("color_temp_kelvin")
            if kelvin is not None:
                kelvin = int(max(_CCT_MIN, min(_CCT_MAX, int(kelvin))))
                writes.append((_CCT_SID, {"colorTemperature": kelvin}))
            if not writes:
                writes.append((_SWITCH_SID, {"on": 1}))
            for sid, payload in writes:
                await device.async_send_service(sid, payload)

        async def turn_off(device: DeviceContext, _data: dict[str, Any]) -> None:
            await device.async_send_service(_SWITCH_SID, {"on": 0})

        def light_state(device: DeviceContext) -> dict[str, Any]:
            state: dict[str, Any] = {"is_on": _bool(device.value(_SWITCH_SID, "on"))}
            if context.has_service(_BRIGHT_SID):
                state["brightness"] = _to_ha_brightness(device.value(_BRIGHT_SID, "brightness"))
            if context.has_service(_CCT_SID):
                state["color_temp_kelvin"] = _number(device.value(_CCT_SID, "colorTemperature"))
                state["color_mode"] = "color_temp"
            return state

        specs.append(
            EntitySpec(
                platform="light",
                key="light",
                name=None,
                state=light_state,
                metadata={
                    "supported_color_modes": ["color_temp"],
                    "min_color_temp_kelvin": _CCT_MIN,
                    "max_color_temp_kelvin": _CCT_MAX,
                },
                actions={"turn_on": turn_on, "turn_off": turn_off},
            )
        )

        if context.has_service(_MODE_SID):
            value_to_label = dict(_LIGHT_MODES)
            label_to_value = {v: k for k, v in _LIGHT_MODES.items()}

            async def select_mode(device: DeviceContext, data: dict[str, Any]) -> None:
                option = data.get("option")
                if option in label_to_value:
                    await device.async_send_service(_MODE_SID, {"mode": label_to_value[option]})

            def mode_state(device: DeviceContext) -> dict[str, Any]:
                return {"current_option": value_to_label.get(_number(device.value(_MODE_SID, "mode")))}

            specs.append(
                EntitySpec(
                    platform="select",
                    key="light_mode",
                    name="灯光模式",
                    state=mode_state,
                    metadata={"options": list(_LIGHT_MODES.values())},
                    actions={"select_option": select_mode},
                )
            )

        return tuple(specs)


ADAPTER = Product264SAdapter()
