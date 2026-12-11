"""User-contributed protocol for Huawei product 2BE5 (麦乐克门窗开关传感器).

设备类型: 门磁传感器 (MIR-MC100), 经 BLE 网关(1888044e-...)上云
证据链(2026-11-03, 实机 devId 56531cbc-XXXX-XXXX-XXXX-XXXXXXXXXXXX):
    doorEvent   {"on": 0}        1=打开 0=关闭 (事件镜像)
    status      {"status": 0}    0=关闭 1=打开
    temperAlarm {"alarm": 1}     0=关闭 1=打开 (防拆)
    battery     {"level": 39, "alarm": 0}   alarm: 1=低电量告警

本适配器暴露:
   1. binary_sensor 门磁开关 (device_class=opening, status.status==1 为开)
   2. binary_sensor 防拆警报 (device_class=tamper)
   3. sensor 电池电量 (%)
   4. binary_sensor 电池低电量

doorEvent.on 与 status.status 语义重复(一个是事件一个是稳态),
取 status 做门磁实体, doorEvent 不单独建实体。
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


class Product2BE5Adapter:
    prod_id = "2BE5"

    def entities(self, context: DeviceContext) -> tuple[EntitySpec, ...]:
        if context.profile is None or not context.has_service("status"):
            return ()

        entities: list[EntitySpec] = [
            EntitySpec(
                platform="binary_sensor",
                key="door",
                name="门磁",
                state=lambda device: {
                    "is_on": _number(device.value("status", "status")) == 1
                },
                metadata={"device_class": "opening"},
            ),
        ]

        if context.has_service("temperAlarm"):
            entities.append(
                EntitySpec(
                    platform="binary_sensor",
                    key="tamper",
                    name="防拆警报",
                    state=lambda device: {
                        "is_on": _number(device.value("temperAlarm", "alarm")) == 1
                    },
                    metadata={"device_class": "tamper"},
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


ADAPTER = Product2BE5Adapter()
