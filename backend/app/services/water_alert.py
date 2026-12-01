"""水质告警领域服务：告警记录由原始低值采样触发，复核通过样瓶复测领取单办理。

告警行保存触发时刻的阈值快照（阈值编号/版本/上下限），阈值后续调整不影响
已办告警对照最初低值读数与复测人；复核编排逻辑在 RetestPickupService.review_alert。
"""
from __future__ import annotations

from app.services.base import BaseModuleService


class WaterAlertService(BaseModuleService):
    MODULE = "water_alert"
    ENTITY = "水质告警"
    OPERATION_TERM = "办理告警"
    ACTION_HOLD = None
    LIST_FIELDS = [
        "告警编号", "监测指标", "告警等级", "原始读数", "阈值编号", "阈值版本",
        "阈值下限", "阈值上限", "告警时间", "河段", "采样点", "样瓶编号",
        "原登记编号", "关联领取单编号", "状态", "复核结论", "采纳读数",
        "复测人", "正式回执编号", "复核人", "复核时间", "负责人", "生效版本", "备注说明",
    ]
    REQUIRED_FIELDS = ["告警编号", "监测指标", "原始读数", "原登记编号"]
    STATUS_ORDER = ["待复核", "待复查", "已结束"]
    ACTION_RULES = {"办理复核": "待复查", "结束告警": "已结束"}
    NEGATIVE_ACTIONS: list[str] = []
