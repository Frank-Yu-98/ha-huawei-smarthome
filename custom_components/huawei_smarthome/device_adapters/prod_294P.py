"""User-contributed protocol for Huawei product 294P (遥控大师空调伴侣 YKK-KT16A/YKK-KT10A).

设备类型: 红外空调伴侣(带功率计量插座), 本家有两台(客厅/卧室), 一个适配器全覆盖
证据链(2026-11-03, 实机 devId cb0f4ff6...(客厅) / ee78c473...(卧室)):
    airKey     {"power": 0, "mode": 4, "temp": 27, "wind": 0, "airSwing": 2,
                "matchKeyStatus": 7, "matchKeyId": "...", "controlSource": "非控制上报"}
        power: 1=开 0=关
        mode:  0=自动 1=除湿 2=送风 3=制热 4=制冷
        wind:  0=自动 1=低风 2=中风 3=高风
        airSwing: 0=全关 1=全开 2=上下开 3=左右开
        temp:  16..30 ℃
        matchKeyStatus: 7=红外码正常(实机值); 8=红外码发送失败 9=匹配失败
    switchPower {"on": 1}   伴侣自身开关状态(⚠️ 与 airKey.power 不一致,
                            实机 switchPower=1 而 airKey.power=0,
                            判定为伴侣插座/装置电源, 空调本体电源用 airKey.power)
    indicator1  {"on": 1}   指示灯
    power       {"current": 0}       实时功率 0..3600 W
    electric    {"current": 0}       实时电流 0..10000 mA (Profile 294P.json 明示: 实时电流/单位 mA/每 10 分钟上报)
    sleepCurve  {"on": ?, "sleepCurveMode": ?, "temperatureArray": [...]}
        睡眠曲线(定时温度计划), Profile 声明 on/sleepCurveMode 可写,
        实机快照被 temperatureArray 占满, 枚举不完整, 本版不做实体。

本适配器暴露:
   1. climate 主实体 (HVAC off/auto/cool/dry/fan_only/heat, 温度 16-30,
      风速 auto/low/medium/high, 扫风 off/both/vertical/horizontal)
      ⚠️ 写 hvac_mode 时连发两条命令(power=1 + mode), 参考 108T 经验。
      ⚠️ 伴侣无 room temperature 上报, current_temperature 恒为无。
   2. switch 伴侣电源 (switchPower.on) — 语义待实机验证, 默认别关
   3. switch 指示灯 (indicator1.on)
   4. sensor 实时功率 (W)
   5. sensor 实时电流 (mA, electric.current; 设备不上报累计电量, 勿误标为累计电量)

写入通道未实测(首版), 首次使用请逐项验证。
"""

from __future__ import annotations

from typing import Any

from homeassistant.components.climate import HVACMode

from .api import EntitySpec
from .context import DeviceContext

_AIR_SID = "airKey"
_TEMP_FIELD = "temp"
_TEMP_MIN = 16
_TEMP_MAX = 30

_HVAC_TO_MODE = {
    HVACMode.AUTO: 0,
    HVACMode.DRY: 1,
    HVACMode.FAN_ONLY: 2,
    HVACMode.HEAT: 3,
    HVACMode.COOL: 4,
}
_MODE_TO_HVAC = {v: k for k, v in _HVAC_TO_MODE.items()}

_WIND_TO_LABEL = {0: "自动", 1: "低风", 2: "中风", 3: "高风"}
_LABEL_TO_WIND = {v: k for k, v in _WIND_TO_LABEL.items()}

_SWING_TO_LABEL = {0: "关闭", 1: "全开", 2: "上下扫风", 3: "左右扫风"}
_LABEL_TO_SWING = {v: k for k, v in _SWING_TO_LABEL.items()}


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


