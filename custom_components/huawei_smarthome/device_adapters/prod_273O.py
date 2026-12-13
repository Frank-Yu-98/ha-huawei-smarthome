"""User-contributed protocol for Huawei product 273O (水母云智能天花灯).

设备类型: 智能照明 (CL320-A5, 餐厅灯)。
依据: .storage/huawei_smarthome/profiles/273O.json + 实机 service_states
      (devId 前缀 39d1c13b...)。

实机上报:
    switch.on             {"on": 1}         1=开 0=关
    brightness.brightness {"brightness": 38} 1..100
    colourMode.mode       {"mode": 1}       0=彩色 1=单色 4=设备预置模式
    colour                {"red":0,"green":0,"blue":0}  0..255
    cct.colorTemperature  {"colorTemperature": 4500}    2700..6500 K (Profile 未标上下限, 按常规)
    lightMode.mode        {"mode": 212}     ⚠️ 实机 212 不在 Profile 枚举(1..110)内,
                                            说明预置模式码表不完整, select 只列 Profile 已知项。
    backswitch.on / frontlight.on  辅助灯开关 (实机均 0)

本适配器暴露:
   1. light 主实体: 开关 + 亮度 + RGB 或色温(按 colourMode.mode 切换)
   2. select 灯光模式 (Profile 已知预置)
   3. switch 背光 / 前灯
写入通道未实测(首版), 首次使用请逐项验证。
"""

from __future__ import annotations

from typing import Any

from .api import EntitySpec
from .context import DeviceContext

_SWITCH_SID = "switch"
_BRIGHT_SID = "brightness"
_CCT_SID = "cct"
_COLOUR_SID = "colour"
_COLOUR_MODE_SID = "colourMode"
_MODE_SID = "lightMode"
_BACK_SID = "backswitch"
_FRONT_SID = "frontlight"
_BRIGHT_MAX = 100
_CCT_MIN = 2700
_CCT_MAX = 6500

_LIGHT_MODES = {
    1: "休闲模式", 2: "观影模式", 3: "用餐模式", 5: "浪漫模式", 6: "工作模式",
    7: "睡眠模式", 8: "阅读模式", 100: "光闹", 101: "日出", 102: "七彩变换",
    103: "七彩跳变", 104: "粉红可爱", 105: "温暖喜庆", 106: "海洋蓝",
    107: "自然醒", 108: "伴睡", 109: "开灯模式", 110: "关灯模式",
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


def _switch_spec(key: str, name: str, sid: str) -> EntitySpec:
    async def turn_on(device: DeviceContext, _data: dict[str, Any]) -> None:
        await device.async_send_service(sid, {"on": 1})

    async def turn_off(device: DeviceContext, _data: dict[str, Any]) -> None:
        await device.async_send_service(sid, {"on": 0})

    return EntitySpec(
        platform="switch",
        key=key,
        name=name,
        state=lambda device: {"is_on": _bool(device.value(sid, "on"))},
        actions={"turn_on": turn_on, "turn_off": turn_off},
    )


class Product273OAdapter:
    prod_id = "273O"

    def entities(self, context: DeviceContext) -> tuple[EntitySpec, ...]:
        if context.profile is None or not context.has_service(_SWITCH_SID):
            return ()

        specs: list[EntitySpec] = []

        async def turn_on(device: DeviceContext, data: dict[str, Any]) -> None:
            writes: list[tuple[str, dict[str, Any]]] = []
            brightness = data.get("brightness")
            if brightness is not None:
                number = max(1, min(_BRIGHT_MAX, int(round(float(brightness) * _BRIGHT_MAX / 255))))
                writes.append((_BRIGHT_SID, {"brightness": number}))
            rgb = data.get("rgb_color")
            if rgb is not None:
                writes.append(
                    (_COLOUR_SID, {"red": int(rgb[0]), "green": int(rgb[1]), "blue": int(rgb[2])})
                )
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
                b = _number(device.value(_BRIGHT_SID, "brightness"))
                state["brightness"] = int(round(b * 255 / _BRIGHT_MAX)) if b is not None else None
            rgb = None
            if context.has_service(_COLOUR_SID):
                r = _number(device.value(_COLOUR_SID, "red"))
                g = _number(device.value(_COLOUR_SID, "green"))
                b = _number(device.value(_COLOUR_SID, "blue"))
                if None not in (r, g, b):
                    rgb = (int(r), int(g), int(b))
            kelvin = _number(device.value(_CCT_SID, "colorTemperature")) if context.has_service(_CCT_SID) else None
            mode = _number(device.value(_COLOUR_MODE_SID, "mode"))
            if mode == 0 and rgb is not None:
                state["rgb_color"] = rgb
                state["color_mode"] = "rgb"
            else:
                if kelvin is not None:
                    state["color_temp_kelvin"] = kelvin
                state["color_mode"] = "color_temp"
            return state

        specs.append(
            EntitySpec(
                platform="light",
                key="light",
                name=None,
                state=light_state,
                metadata={
                    "supported_color_modes": ["color_temp", "rgb"],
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

        if context.has_service(_BACK_SID):
            specs.append(_switch_spec("back_light", "背光", _BACK_SID))
        if context.has_service(_FRONT_SID):
            specs.append(_switch_spec("front_light", "前灯", _FRONT_SID))

        return tuple(specs)


ADAPTER = Product273OAdapter()
