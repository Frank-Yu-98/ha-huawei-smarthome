"""User-contributed protocol for Huawei product 2BE8 (麦乐克无线温湿度传感器).

设备类型: 温湿度传感器 (MIR-TE100), 经 BLE 网关上云
证据链(2026-11-03, 实机 devId 414d31ef-XXXX-XXXX-XXXX-XXXXXXXXXXXX):
    temperature {"current": 23, "level": 3, "target": -1}
        Profile 声明 min=-100 max=450 —— 与实机上报矛盾:
        实报 23 而客厅约 23°C, 说明 device 报的就是摄氏度原值
        (Profile 量程疑似 0.1°C 刻度虚标, 参照 2M5L screenSwitch 教训不换算)。
        level: 1=寒冷 2=冷 3=舒适 4=热 5=酷热
    humidity {"current": 66, "level": 3}
        0..100 %RH, level: 1=干燥 2=略干 3=舒适 4=潮湿
    battery {"level": 100, "alarm": 0}

本适配器暴露:
   1. sensor 温度 (°C)
   2. sensor 湿度 (%)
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


class Product2BE8Adapter:
    prod_id = "2BE8"

    def entities(self, context: DeviceContext) -> tuple[EntitySpec, ...]:
        if context.profile is None or not context.has_service("temperature"):
            return ()

        entities: list[EntitySpec] = [
            EntitySpec(
                platform="sensor",
                key="temperature",
                name="温度",
                state=lambda device: {
                    "native_value": _number(device.value("temperature", "current"))
                },
                metadata={"unit": "°C", "device_class": "temperature",
                          "state_class": "measurement"},
            ),
        ]

        if context.has_service("humidity"):
            entities.append(
                EntitySpec(
                    platform="sensor",
                    key="humidity",
                    name="湿度",
                    state=lambda device: {
                        "native_value": _number(device.value("humidity", "current"))
                    },
                    metadata={"unit": "%", "device_class": "humidity",
                              "state_class": "measurement"},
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


ADAPTER = Product2BE8Adapter()