class Product294PAdapter:
    prod_id = "294P"

    def entities(self, context: DeviceContext) -> tuple[EntitySpec, ...]:
        if context.profile is None or not context.has_service(_AIR_SID):
            return ()

        entities: list[EntitySpec] = []

        # ---- climate 主实体 -------------------------------------------------
        async def climate_turn_on(device: DeviceContext, _data: dict[str, Any]) -> None:
            await device.async_send_service(_AIR_SID, {"power": 1})

        async def climate_turn_off(device: DeviceContext, _data: dict[str, Any]) -> None:
            await device.async_send_service(_AIR_SID, {"power": 0})

        async def set_hvac_mode(device: DeviceContext, data: dict[str, Any]) -> None:
            hvac_mode = data.get("hvac_mode")
            if hvac_mode == HVACMode.OFF:
                await device.async_send_service(_AIR_SID, {"power": 0})
                return
            mode = _HVAC_TO_MODE.get(hvac_mode)
            if mode is None:
                return
            # async_send_service 一次只能写一个 sid, 先开机再切模式。
            await device.async_send_service(_AIR_SID, {"power": 1})
            await device.async_send_service(_AIR_SID, {"mode": mode})

        async def set_temperature(device: DeviceContext, data: dict[str, Any]) -> None:
            temperature = data.get("temperature")
            if temperature is None:
                return
            temperature = int(max(_TEMP_MIN, min(_TEMP_MAX, int(temperature))))
            await device.async_send_service(_AIR_SID, {_TEMP_FIELD: temperature})

        async def set_fan_mode(device: DeviceContext, data: dict[str, Any]) -> None:
            wind = _LABEL_TO_WIND.get(data.get("fan_mode"))
            if wind is None:
                return
            await device.async_send_service(_AIR_SID, {"wind": wind})

        async def set_swing_mode(device: DeviceContext, data: dict[str, Any]) -> None:
            swing = _LABEL_TO_SWING.get(data.get("swing_mode"))
            if swing is None:
                return
            await device.async_send_service(_AIR_SID, {"airSwing": swing})

        def climate_state(device: DeviceContext) -> dict[str, Any]:
            power = _number(device.value(_AIR_SID, "power"))
            mode = _number(device.value(_AIR_SID, "mode"))
            hvac_mode = (
                HVACMode.OFF
                if power == 0
                else _MODE_TO_HVAC.get(mode, HVACMode.AUTO)
            )
            wind = _number(device.value(_AIR_SID, "wind"))
            swing = _number(device.value(_AIR_SID, "airSwing"))
            return {
                "hvac_mode": hvac_mode,
                "target_temperature": _number(device.value(_AIR_SID, _TEMP_FIELD)),
                "fan_mode": _WIND_TO_LABEL.get(wind),
                "swing_mode": _SWING_TO_LABEL.get(swing),
            }

        entities.append(
            EntitySpec(
                platform="climate",
                key="air_conditioner",
                name=None,
                state=climate_state,
                metadata={
                    "hvac_modes": [
                        HVACMode.OFF,
                        HVACMode.AUTO,
                        HVACMode.COOL,
                        HVACMode.DRY,
                        HVACMode.FAN_ONLY,
                        HVACMode.HEAT,
                    ],
                    "fan_modes": list(_WIND_TO_LABEL.values()),
                    "swing_modes": list(_SWING_TO_LABEL.values()),
                    "min_temp": _TEMP_MIN,
                    "max_temp": _TEMP_MAX,
                },
                actions={
                    "turn_on": climate_turn_on,
                    "turn_off": climate_turn_off,
                    "set_hvac_mode": set_hvac_mode,
                    "set_temperature": set_temperature,
                    "set_fan_mode": set_fan_mode,
                    "set_swing_mode": set_swing_mode,
                },
            )
        )

        # ---- 伴侣电源 / 指示灯 ------------------------------------------------
        if context.has_service("switchPower"):
            entities.append(_switch_spec("companion_power", "伴侣电源", "switchPower", "on"))
        if context.has_service("indicator1"):
            entities.append(_switch_spec("indicator", "指示灯", "indicator1", "on"))

        # ---- 功率 / 电量 ------------------------------------------------------
        if context.has_service("power"):
            entities.append(
                EntitySpec(
                    platform="sensor",
                    key="power_current",
                    name="实时功率",
                    state=lambda device: {
                        "native_value": _number(device.value("power", "current"))
                    },
                    metadata={"unit": "W", "device_class": "power",
                              "state_class": "measurement"},
                )
            )
        if context.has_service("electric"):
            # 修正(2026-12-11): 官方 Profile 294P.json 中 electric.current 是
            # 「实时电流, 单位 mA, 每 10 分钟上报」, 并非累计电量。
            # 原实现误标为「累计电量」且无单位, 值会随机跳变(如 33->19), 误导用户。
            # 参照 prod_2MFF.py 的同名字段写法, 改用 current device_class + mA。
            entities.append(
                EntitySpec(
                    platform="sensor",
                    key="electric_current",
                    name="实时电流",
                    state=lambda device: {
                        "native_value": _number(device.value("electric", "current"))
                    },
                    metadata={
                        "unit": "mA",
                        "device_class": "current",
                        "state_class": "measurement",
                        "icon": "mdi:current-ac",
                    },
                )
            )

        return tuple(entities)


def _switch_spec(
    key: str,
    name: str,
    sid: str,
    field: str,
) -> EntitySpec:
    async def turn_on(device: DeviceContext, _data: dict[str, Any]) -> None:
        await device.async_send_service(sid, {field: 1})

    async def turn_off(device: DeviceContext, _data: dict[str, Any]) -> None:
        await device.async_send_service(sid, {field: 0})

    return EntitySpec(
        platform="switch",
        key=key,
        name=name,
        state=lambda device: {"is_on": _bool(device.value(sid, field))},
        metadata={},
        actions={"turn_on": turn_on, "turn_off": turn_off},
    )


ADAPTER = Product294PAdapter()
