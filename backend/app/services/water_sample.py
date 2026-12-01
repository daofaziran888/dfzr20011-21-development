"""水质采样领域服务：关联巡护路线，采样后可查询同路线物种观察。"""
from __future__ import annotations

from typing import Any

from app.services.base import BaseModuleService
from app.store import store


class WaterSampleService(BaseModuleService):
    MODULE = "water_sample"
    ENTITY = "采样记录"
    OPERATION_TERM = "登记采样"
    ACTION_HOLD = None
    LIST_FIELDS = ["采样点", "采样日期", "pH值", "溶解氧", "浊度值", "登记编号", "样瓶编号", "河段", "负责人", "生效版本", "备注说明"]
    REQUIRED_FIELDS = ["采样点", "pH值", "溶解氧"]
    STATUS_ORDER = ["草稿", "待确认", "已确认", "已撤回"]
    ACTION_RULES = {"登记采样": "已确认", "提交确认": "待确认", "撤回记录": "已撤回"}
    NEGATIVE_ACTIONS = ["撤回记录"]

    def create_with_route(self, values: dict[str, Any], route_id: int | None = None) -> tuple[dict[str, Any] | None, list[str]]:
        """创建采样记录并可选关联巡护路线。"""
        with store.edit(self.MODULE):
            entry, missing = self._create_entry(values)
            if entry and route_id:
                store.link_sample_to_route(entry["id"], route_id)
        return entry, missing

    def get_sample_photos(self, sample_id: int) -> list[dict[str, Any]]:
        """获取绑定到此采样记录的现场影像。"""
        return store.get_sample_photos(sample_id)