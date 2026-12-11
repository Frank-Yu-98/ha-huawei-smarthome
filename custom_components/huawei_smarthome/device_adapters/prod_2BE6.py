"""User-contributed protocol for Huawei product 2BE6 (麦乐克红外人体移动传感器).

设备类型: PIR 人体移动传感器 (MIR-IR100), 经 BLE 网关上云
证据链(2026-11-03, 实机 devId 86bf9b66-XXXX-XXXX-XXXX-XXXXXXXXXXXX):
    motionDetected {"motionDetected": 0}   0=无人移动 1=有人移动
    status         {"status": 0}           0=无人 1=有人
    battery        {"level": 100, "alarm": 0}

本适配器暴露:
   1. binary_sensor 移动侦测 (device_class=motion)
   2. binary_sensor 有人占用 (device_class=occupancy, status 服务)
   3. sensor 电池电量 (%)
   4. binary_sensor 电池低电量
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


class Product2BE6Adapter:
    prod_id = "2BE6"

    def entities(self, context: DeviceContext) -> tuple[EntitySpec, ...]:
        if context.profile is None or not context.has_service("motionDetected"):
            return ()

        entities: list[EntitySpec] = [
            EntitySpec(
                platform="binary_sensor",
                key="motion",
                name="移动侦测",
                state=lambda device: {
                    "is_on": _number(device.value("motionDetected", "motionDetected")) == 1
                },
                metadata={"device_class": "motion"},
            ),
        ]

        if context.has_service("status"):
            entities.append(
                EntitySpec(
                    platform="binary_sensor",
                    key="occupancy",
                    name="有人占用",
                    state=lambda device: {
                        "is_on": _number(device.value("status", "status")) == 1
                    },
                    metadata={"device_class": "occupancy"},
                )
            )

        if context.has_service("battery"):
            entities.append(
                EntitySpec(
                    platform="sensor",
                    key="battery_level",
                    name="电池电量",
                    state=lambda device: {
                        "native_value": _number(device.value("battery", "level"))
                    },
                    metadata={"unit": "%", "device_class": "battery"},
                )
            )
            entities.append(
                EntitySpec(
                    platform="binary_sensor",
                    key="battery_low",
                    name="电池低电量",
                    state=lambda device: {
                        "is_on": _bool(device.value("battery", "alarm")) is True
                    },
                    metadata={"device_class": "battery"},
                )
            )

        return tuple(entities)


ADAPTER = Product2BE6Adapter()
