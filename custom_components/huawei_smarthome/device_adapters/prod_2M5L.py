"""User-contributed protocol for Huawei product 2M5L (720智能空气净化器 3i).

型号 KJ400F-C400i(柒贰零/720), deviceTypeId=013(空气净化器), protocolType=WiFi。
Profile: https://smarthome-drcn.dbankcdn.com/device/guide/2M5L/2M5L.json
        (已缓存于 .storage/huawei_smarthome/profiles/2M5L.json)

实机 1 台(KJ400F-C400i)验证读取; 写通道见文末「待实机验证」。
适配器结构沿用 prod_108t.py(KJ500F-EP500H), 两台机器是同厂同设备类型的近亲,
但服务建模差异不小, 不能直接复用 108T 的 sid/field 常量。

═══════════════════════════════════════════════════════
与 108T 的关键差异(以 Profile + 实机上报为准)
═══════════════════════════════════════════════════════

  * 服务拆分粒度不同: 108T 把电源/风速/模式/童锁/UV/负离子/屏幕/按键音/
    CAV/CMW/滤网告警 全塞在一个 `airPurifying` 服务里;
    2M5L 是独立服务: switch / fan / mode / childLockSwitch / screenSwitch /
    keytoneSwitch / cav / cmw / filterElement1。
  * **没有 UV / 负离子** —— C400i 硬件就不带, Profile 和实机均无此服务。
  * PM2.5 服务叫 `pm25`(字段 current / level), 不是 108T 的 `pm2p5`。
  * 风速在 `fan.gear`(枚举 1..4 档), 模式在 `mode.mode`(枚举 4 档:
    0手动 / 1自动 / 2睡眠 / **100节能**)。
  * 待机监测拆成两个服务: 总开关 `monitoringSwitch.on`,
    阈值在 `stbyMonitor.onPm25Value` / `offPm25Value`(Profile 量程 0..1000)。
    108T 是单服务 `stbyMonitor.{enable,onPm2p5Value,offPm2p5Value}`, 字段名都不同。
  * 滤芯服务叫 `filterElement1`(不是 filterElement), 寿命字段叫
    `leftPercentage`(不是 leftPer)。`reset` 在 Profile 标 **GPR(可写)**,
    108T 是只读 —— 所以这里可以建 button。
  * 多出来的服务: `city.outdoorPm25`(室外PM2.5, 实机有值 39)、
    `userInformations.realtimeFan`(实时风速 0..100)。
    `faultDetection.code` 的 Profile **带 enumList**(0正常/100仓门盖未关闭/
    101滤芯剩余10%...), 可以直接按 Profile 翻译, 不用像 108T 那样显示原始码。

═══════════════════════════════════════════════════════
实机上报快照(2026-11-03, KJ400F-C400i)
═══════════════════════════════════════════════════════

    switch          {"on": 1}
    mode            {"mode": 1}
    fan             {"gear": 1}
    childLockSwitch {"on": 0}
    screenSwitch    {"on": 6}          ← 不是 0/1! 是 0..255 的亮度等级
    keytoneSwitch   {"on": 1}
    faultDetection  {"code": 0, "status": 0}
    filterElement1  {"alarm": 0, "name": "", "leftTime": 249,
                     "leftPercentage": 83, "id": 1}
    pm25            {"current": 32, "level": 1}
    cav             {"current": 11.0636}   ← **浮点**, 不能取整, 取整即 unknown
    cmw             {"weight": 2054}
    stbyMonitor     {"onPm25Value": 35, "offPm25Value": 15}
    monitoringSwitch{"on": 0}
    city            {"outdoorPm25": 39, "code": "…"}
    userInformations{"realtimeFan": 1}
    airQuality      {"level": 1}

由实机数据纠正的两个直觉:
  1. `screenSwitch.on=6` 说明它是亮度/屏显等级而不是布尔开关 ——
     做成 number(0=熄屏, >0=等级)而不是 switch, 写入语义待实机验证。
  2. `cav.current` 带小数 —— 沿用 108T 的取整逻辑会永远返回 None。

═══════════════════════════════════════════════════════
⚠️ 待实机验证的写入(读取已验证)
═══════════════════════════════════════════════════════

  * 电源 / 风速 / 模式 / 童锁 / 按键音 / 待机监测 / 两个阈值:
    与 108T 同构, 预期可写, 但**尚未在本机实测** —— 首次使用时逐个点一遍。
  * `keytoneSwitch.on` 的 Profile 枚举 descEn 与 descCh 互相矛盾
    (enumVal=1 descEn="off" descCh="开")。本适配器采信 descCh: 1=开。
    ✅ 2026-11-03 实机(KJ400F-C400i)验证: descCh 正确, 按键音开关方向无误。
  * `screenSwitch.on` ✅ 2026-11-03 实机验证: 只有 4 档,
    **1=无(熄屏) / 2=弱 / 4=中 / 6=亮**(实机长期值 6, 与「亮」一致)。
    Profile 无 enumList 且量程 0..255 是虚标, 实际离散取值就这 4 个;
    已按此做成 select。写入路径请按四档各点一次确认。
  * `filterElement1.reset` 写 1 = 耗材复位(滤芯寿命重置为 100%)。
    仅在更换新滤芯时按, 误按会丢失寿命统计。
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from .api import EntitySpec
from .context import DeviceContext


# ------------------------------------------------------------ 服务 / 字段常量

_SWITCH_SID = "switch"
_ON_FIELD = "on"                        # RW bool 电源

_FAN_SID = "fan"
_GEAR_FIELD = "gear"                    # RW 枚举 1..4 档

_MODE_SID = "mode"
_MODE_FIELD = "mode"                    # RW 枚举 0手动 1自动 2睡眠 100节能

_CHILD_LOCK_SID = "childLockSwitch"     # RW bool 童锁
_KEYTONE_SID = "keytoneSwitch"          # RW bool 按键音(descEn/descCh 矛盾, 采信 descCh)
_SCREEN_SID = "screenSwitch"            # RW int 0..255 屏显等级(0=熄屏, 推断)

_STBY_MASTER_SID = "monitoringSwitch"   # RW bool 待机监测总开关
_STBY_SID = "stbyMonitor"
_STBY_ON_FIELD = "onPm25Value"          # RW 自动开机阈值 0..1000
_STBY_OFF_FIELD = "offPm25Value"        # RW 自动关机阈值 0..1000

# screenSwitch.on 的实际档位(2026-11-03 实机验证; Profile 无 enumList,
# 量程 0..255 为虚标, 实际只取这 4 个离散值, 1=无 即熄屏)
_SCREEN_LEVELS: dict[int, str] = {1: "无", 2: "弱", 4: "中", 6: "亮"}

_PM25_SID = "pm25"
_PM25_VALUE_FIELD = "current"           # R µg/m³
_PM25_LEVEL_FIELD = "level"             # R 枚举 1优 2良 3差

_AQ_SID = "airQuality"
_AQ_LEVEL_FIELD = "level"               # R 枚举 0未知 1优 2良 3差

_FILTER_SID = "filterElement1"
_FILTER_LEFT_PER_FIELD = "leftPercentage"   # R 0..100 %
_FILTER_LEFT_TIME_FIELD = "leftTime"        # R hour
_FILTER_ALARM_FIELD = "alarm"               # R 枚举(1=有告警, descCh 为准)
_FILTER_RESET_FIELD = "reset"               # RW 枚举 1=耗材复位

_FAULT_SID = "faultDetection"
_FAULT_STATUS_FIELD = "status"          # R 枚举 0正常 1异常
_FAULT_CODE_FIELD = "code"              # R 枚举(Profile 带 enumList)

_CAV_SID = "cav"
_CAV_FIELD = "current"                  # R m³, 浮点

_CMW_SID = "cmw"
_CMW_FIELD = "weight"                   # R 洁净颗粒物重量(单位未证实)

_CITY_SID = "city"
_OUTDOOR_PM25_FIELD = "outdoorPm25"     # R µg/m³

_REALTIME_SID = "userInformations"
_REALTIME_FAN_FIELD = "realtimeFan"     # R 0..100


# fan.gear 只有 4 档 -> HA fan 的百分比(25% 一档)
_WIND_MIN = 1
_WIND_MAX = 4
_STEP_PERCENT = 100 // _WIND_MAX        # 25


# ------------------------------------------------------------------- 取值工具


def _bool(value: Any) -> bool | None:
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        normalized = value.strip().casefold()
        if normalized in {"1", "true", "on"}:
            return True
        if normalized in {"0", "false", "off"}:
            return False
        return None
    if isinstance(value, (int, float)):
        return bool(value)
    return None


def _number(value: Any) -> float | None:
    """上报值可能是 int / float / 数字字符串; 取不到就 None, 不谎报 0。"""

    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str):
        try:
            return float(value.strip())
        except (TypeError, ValueError):
            return None
    return None


def _int_or_none(value: Any) -> int | None:
    raw = _number(value)
    if raw is None:
        return None
    if abs(raw - round(raw)) < 1e-9:
        return int(round(raw))
    return None


def _float_round(value: Any, digits: int = 2) -> float | None:
    """保留小数(cav.current 上报 11.0636 这类浮点, 取整即丢)。"""

    raw = _number(value)
    if raw is None:
        return None
    return round(raw, digits)


def _has_data(context: DeviceContext, sid: str, field: str | None = None) -> bool:
    """门控: 实机有没有这个服务, 以及有没有这个字段。"""

    if not context.has_service(sid):
        return False
    if field is None:
        return bool(context.service_state(sid))
    return field in context.service_state(sid)


def _enum_table(profile: Any, sid: str, field: str) -> dict[str, str]:
    """从 Profile 的 enumList 取 "取值 -> 中文描述", 不硬编码。"""

    table: dict[str, str] = {}
    if not isinstance(profile, Mapping):
        return table
    for service in profile.get("services") or []:
        if not isinstance(service, Mapping) or service.get("serviceId") != sid:
            continue
        for characteristic in service.get("characteristics") or []:
            if not isinstance(characteristic, Mapping):
                continue
            if characteristic.get("characteristicName") != field:
                continue
            for item in characteristic.get("enumList") or []:
                if not isinstance(item, Mapping):
                    continue
                raw = item.get("enumVal")
                label = item.get("descCh") or item.get("descEn")
                if raw is None or not label:
                    continue
                table[str(raw)] = str(label)
    return table


def _enum_text(context: DeviceContext, sid: str, field: str) -> str | None:
    """把上报值翻译成 Profile 里写的中文; 查不到返回 None, 不猜。"""

    value = context.value(sid, field)
    if value is None or isinstance(value, bool):
        return None
    return _enum_table(context.profile, sid, field).get(str(value))


def _coerce_enum(raw: str) -> Any:
    """Profile 的 enumVal 常写成字符串('0'/'100'), 下发时转成数字更稳妥。"""

    try:
        return int(str(raw).strip())
    except (TypeError, ValueError):
        return raw


# ------------------------------------------------------------------ 档位换算


def _percent_to_gear(percent: float) -> int:
    """HA 的百分比 -> 设备档位。0 会被夹到 1 档(设备没有 0 档)。"""

    gear = int(round(percent / _STEP_PERCENT))
    return max(_WIND_MIN, min(_WIND_MAX, gear))


def _gear_to_percent(gear: Any) -> int | None:
    """设备档位 -> HA 的百分比。"""

    raw = _int_or_none(gear)
    if raw is None or raw <= 0:
        return None
    return int(max(_WIND_MIN, min(_WIND_MAX, raw)) * _STEP_PERCENT)


# ------------------------------------------------------------- 实体构造函数


def _switch_spec(
    key: str,
    name: str,
    sid: str,
    field: str,
    icon: str | None = None,
) -> EntitySpec:
    """可读写布尔位。写 1/0(华为协议惯例), 不是 True/False。"""

    async def turn_on(device: DeviceContext, _data: Mapping[str, Any]) -> None:
        await device.async_send_service(sid, {field: 1})

    async def turn_off(device: DeviceContext, _data: Mapping[str, Any]) -> None:
        await device.async_send_service(sid, {field: 0})

    metadata = {"icon": icon} if icon else {}

    return EntitySpec(
        platform="switch",
        key=key,
        name=name,
        state=lambda device: {"is_on": _bool(device.value(sid, field))},
        metadata=metadata,
        actions={"turn_on": turn_on, "turn_off": turn_off},
    )


def _binary_spec(
    key: str,
    name: str,
    sid: str,
    field: str,
    device_class: str,
    icon: str | None = None,
) -> EntitySpec:
    """只读布尔位(故障 / 滤芯更换提醒)。"""

    metadata: dict[str, Any] = {"device_class": device_class}
    if icon:
        metadata["icon"] = icon

    return EntitySpec(
        platform="binary_sensor",
        key=key,
        name=name,
        state=lambda device: {"is_on": _bool(device.value(sid, field))},
        metadata=metadata,
    )


def _sensor_spec(
    key: str,
    name: str,
    sid: str,
    field: str,
    unit: str | None = None,
    device_class: str | None = None,
    state_class: str | None = None,
    icon: str | None = None,
) -> EntitySpec:
    """数值型传感器(整数值)。"""

    metadata: dict[str, Any] = {}
    if unit:
        metadata["unit"] = unit
    if device_class:
        metadata["device_class"] = device_class
    if state_class:
        metadata["state_class"] = state_class
    if icon:
        metadata["icon"] = icon

    return EntitySpec(
        platform="sensor",
        key=key,
        name=name,
        state=lambda device: {"native_value": _int_or_none(device.value(sid, field))},
        metadata=metadata,
    )


def _float_sensor_spec(
    key: str,
    name: str,
    sid: str,
    field: str,
    unit: str | None = None,
    state_class: str | None = None,
    icon: str | None = None,
    digits: int = 2,
) -> EntitySpec:
    """浮点数值传感器(cav.current 是 11.0636 这类小数)。"""

    metadata: dict[str, Any] = {}
    if unit:
        metadata["unit"] = unit
    if state_class:
        metadata["state_class"] = state_class
    if icon:
        metadata["icon"] = icon

    return EntitySpec(
        platform="sensor",
        key=key,
        name=name,
        state=lambda device: {
            "native_value": _float_round(device.value(sid, field), digits)
        },
        metadata=metadata,
    )


def _enum_sensor_spec(
    key: str,
    name: str,
    sid: str,
    field: str,
    icon: str | None = None,
) -> EntitySpec:
    """枚举型传感器(PM2.5 等级 / 空气质量 / 故障码)。"""

    metadata = {"icon": icon} if icon else {}

    return EntitySpec(
        platform="sensor",
        key=key,
        name=name,
        state=lambda device: {"native_value": _enum_text(device, sid, field)},
        metadata=metadata,
    )


def _number_spec(
    key: str,
    name: str,
    sid: str,
    field: str,
    minimum: float,
    maximum: float,
    step: float = 1,
    unit: str | None = None,
    icon: str | None = None,
) -> EntitySpec:
    """可写数值量。number.py 直接取 metadata["min"]/["max"], 缺了 KeyError。"""

    async def set_value(device: DeviceContext, data: Mapping[str, Any]) -> None:
        raw = _number(data.get("value"))
        if raw is None:
            return
        clamped = max(minimum, min(maximum, raw))
        await device.async_send_service(sid, {field: int(round(clamped))})

    metadata: dict[str, Any] = {"min": minimum, "max": maximum, "step": step}
    if unit:
        metadata["unit"] = unit
    if icon:
        metadata["icon"] = icon

    return EntitySpec(
        platform="number",
        key=key,
        name=name,
        state=lambda device: {"native_value": _int_or_none(device.value(sid, field))},
        metadata=metadata,
        actions={"set_value": set_value},
    )


def _button_spec(key: str, name: str, sid: str, field: str, icon: str) -> EntitySpec:
    """一次性动作按钮(滤芯复位)。写枚举值 1; button 平台无状态。"""

    async def press(device: DeviceContext, _data: Mapping[str, Any]) -> None:
        await device.async_send_service(sid, {field: 1})

    return EntitySpec(
        platform="button",
        key=key,
        name=name,
        state=lambda device: {},
        metadata={"icon": icon},
        actions={"press": press},
    )


def _select_spec(
    key: str,
    name: str,
    sid: str,
    field: str,
    levels: Mapping[int, str],
    icon: str | None = None,
) -> EntitySpec:
    """离散档位选择器。

    state 键必须是 `current_option`, 写入动作为 `select_option`
    (select.py 只认这两个名字, 写错不报错但不显示)。
    实机上报了不在表里的值时返回 None(显示未知), 不猜最近的档位。
    """

    value_to_label = {str(v): l for v, l in levels.items()}
    label_to_value = {l: v for v, l in levels.items()}

    async def select_option(device: DeviceContext, data: Mapping[str, Any]) -> None:
        option = data.get("option")
        if option is None or option not in label_to_value:
            return
        await device.async_send_service(sid, {field: label_to_value[option]})

    metadata: dict[str, Any] = {"options": list(levels.values())}
    if icon:
        metadata["icon"] = icon

    return EntitySpec(
        platform="select",
        key=key,
        name=name,
        state=lambda device: {
            "current_option": value_to_label.get(
                str(device.value(sid, field))
            )
        },
        metadata=metadata,
        actions={"select_option": select_option},
    )


def _purifier_fan_spec(context: DeviceContext) -> EntitySpec:
    """净化器主实体: 一个 fan 管电源 + 风速 + 模式。

    ⚠️ fan.py 读的 state 键是 `is_on` / `percentage` / `preset_mode`,
    写错键名不报错、只会永远不显示。
    """

    preset_table = _enum_table(context.profile, _MODE_SID, _MODE_FIELD)
    preset_modes = list(preset_table.values())

    def read(device: DeviceContext) -> dict[str, Any]:
        return {
            "is_on": _bool(device.value(_SWITCH_SID, _ON_FIELD)),
            "percentage": _gear_to_percent(device.value(_FAN_SID, _GEAR_FIELD)),
            "preset_mode": _enum_text(device, _MODE_SID, _MODE_FIELD),
        }

    async def turn_on(device: DeviceContext, data: Mapping[str, Any]) -> None:
        # 一次只能写一个 sid, 「开机并设到某档」要连发多条, 顺序执行。
        await device.async_send_service(_SWITCH_SID, {_ON_FIELD: 1})
        percent = _number(data.get("percentage"))
        if percent is not None and percent > 0:
            await device.async_send_service(
                _FAN_SID, {_GEAR_FIELD: _percent_to_gear(percent)}
            )
        preset = data.get("preset_mode")
        if preset:
            for raw, label in preset_table.items():
                if label == preset:
                    await device.async_send_service(
                        _MODE_SID, {_MODE_FIELD: _coerce_enum(raw)}
                    )
                    break

    async def turn_off(device: DeviceContext, _data: Mapping[str, Any]) -> None:
        await device.async_send_service(_SWITCH_SID, {_ON_FIELD: 0})

    async def set_percentage(device: DeviceContext, data: Mapping[str, Any]) -> None:
        percent = _number(data.get("percentage"))
        if percent is None:
            return
        await device.async_send_service(
            _FAN_SID, {_GEAR_FIELD: _percent_to_gear(percent)}
        )

    async def set_preset_mode(device: DeviceContext, data: Mapping[str, Any]) -> None:
        preset = data.get("preset_mode")
        if not preset:
            return
        for raw, label in preset_table.items():
            if label == preset:
                await device.async_send_service(
                    _MODE_SID, {_MODE_FIELD: _coerce_enum(raw)}
                )
                return

    metadata: dict[str, Any] = {
        "supports_percentage": True,
        "percentage_step": _STEP_PERCENT,
    }
    if preset_modes:
        metadata["preset_modes"] = preset_modes

    return EntitySpec(
        platform="fan",
        key="purifier",
        name="空气净化器",
        state=read,
        metadata=metadata,
        actions={
            "turn_on": turn_on,
            "turn_off": turn_off,
            "set_percentage": set_percentage,
            "set_preset_mode": set_preset_mode,
        },
    )


# ------------------------------------------------------------------- 适配器


class Product2M5LAdapter:
    """2M5L KJ400F-C400i 720智能空气净化器 3i。"""

    prod_id = "2M5L"

    def entities(self, context: DeviceContext) -> tuple[EntitySpec, ...]:
        if context.profile is None:
            return ()

        specs: list[EntitySpec] = []

        # ---- 主实体: 电源 + 风速 + 模式 --------------------------------
        if _has_data(context, _SWITCH_SID, _ON_FIELD):
            specs.append(_purifier_fan_spec(context))

        # ---- 附属开关 ----------------------------------------------------
        if _has_data(context, _CHILD_LOCK_SID, _ON_FIELD):
            specs.append(
                _switch_spec("childLock", "童锁", _CHILD_LOCK_SID, _ON_FIELD, "mdi:lock")
            )
        if _has_data(context, _KEYTONE_SID, _ON_FIELD):
            specs.append(
                _switch_spec(
                    "keytoneSwitch",
                    "按键音",
                    _KEYTONE_SID,
                    _ON_FIELD,
                    "mdi:volume-high",
                )
            )
        # 待机监测总开关: 108T 在 stbyMonitor.enable, 这台是独立服务
        if _has_data(context, _STBY_MASTER_SID, _ON_FIELD):
            specs.append(
                _switch_spec(
                    "standby_monitor",
                    "待机自动开关",
                    _STBY_MASTER_SID,
                    _ON_FIELD,
                    "mdi:power-sleep",
                )
            )

        # ---- 屏幕亮度(实机仅 无/弱/中/亮 = 1/2/4/6 四档) ----------------
        # 首版误做成 number(0..255), 2026-11-03 实机验证后改为 select。
        if _has_data(context, _SCREEN_SID, _ON_FIELD):
            specs.append(
                _select_spec(
                    "screen_level",
                    "屏幕亮度",
                    _SCREEN_SID,
                    _ON_FIELD,
                    _SCREEN_LEVELS,
                    "mdi:monitor-small",
                )
            )

        # ---- 空气质量 -----------------------------------------------------
        if _has_data(context, _PM25_SID, _PM25_VALUE_FIELD):
            specs.append(
                _sensor_spec(
                    "pm2p5",
                    "PM2.5",
                    _PM25_SID,
                    _PM25_VALUE_FIELD,
                    unit="µg/m³",
                    device_class="pm25",
                    state_class="measurement",
                )
            )
        if _has_data(context, _PM25_SID, _PM25_LEVEL_FIELD):
            specs.append(
                _enum_sensor_spec(
                    "pm2p5_level",
                    "PM2.5等级",
                    _PM25_SID,
                    _PM25_LEVEL_FIELD,
                    "mdi:air-filter",
                )
            )
        if _has_data(context, _AQ_SID, _AQ_LEVEL_FIELD):
            specs.append(
                _enum_sensor_spec(
                    "air_quality_level",
                    "空气质量等级",
                    _AQ_SID,
                    _AQ_LEVEL_FIELD,
                    "mdi:molecule",
                )
            )
        # 室外 PM2.5(设备按 city.code 拉取, 实机有值)
        if _has_data(context, _CITY_SID, _OUTDOOR_PM25_FIELD):
            specs.append(
                _sensor_spec(
                    "outdoor_pm25",
                    "室外PM2.5",
                    _CITY_SID,
                    _OUTDOOR_PM25_FIELD,
                    unit="µg/m³",
                    device_class="pm25",
                    state_class="measurement",
                    icon="mdi:weather-windy",
                )
            )

        # ---- 滤芯 / 累计量 --------------------------------------------------
        if _has_data(context, _FILTER_SID, _FILTER_LEFT_PER_FIELD):
            specs.append(
                _sensor_spec(
                    "filter_left_percent",
                    "滤芯剩余寿命",
                    _FILTER_SID,
                    _FILTER_LEFT_PER_FIELD,
                    unit="%",
                    icon="mdi:air-filter",
                )
            )
        if _has_data(context, _FILTER_SID, _FILTER_LEFT_TIME_FIELD):
            specs.append(
                _sensor_spec(
                    "filter_left_time",
                    "滤芯剩余时长",
                    _FILTER_SID,
                    _FILTER_LEFT_TIME_FIELD,
                    unit="h",
                    icon="mdi:timer-outline",
                )
            )
        if _has_data(context, _FILTER_SID, _FILTER_ALARM_FIELD):
            specs.append(
                _binary_spec(
                    "filter_replace_alarm",
                    "滤芯更换提醒",
                    _FILTER_SID,
                    _FILTER_ALARM_FIELD,
                    "problem",
                    "mdi:air-filter",
                )
            )
        # Profile 标 GPR(可写), 108T 是只读 —— 这台可以建 button。
        # 误按会把滤芯寿命重置为 100%, 文档里已警告。
        # 注意: 实机从不在状态里上报 `reset` 字段(纯写入位), 所以门控只查服务存在。
        if _has_data(context, _FILTER_SID):
            specs.append(
                _button_spec(
                    "filter_reset",
                    "滤芯复位",
                    _FILTER_SID,
                    _FILTER_RESET_FIELD,
                    "mdi:restore",
                )
            )
        # cav.current 是浮点, 必须走 float 通道。
        if _has_data(context, _CAV_SID, _CAV_FIELD):
            specs.append(
                _float_sensor_spec(
                    "cumulative_purified",
                    "累计净化量",
                    _CAV_SID,
                    _CAV_FIELD,
                    unit="m³",
                    state_class="total_increasing",
                    icon="mdi:air-purifier",
                )
            )
        if _has_data(context, _CMW_SID, _CMW_FIELD):
            # 单位 Profile 未证实(描述提到 µg 量级上报), 先不带单位。
            specs.append(
                _sensor_spec(
                    "cumulative_weight",
                    "洁净颗粒物重量",
                    _CMW_SID,
                    _CMW_FIELD,
                    state_class="total_increasing",
                    icon="mdi:weight",
                )
            )

        # ---- 实时风速 -----------------------------------------------------
        if _has_data(context, _REALTIME_SID, _REALTIME_FAN_FIELD):
            specs.append(
                _sensor_spec(
                    "realtime_fan",
                    "实时风速",
                    _REALTIME_SID,
                    _REALTIME_FAN_FIELD,
                    unit="%",
                    icon="mdi:fan",
                )
            )

        # ---- 故障 -----------------------------------------------------------
        # status: 0正常 1异常(Profile enumList)。
        if _has_data(context, _FAULT_SID, _FAULT_STATUS_FIELD):
            specs.append(
                _binary_spec(
                    "fault",
                    "故障",
                    _FAULT_SID,
                    _FAULT_STATUS_FIELD,
                    "problem",
                )
            )
        # code 的 Profile **带** enumList(0正常/100仓门盖未关闭/101滤芯剩余10%...),
        # 直接按 Profile 翻译; 没见过的码显示「未知」, 不硬编码。
        if _has_data(context, _FAULT_SID, _FAULT_CODE_FIELD):
            specs.append(
                _enum_sensor_spec(
                    "fault_code",
                    "故障码",
                    _FAULT_SID,
                    _FAULT_CODE_FIELD,
                    "mdi:alert-circle-outline",
                )
            )

        # ---- 待机监测阈值(0..1000, Profile 明确给了量程) --------------------
        if _has_data(context, _STBY_SID, _STBY_ON_FIELD):
            specs.append(
                _number_spec(
                    "standby_on_pm25",
                    "自动开机PM2.5阈值",
                    _STBY_SID,
                    _STBY_ON_FIELD,
                    0,
                    1000,
                    unit="µg/m³",
                )
            )
        if _has_data(context, _STBY_SID, _STBY_OFF_FIELD):
            specs.append(
                _number_spec(
                    "standby_off_pm25",
                    "自动关机PM2.5阈值",
                    _STBY_SID,
                    _STBY_OFF_FIELD,
                    0,
                    1000,
                    unit="µg/m³",
                )
            )

        return tuple(specs)


ADAPTER = Product2M5LAdapter()
