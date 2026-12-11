"""User-contributed protocol for Huawei product 2CUR (麦乐克燃气泄漏传感器).

设备类型: 燃气传感器 (MIR-GA100), 经 BLE 网关上云
证据链(2026-11-03, 实机 devId 2f6e9678-XXXX-XXXX-XXXX-XXXXXXXXXXXX):
    alarm                {"alarm": 0}     0=正常 1=告警
    commonFaultDetection {"code": 231, "status": 0}
        code 枚举表: 0=正常 145=传感器故障 231=传感器正常
        ⚠️ 厂商枚举语义混乱(0 和 231 都标"正常"), 按原值上报不翻译,
        故障判定用 status 字段(0=正常 1=设备运行异常)。
    (此型号无 battery 服务)

本适配器暴露:
   1. binary_sensor 燃气泄漏告警 (device_class=gas)
   2. sensor 故障码 (原值)
   3. binary_sensor 设备故障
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


class Product2CURAdapter:
    prod_id = "2CUR"

    def entities(self, context: DeviceContext) -> tuple[EntitySpec, ...]:
        if context.profile is None or not context.has_service("alarm"):
            return ()

        entities: list[EntitySpec] = [
            EntitySpec(
                platform="binary_sensor",
                key="gas_leak",
                name="燃气泄漏告警",
                state=lambda device: {
                    "is_on": _number(device.value("alarm", "alarm")) == 1
                },
                metadata={"device_class": "gas"},
            ),
        ]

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


ADAPTER = Product2CURAdapter()
