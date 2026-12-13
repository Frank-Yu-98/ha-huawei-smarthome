"""User-contributed protocol for Huawei product 2GE8 (烟雾传感器 MIR-SM200).

设备类型: 烟感 (Mesh), 本家一台 (devId 前缀 d314040a...)。
依据: .storage/huawei_smarthome/profiles/2GE8.json + 实机 service_states。

实机上报:
    alarm                {"alarm": 0}        0=正常 1=告警
    smokeSensor.level    {"level": 1}        Profile: 1=正常 2=告警
    battery              {"level": 100, "alarm": 0}
    commonFaultDetection {"code": 0, "status": 0}
    silencer             {}                  1=开启静音 (可写, 实机无数据)

本适配器暴露:
   1. binary_sensor 烟雾告警 (alarm.alarm, device_class=smoke)
   2. binary_sensor 烟雾浓度等级 (smokeSensor.level==2)
   3. sensor 电池电量 (%) / binary_sensor 电池低电量
   4. sensor 故障码(原值) / binary_sensor 设备故障
   5. switch 静音 (silencer.on)

注: 与 2CUQ(麦乐克 MIR-SM100) 的区别 —— 2CUQ 告警位是 alarm.alarm 且有
   temperAlarm 防拆; 2GE8 用 smokeSensor.level 报告浓度等级, 无防拆字段。
"""

from __future__ import annotations

from typing import Any

from .api import EntitySpec
from .context import DeviceContext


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


class Product2GE8Adapter:
    prod_id = "2GE8"

    def entities(self, context: DeviceContext) -> tuple[EntitySpec, ...]:
        if context.profile is None or not context.has_service("alarm"):
            return ()

        specs: list[EntitySpec] = [
            EntitySpec(
                platform="binary_sensor",
                key="smoke",
                name="烟雾告警",
                state=lambda device: {"is_on": _number(device.value("alarm", "alarm")) == 1},
                metadata={"device_class": "smoke"},
            )
        ]

        if context.has_service("smokeSensor"):
            specs.append(
                EntitySpec(
                    platform="binary_sensor",
                    key="smoke_level",
                    name="烟雾浓度告警",
                    state=lambda device: {"is_on": _number(device.value("smokeSensor", "level")) == 2},
                    metadata={"device_class": "smoke"},
                )
            )

        if context.has_service("battery"):
            specs.append(
                EntitySpec(
                    platform="sensor",
                    key="battery_level",
                    name="电池电量",
                    state=lambda device: {"native_value": _number(device.value("battery", "level"))},
                    metadata={"unit": "%", "device_class": "battery", "state_class": "measurement"},
                )
            )
            specs.append(
                EntitySpec(
                    platform="binary_sensor",
                    key="battery_low",
                    name="电池低电量",
                    state=lambda device: {"is_on": _bool(device.value("battery", "alarm")) is True},
                    metadata={"device_class": "battery"},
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
            async def turn_on(device: DeviceContext, _data: dict[str, Any]) -> None:
                await device.async_send_service("silencer", {"on": 1})

            async def turn_off(device: DeviceContext, _data: dict[str, Any]) -> None:
                await device.async_send_service("silencer", {"on": 0})

            specs.append(
                EntitySpec(
                    platform="switch",
                    key="silencer",
                    name="静音",
                    state=lambda device: {"is_on": _bool(device.value("silencer", "on"))},
                    metadata={"icon": "mdi:volume-off"},
                    actions={"turn_on": turn_on, "turn_off": turn_off},
                )
            )

        return tuple(specs)


ADAPTER = Product2GE8Adapter()
