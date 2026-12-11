"""User-contributed protocol for Huawei product 111Z (三思双色温灯泡 C21BB-TE27-13W-D).

设备类型: 双色温 LED 灯泡(床头灯), 自带网关(node_type=GATEWAY)
证据链(2026-11-03, 实机 devId 6a06ae03-XXXX-XXXX-XXXX-XXXXXXXXXXXX):
    switch     {"on": 0}                  1=开 0=关
    brightness {"brightness": 5}          1..100 (Profile 声明, min=1 无 0 值)
    cct        {"colorTemperature": 2700} 2700..6500 K
    lightMode  {"mode": 2}                0=会客 1=休闲 2=观影 3=用餐
                                          6=工作 7=睡眠 8=阅读 9=清扫 (4/5 跳号)
    colourMode {"mode": 1}                0=彩色 1=单色 2=预置流光 3=自定义流光 4=设备预置
        ⚠️ Profile 里 colourMode 服务出现了两次(枚举不同), 实机只上报一份;
        本机为单色温机型, 彩色/流光相关不做实体。

本适配器暴露:
   1. light 主实体 (开关 + 亮度 + 色温 2700-6500K)
      ⚠️ 亮度换算: 设备 1-100 ↔ HA 0-255, 写入下限钳到 1(设备无 0 档)。
   2. select 灯光模式 (8 个预置模式, 写 lightMode.mode)
      注意: 预置模式由固件接管亮度/色温, HA light 实体的读数可能滞后。

写入通道未实测(首版), 首次使用请逐项验证。
"""

from __future__ import annotations

from typing import Any

from .api import EntitySpec
from .context import DeviceContext

_SWITCH_SID = "switch"
_ON_FIELD = "on"
_BRIGHT_SID = "brightness"
_BRIGHT_FIELD = "brightness"
_BRIGHT_MIN = 1
_BRIGHT_MAX = 100
_CCT_SID = "cct"
_CCT_FIELD = "colorTemperature"
_CCT_MIN = 2700
_CCT_MAX = 6500
_MODE_SID = "lightMode"
_MODE_FIELD = "mode"

_LIGHT_MODES = {
    0: "会客模式",
    1: "休闲模式",
    2: "观影模式",
    3: "用餐模式",
    6: "工作模式",
    7: "睡眠模式",
    8: "阅读模式",
    9: "清扫模式",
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


def _device_brightness_to_ha(value: Any) -> int | None:
    """设备 1-100 -> HA 0-255。"""
    number = _number(value)
    if number is None:
        return None
    return int(round(number * 255 / _BRIGHT_MAX))


def _ha_brightness_to_device(value: Any) -> int:
    """HA 0-255 -> 设备 1-100 (下限钳到 1)。"""
    if not isinstance(value, (int, float)):
        return _BRIGHT_MIN
    return max(_BRIGHT_MIN, min(_BRIGHT_MAX, int(round(value * 100 / 255))))


class Product111ZAdapter:
    prod_id = "111Z"

    def entities(self, context: DeviceContext) -> tuple[EntitySpec, ...]:
        if context.profile is None or not context.has_service(_SWITCH_SID):
            return ()

        entities: list[EntitySpec] = []

        # ---- light 主实体 --------------------------------------------------
        async def light_turn_on(device: DeviceContext, data: dict[str, Any]) -> None:
            writes: list[tuple[str, dict[str, Any]]] = []
            kelvin = data.get("color_temp_kelvin")
            brightness = data.get("brightness")
            if brightness is not None:
                writes.append(
                    (_BRIGHT_SID, {_BRIGHT_FIELD: _ha_brightness_to_device(brightness)})
                )
            if kelvin is not None:
                kelvin = int(max(_CCT_MIN, min(_CCT_MAX, int(kelvin))))
                writes.append((_CCT_SID, {_CCT_FIELD: kelvin}))
            if not writes:
                writes.append((_SWITCH_SID, {_ON_FIELD: 1}))
            for sid, payload in writes:
                await device.async_send_service(sid, payload)

        async def light_turn_off(device: DeviceContext, _data: dict[str, Any]) -> None:
            await device.async_send_service(_SWITCH_SID, {_ON_FIELD: 0})

        def light_state(device: DeviceContext) -> dict[str, Any]:
            state: dict[str, Any] = {
                "is_on": _bool(device.value(_SWITCH_SID, _ON_FIELD))
            }
            if context.has_service(_BRIGHT_SID):
                state["brightness"] = _device_brightness_to_ha(
                    device.value(_BRIGHT_SID, _BRIGHT_FIELD)
                )
            if context.has_service(_CCT_SID):
                state["color_temp_kelvin"] = _number(
                    device.value(_CCT_SID, _CCT_FIELD)
                )
                state["color_mode"] = "color_temp"
            return state

        entities.append(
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
                actions={"turn_on": light_turn_on, "turn_off": light_turn_off},
            )
        )

        # ---- 灯光模式 select ------------------------------------------------
        if context.has_service(_MODE_SID):
            value_to_label = {v: l for v, l in _LIGHT_MODES.items()}
            label_to_value = {l: v for v, l in _LIGHT_MODES.items()}

            async def select_mode(device: DeviceContext, data: dict[str, Any]) -> None:
                option = data.get("option")
                if option is None or option not in label_to_value:
                    return
                await device.async_send_service(
                    _MODE_SID, {_MODE_FIELD: label_to_value[option]}
                )

            def mode_state(device: DeviceContext) -> dict[str, Any]:
                current = _number(device.value(_MODE_SID, _MODE_FIELD))
                label = value_to_label.get(current)
                return {"current_option": label}

            entities.append(
                EntitySpec(
                    platform="select",
                    key="light_mode",
                    name="灯光模式",
                    state=mode_state,
                    metadata={"options": list(_LIGHT_MODES.values())},
                    actions={"select_option": select_mode},
                )
            )

        return tuple(entities)


ADAPTER = Product111ZAdapter()
