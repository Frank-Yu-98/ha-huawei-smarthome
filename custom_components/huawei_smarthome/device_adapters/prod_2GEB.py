"""User-contributed protocol for Huawei product 2GEB (燃气传感器 JT-GA100-ZB).

设备类型: 燃气探测器 (Mesh), 本家一台 (devId 前缀 f95342b4...)。
依据: .storage/huawei_smarthome/profiles/2GEB.json + 实机 service_states。

实机上报:
    alarm                {"alarm": 0}       0=正常 1=告警
    gasSensor.level      {"level": 1}       Profile: 1=正常 2=有害 3=严重有害
    gasSensor.current    {"current": 0}     0..100 % (燃气浓度百分比)
    commonFaultDetection {"code": 0, "status": 0}
    selfCheck.on         {"on": 0}          1=开始自检 0=完成自检 (可写)
    silencer             {}                 静音 (可写)

本适配器暴露:
   1. binary_sensor 燃气告警 (alarm.alarm, device_class=gas)
   2. sensor 燃气浓度 (%) + sensor 燃气等级
   3. sensor 故障码 + binary_sensor 设备故障
   4. switch 静音 / switch 自检

注: 与 2CUR(麦乐克 MIR-GA100) 区别 —— 2GEB 额外有 gasSensor.current 浓度百分比
   和 selfCheck 自检服务, 2CUR 没有。
"""

from __future__ import annotations

from typing import Any

from .api import EntitySpec
from .context import DeviceContext

_GAS_LEVELS = {1: "正常", 2: "有害", 3: "严重有害"}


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


class Product2GEBAdapter:
    prod_id = "2GEB"

    def entities(self, context: DeviceContext) -> tuple[EntitySpec, ...]:
        if context.profile is None or not context.has_service("alarm"):
            return ()

        specs: list[EntitySpec] = [
            EntitySpec(
                platform="binary_sensor",
                key="gas",
                name="燃气告警",
                state=lambda device: {"is_on": _number(device.value("alarm", "alarm")) == 1},
                metadata={"device_class": "gas"},
            )
        ]

        if context.has_service("gasSensor"):
            specs.append(
                EntitySpec(
                    platform="sensor",
                    key="gas_level",
                    name="燃气等级",
                    state=lambda device: {"native_value": _GAS_LEVELS.get(_number(device.value("gasSensor", "level")))},
                    metadata={"icon": "mdi:gas-cylinder"},
                )
            )
            specs.append(
                EntitySpec(
                    platform="sensor",
                    key="gas_concentration",
                    name="燃气浓度",
                    state=lambda device: {"native_value": _number(device.value("gasSensor", "current"))},
                    metadata={"unit": "%", "state_class": "measurement", "icon": "mdi:gauge"},
                )
            )

        if context.has_service("commonFaultDetection"):
            specs.append(
                EntitySpec(
                    platform="sensor",
                    key="fault_code",
                    name="故障码",
                    state=lambda device: {"native_value": _number(device.value("commonFaultDetection", "code"))},
                    metadata={"icon": "mdi:alert-circle-outline"},
                )
            )
            specs.append(
                EntitySpec(
                    platform="binary_sensor",
                    key="device_fault",
                    name="设备故障",
                    state=lambda device: {"is_on": _bool(device.value("commonFaultDetection", "status")) is True},
                    metadata={"device_class": "problem"},
                )
            )

        if context.has_service("silencer"):
            specs.append(_switch_spec("silencer", "静音", "silencer", "mdi:volume-off"))
        if context.has_service("selfCheck"):
            specs.append(_switch_spec("self_check", "自检", "selfCheck", "mdi:check-network"))

        return tuple(specs)


ADAPTER = Product2GEBAdapter()
