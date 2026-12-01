"""离线同步领域服务：真实实现离线队列，处理断网回传数据。"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any

from app.services.base import BaseModuleService
from app.store import store


class OfflineSyncService(BaseModuleService):
    MODULE = "offline_sync"
    ENTITY = "同步队列"
    OPERATION_TERM = "触发同步"
    ACTION_HOLD = None
    LIST_FIELDS = ["同步类型", "数据条数", "创建时间", "完成时间", "登记编号", "负责人", "生效版本", "备注说明"]
    REQUIRED_FIELDS = ["同步类型", "数据条数", "创建时间"]
    STATUS_ORDER = ["草稿", "待确认", "已确认", "已撤回"]
    ACTION_RULES = {"触发同步": "已确认", "提交确认": "待确认", "撤回记录": "已撤回"}
    NEGATIVE_ACTIONS = ["撤回记录"]

    def receive_offline_batch(self, batch_data: list[dict[str, Any]]) -> dict[str, Any]:
        """接收离线批量数据：按模块分类暂存，逐条写入目标模块。

        复测请求（_kind == "retest"）不走通用登记，而是按数组顺序逐条交给
        样瓶复测领取单领域服务，保证恢复联网时多个复采请求按先后抵达并编号。
        """
        now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
        results = {"received": len(batch_data), "synced": 0, "failed": 0, "errors": []}

        retest_items: list[dict[str, Any]] = []
        generic_items: list[dict[str, Any]] = []
        for item in batch_data:
            kind = str(item.get("_kind") or item.get("_type") or "")
            if kind == "retest" and item.get("_module") == "retest_pickup":
                retest_items.append(item)
            else:
                generic_items.append(item)

        # 复测请求：严格按批次内顺序逐条受理（对应两个复采请求先后抵达）
        if retest_items:
            from app.services.retest_pickup import RetestPickupService

            retest_svc = RetestPickupService()
            for index, item in enumerate(retest_items, start=1):
                pickup_id = item.get("pickup_id") or item.get("_pickup_id") or item.get("领取单id")
                payload = {
                    key: value
                    for key, value in item.items()
                    if not key.startswith("_") and key not in ("pickup_id", "领取单id")
                }
                try:
                    if pickup_id in (None, ""):
                        results["failed"] += 1
                        results["errors"].append(f"第{index}个复测请求缺少领取单编号 pickup_id")
                        continue
                    candidate, message = retest_svc.submit_retest_request(int(pickup_id), payload)
                    if candidate is not None:
                        results["synced"] += 1
                        results.setdefault("retest_candidates", []).append(
                            {"id": candidate["id"], "候选编号": candidate["候选编号"],
                             "到达序号": candidate["到达序号"], "message": message}
                        )
                    else:
                        results["failed"] += 1
                        results["errors"].append(f"复测请求受理失败：{message}")
                except Exception as e:  # noqa: BLE001 - 批量回传需要逐条隔离
                    results["failed"] += 1
                    results["errors"].append(f"第{index}个复测请求写入异常：{str(e)}")

        batch_data = generic_items

        # 按模块分组，跳过无效项
        by_module: dict[str, list[dict[str, Any]]] = {}
        for item in batch_data:
            module_name = item.get("_module", "")
            if not module_name:
                results["failed"] += 1
                results["errors"].append(f"缺少 _module 字段")
                continue
            if module_name not in store.module_names():
                results["failed"] += 1
                results["errors"].append(f"未知模块 {module_name}")
                continue
            by_module.setdefault(module_name, []).append(item)

        # 逐模块写入（每个模块一个独立事务）
        cross_links = []  # [(module_name, entry_id, route_id)]
        for module_name, items in by_module.items():
            try:
                with store.edit(module_name):
                    rows = store.rows(module_name)
                    for item in items:
                        values = {k: v for k, v in item.items() if not k.startswith("_")}
                        new_id = max((int(r.get("id", 0)) for r in rows), default=0) + 1
                        entry = {"id": new_id, "status": "草稿", "pending": True, "abnormal": False}
                        entry.update(values)
                        for field in ["登记编号", "负责人", "生效版本", "备注说明"]:
                            if field not in entry:
                                entry[field] = f"离线同步-{new_id}"
                        rows.append(entry)
                        results["synced"] += 1
                        route_id = item.get("_route_id")
                        if route_id:
                            cross_links.append((module_name, new_id, route_id))
            except Exception as e:
                results["failed"] += len(items)
                results["errors"].append(f"写入 {module_name} 失败：{str(e)}")

        # 跨模块关联（在事务外进行）
        for module_name, entry_id, route_id in cross_links:
            try:
                if module_name == "water_sample":
                    store.link_sample_to_route(entry_id, route_id)
                elif module_name == "species":
                    store.link_species_to_route(entry_id, route_id)
            except Exception as e:
                results["errors"].append(f"关联失败 {module_name}:{entry_id}->{route_id}: {str(e)}")

        # 记录同步日志
        with store.edit(self.MODULE):
            sync_rows = store.rows(self.MODULE)
            sync_id = max((int(r.get("id", 0)) for r in sync_rows), default=0) + 1
            sync_record = {
                "id": sync_id,
                "status": "已确认",
                "pending": False,
                "abnormal": results["failed"] > 0,
                "同步类型": "批量回传",
                "数据条数": str(results["received"]),
                "创建时间": now,
                "完成时间": now,
                "登记编号": f"OFFL-{sync_id:04d}",
                "负责人": "离线客户端",
                "生效版本": "v1.0",
                "备注说明": (
                    f"同步成功{results['synced']}条，失败{results['failed']}条"
                    + (f"，其中复测候选{len(results.get('retest_candidates', []))}份（按到达顺序编号）"
                       if results.get("retest_candidates") else "")
                ),
            }
            sync_rows.append(sync_record)
            results["sync_id"] = sync_id

        return results

    def get_pending_syncs(self) -> list[dict[str, Any]]:
        """获取等待同步的队列。"""
        rows = store.rows(self.MODULE)
        return [r for r in rows if r.get("status") in ("草稿", "待确认")]

    def get_latest_syncs(self, limit: int = 10) -> list[dict[str, Any]]:
        """获取最近的同步记录。"""
        rows = store.rows(self.MODULE)
        confirmed = [r for r in rows if r.get("status") == "已确认"]
        return sorted(confirmed, key=lambda r: r.get("创建时间", ""), reverse=True)[:limit]