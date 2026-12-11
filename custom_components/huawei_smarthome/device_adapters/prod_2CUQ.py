"""User-contributed protocol for Huawei product 2CUQ (麦乐克无线烟感传感器).

设备类型: 烟雾传感器 (MIR-SM100), 经 BLE 网关上云
证据链(2026-11-03, 实机 devId 8b32f213-XXXX-XXXX-XXXX-XXXXXXXXXXXX):
    alarm                {"alarm": 0}     0=没有警情 1=有火警警情
    temperAlarm          {"alarm": 0}     0=关闭 1=打开 (防拆)
    battery              {"level": 100, "alarm": 0}
    commonFaultDetection {"code": 231, "status": 0}
        code 枚举表: 0=正常 145=传感器故障 231=传感器正常 (100/200 无描述)
        ⚠️ 实机长期报 231 —— 枚举里 231 恰好="传感器正常", 但 0 也是"正常",
        厂商枚举语义混乱, 故障码按原值上报不翻译, 故障判定用 status 字段
        (0=运行正常 1=设备运行异常)。

本适配器暴露:
   1. binary_sensor 烟雾告警 (device_class=smoke)
   2. binary_sensor 防拆警报 (device_class=tamper)
   3. sensor 电池电量 (%) / binary_sensor 电池低电量
   4. sensor 故障码 (原值)
   5. binary_sensor 设备故障 (commonFaultDetection.status==1)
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


class Product2CUQAdapter:
    prod_id = "2CUQ"

    def entities(self, context: DeviceContext) -> tuple[EntitySpec, ...]:
        if context.profile is None or not context.has_service("alarm"):
            return ()

        entities: list[EntitySpec] = [
            EntitySpec(
                platform="binary_sensor",
                key="smoke",
                name="烟雾告警",
                state=lambda device: {
                    "is_on": _number(device.value("alarm", "alarm")) == 1
                },
                metadata={"device_class": "smoke"},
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

        if context.has_service("commonFaultDetection"):
            entities.append(
                EntitySpec(
                    platform="sensor",
                    key="fault_code",
                    name="故障码",
                    state=lambda device: {
                        "native_value": _number(
                            device.value("commonFaultDetection", "code")
                        )
                    },
                    metadata={"icon": "mdi:alert-circle"},
                )
            )
            entities.append(
                EntitySpec(
                    platform="binary_sensor",
                    key="fault",
                    name="设备故障",
                    state=lambda device: {
                        "is_on": _number(
                            device.value("commonFaultDetection", "status")
                        )
                        == 1
                    },
                    metadata={"device_class": "problem"},
                )
            )

        return tuple(entities)


ADAPTER = Product2CUQAdapter()
