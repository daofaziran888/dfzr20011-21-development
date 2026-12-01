"""预警阈值领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。

额外提供 adjust_threshold：调整阈值时保留调整历史，已生成告警里的阈值快照
不会被改写，因此之后调整阈值仍能查回办告警时对照的原始下限/上限。
"""
from __future__ import annotations

from typing import Any

from app.services.base import BaseModuleService
from app.services.retest_pickup import now_str
from app.store import store


class WarningService(BaseModuleService):
    MODULE = "warning"
    ENTITY = "阈值配置"
    OPERATION_TERM = "配置阈值"
    ACTION_HOLD = None
    LIST_FIELDS = ["监测指标", "预警上限", "预警下限", "接收人员", "登记编号", "负责人", "生效版本", "备注说明"]
    REQUIRED_FIELDS = ["监测指标", "预警上限", "预警下限"]
    STATUS_ORDER = ["草稿", "待确认", "已确认", "已撤回"]
    ACTION_RULES = {"配置阈值": "已确认", "提交确认": "待确认", "撤回记录": "已撤回"}
    NEGATIVE_ACTIONS = ["撤回记录"]

    ADJUSTABLE_FIELDS = ["监测指标", "预警上限", "预警下限", "接收人员", "负责人", "生效版本", "备注说明"]

    def adjust_threshold(
        self, threshold_id: int, values: dict[str, Any], operator: str | None = None
    ) -> tuple[dict[str, Any] | None, str]:
        """调整阈值配置并追加版本历史；告警快照保持不变。"""
        with store.edit(self.MODULE):
            rows = store.rows(self.MODULE)
            row = next((r for r in rows if r["id"] == threshold_id), None)
            if row is None:
                return None, f"阈值配置 {threshold_id} 不存在"
            before = {field: row.get(field, "") for field in ("监测指标", "预警上限", "预警下限", "生效版本")}
            changed: dict[str, Any] = {}
            for field in self.ADJUSTABLE_FIELDS:
                if field in values and values.get(field) is not None:
                    text = str(values.get(field)).strip()
                    if text and text != str(row.get(field, "")):
                        row[field] = text
                        changed[field] = text
            if not changed:
                return row, "阈值内容没有变化，未生成调整记录"
            history = row.setdefault("阈值调整历史", [])
            history.append({
                "调整时间": now_str(),
                "调整人": operator or str(values.get("负责人") or row.get("负责人") or "王河长"),
                "调整前": before,
                "调整后": {field: row.get(field, "") for field in ("监测指标", "预警上限", "预警下限", "生效版本")},
                "调整说明": str(values.get("调整说明") or "").strip(),
            })
            row["status"] = "已确认"
            row["pending"] = False
            return row, (
                f"阈值已调整：{row.get('监测指标')} 预警区间 "
                f"{row.get('预警下限')} ~ {row.get('预警上限')}（版本 {row.get('生效版本')}）；"
                f"历史调整已留痕，已办告警仍按当时阈值快照对照"
            )
