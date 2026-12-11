"""User-contributed protocol for Huawei product 2BB8 (海雀智能摄像头S DZ01).

设备类型: 摄像头(node_type=GATEWAY), 海雀生态
⚠️ 局限说明(2026-11-03):
   - 实机自 2026-10-14 起离线(online=False), 快照为最后一次上报。
   - 本 Profile 无视频流能力, HA camera 平台做不了; 只暴露告警/开关类实体。
   - Profile 的 perm 字段大量为空(不规范), 以下按实机上报推断语义。
证据链(实机快照 devId 83525136-XXXX-XXXX-XXXX-XXXXXXXXXXXX):
    carmera {"on": 0, "shoot": 0, "cruise": 0,
             "audioAlarm": 1, "videoAlarm": 1,
             "babyCryAlarm": 1, "humanBodyAlarm": 1, "alarmID": "..."}
        ⚠️ audioAlarm/videoAlarm 枚举是反直觉的: 0=告警出现 1=告警消失
           (descCh: "声音告警"/"声音告警消失")
        babyCryAlarm: 0=哭声告警消失 1=哭声告警
        humanBodyAlarm: 0=关 1=开 (Profile 枚举写法像设置项,
           但 perm 只读, 按上报状态解释, 语义待设备上线后验证)
        cruise: 0/1 巡航开关 (W=Y, 可写)

本适配器暴露:
   1. binary_sensor 声音告警 (audioAlarm==0, device_class=sound)
   2. binary_sensor 视频告警 (videoAlarm==0, device_class=motion)
   3. binary_sensor 婴儿哭声告警 (babyCryAlarm==1)
   4. binary_sensor 人形检测告警 (humanBodyAlarm==1, 语义待验证)
   5. switch 自动巡航 (cruise, 可写未实测)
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


def _binary_spec(
    key: str,
    name: str,
    field: str,
    on_value: int,
    device_class: str,
) -> EntitySpec:
    return EntitySpec(
        platform="binary_sensor",
        key=key,
        name=name,
        state=lambda device: {
            "is_on": _number(device.value("carmera", field)) == on_value
        },
        metadata={"device_class": device_class},
    )


class Product2BB8Adapter:
    prod_id = "2BB8"

    def entities(self, context: DeviceContext) -> tuple[EntitySpec, ...]:
        if context.profile is None or not context.has_service("carmera"):
            return ()

        entities: list[EntitySpec] = [
            # audioAlarm/videoAlarm: 0=告警 1=告警消失(反直觉枚举, 见文件头)
            _binary_spec("audio_alarm", "声音告警", "audioAlarm", 0, "sound"),
            _binary_spec("video_alarm", "移动告警", "videoAlarm", 0, "motion"),
            _binary_spec("baby_cry", "婴儿哭声告警", "babyCryAlarm", 1, "sound"),
            _binary_spec("human_alarm", "人形检测告警", "humanBodyAlarm", 1, "motion"),
        ]

        async def cruise_on(device: DeviceContext, _data: dict[str, Any]) -> None:
            await device.async_send_service("carmera", {"cruise": 1})

        async def cruise_off(device: DeviceContext, _data: dict[str, Any]) -> None:
            await device.async_send_service("carmera", {"cruise": 0})

        entities.append(
            EntitySpec(
                platform="switch",
                key="cruise",
                name="自动巡航",
                state=lambda device: {"is_on": _bool(device.value("carmera", "cruise"))},
                metadata={"icon": "mdi:rotate-360"},
                actions={"turn_on": cruise_on, "turn_off": cruise_off},
            )
        )

        return tuple(entities)


ADAPTER = Product2BB8Adapter()
