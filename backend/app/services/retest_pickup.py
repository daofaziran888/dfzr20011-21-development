"""样瓶复测领取单领域服务。

核心业务规则（对应移动端复测领取场景）：
1. 领取单按「瓶」签发，每张单严格绑定原采样登记编号 + 河段 + 样瓶编号，
   复测候选只能挂到这张单对应的原瓶上；同点位不同日期的采样永远不会自动计为复测。
2. 同一瓶可以先后到达多份有效复测候选（离线监测员低读数、补采同事迟到的较高读数），
   每份都校验时限与采样合规；候选按到达序号排序。
3. 同一瓶只能采纳一份正式复测：采纳即生成正式回执，其余有效候选转为「待复查材料」；
   已办结的领取单不能再报送/采纳第二份正式复测，手机据此判断手上的领取单是否还能用。
4. 告警复核必须凭领取单和已采纳（或本次选定）的候选办理，结论为「仍待复查」或「可以结束」；
   没有复测读数的瓶（如 08）无法办理复核，不会随 07 一起完成。
5. 告警记录保存告警时刻的阈值快照，之后调整阈值不影响历史告警对照。
"""
from __future__ import annotations

import json
import re
from datetime import datetime
from typing import Any

from app.services.base import BaseModuleService
from app.store import store


def now_str() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def parse_dt(value: Any) -> datetime | None:
    """宽松解析采样/时限/时间字符串，支持日期、空格与 T 分隔。"""
    if value is None:
        return None
    if isinstance(value, datetime):
        return value
    text = str(value).strip()
    if not text:
        return None
    text = text.replace("T", " ")
    # 去掉时区尾巴与多余毫秒以外的内容
    text = re.sub(r"[+-]\d{2}:?\d{2}$", "", text).strip()
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d"):
        try:
            return datetime.strptime(text, fmt)
        except ValueError:
            continue
    return None


def parse_number(value: Any) -> float | None:
    """从 '4.35mg/L'、'5.0'、'12' 这类读数文本中提取第一个数值。"""
    if value is None:
        return None
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return float(value)
    match = re.search(r"-?\d+(?:\.\d+)?", str(value))
    return float(match.group(0)) if match else None


def conclusion_from_value(value: float | None, lower: Any, upper: Any) -> str | None:
    """按阈值快照判断读数落在区间内还是超出，给出复核结论建议。"""
    if value is None:
        return None
    low = parse_number(lower)
    high = parse_number(upper)
    if low is not None and value < low:
        return "仍待复查"
    if high is not None and value > high:
        return "仍待复查"
    if low is not None or high is not None:
        return "可以结束"
    return None


CONCLUSION_ALIASES = {
    "仍待复查": "仍待复查",
    "待复查": "仍待复查",
    "保持待复查": "仍待复查",
    "继续复查": "仍待复查",
    "不能结束": "仍待复查",
    "可以结束": "可以结束",
    "结束": "可以结束",
    "已结束": "可以结束",
    "关闭": "可以结束",
    "办结": "可以结束",
}


def normalize_conclusion(value: Any) -> str | None:
    if value is None:
        return None
    return CONCLUSION_ALIASES.get(str(value).strip())


def is_truthy_flag(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    if value is None:
        return True  # 接口未显式给出时按通过处理；显式 false 才拦截
    return str(value).strip().lower() not in ("false", "0", "否", "不通过", "不符合", "no")


class RetestPickupService(BaseModuleService):
    MODULE = "retest_pickup"
    ENTITY = "样瓶复测领取单"
    OPERATION_TERM = "签发领取单"
    LIST_FIELDS = [
        "登记编号", "河段", "采样断面", "样瓶编号", "原登记编号", "原采样日期",
        "原指标", "原始读数", "阈值编号", "阈值版本", "阈值下限", "阈值上限",
        "触发告警编号", "领取人", "签发人", "签发时间", "复测时限",
        "候选数", "采纳候选编号", "采纳读数", "复测人", "正式回执编号", "状态", "负责人", "生效版本", "备注说明",
    ]
    REQUIRED_FIELDS = ["河段", "样瓶编号", "原登记编号"]
    STATUS_ORDER = ["待现场复采", "复测回传中", "已办结", "已失效"]
    ACTION_RULES = {"作废领取单": "已失效"}
    NEGATIVE_ACTIONS = ["作废领取单"]

    # ── 通用动作加一道办结保护 ──────────────────────────────
    def _run_action(self, entry_id: int, action: str) -> tuple[dict[str, Any] | None, str]:
        entry = store.find(self.MODULE, entry_id)
        if entry is None:
            return None, f"{self.ENTITY} {entry_id} 不存在或已归档"
        if action == "作废领取单" and entry.get("status") == "已办结":
            return None, f"领取单 {entry.get('登记编号')} 已采纳正式复测并签发回执，不能作废"
        return super()._run_action(entry_id, action)

    # ── 查询：单张领取单的完整工作流 ─────────────────────────
    def get_workflow(self, pickup_id: int) -> dict[str, Any] | None:
        pickup = store.find(self.MODULE, pickup_id)
        if pickup is None:
            return None
        candidates = [
            c for c in store.rows("retest_candidate")
            if c.get("pickup_id") == pickup_id or c.get("原登记编号") == pickup.get("原登记编号")
        ]
        candidates.sort(key=lambda c: (int(c.get("到达序号", 0) or 0), int(c.get("id", 0))))
        receipt_nos = {c.get("正式回执编号") for c in candidates if c.get("正式回执编号")}
        receipts = [
            r for r in store.rows("retest_receipt")
            if r.get("pickup_id") == pickup_id
            or r.get("原登记编号") == pickup.get("原登记编号")
            or r.get("回执编号") in receipt_nos
        ]
        alert = next(
            (a for a in store.rows("water_alert")
             if a.get("领取单id") == pickup_id or a.get("关联领取单编号") == pickup.get("登记编号")),
            None,
        )
        original = store.find("water_sample", pickup.get("原采样id")) if pickup.get("原采样id") else None
        if original is None:
            original = next(
                (s for s in store.rows("water_sample") if s.get("登记编号") == pickup.get("原登记编号")),
                None,
            )
        same_point_other: list[dict[str, Any]] = []
        if original is not None:
            same_point_other = [
                s for s in store.rows("water_sample")
                if s.get("采样点") == original.get("采样点")
                and s.get("登记编号") != original.get("登记编号")
            ]
        adopted = next((c for c in candidates if c.get("status") == "已采纳"), None)
        threshold_src = alert or pickup
        suggestion = conclusion_from_value(
            adopted.get("复测值") if adopted else None,
            threshold_src.get("阈值下限"),
            threshold_src.get("阈值上限"),
        ) if adopted else None
        return {
            "pickup": pickup,
            "original_sample": original,
            "candidates": candidates,
            "receipts": receipts,
            "alert": alert,
            "same_point_other_samples": same_point_other,
            "suggested_conclusion": suggestion,
        }

    # ── 追溯：严格按原登记编号 + 河段 ────────────────────────
    def trace(self, registration: str, section: str | None = None) -> dict[str, Any]:
        reg = str(registration or "").strip()
        if not reg:
            return {"found": False, "message": "缺少原登记编号"}
        sec = str(section or "").strip()
        samples = store.rows("water_sample")
        original = next((s for s in samples if str(s.get("登记编号", "")).strip() == reg), None)
        pickups = [
            p for p in store.rows(self.MODULE)
            if str(p.get("原登记编号", "")).strip() == reg
        ]
        if sec:
            # 原登记编号与河段是 AND 条件：显式给出河段时严格收窄，不回退到同编号其他河段
            pickups = [p for p in pickups if sec in str(p.get("河段", ""))]
        candidates = [
            c for c in store.rows("retest_candidate")
            if str(c.get("原登记编号", "")).strip() == reg
            and (not sec or sec in str(c.get("河段", "")))
        ]
        candidates.sort(key=lambda c: (int(c.get("到达序号", 0) or 0), int(c.get("id", 0))))
        alerts = [
            a for a in store.rows("water_alert")
            if str(a.get("原登记编号", "")).strip() == reg
            and (not sec or sec in str(a.get("河段", "")))
        ]
        receipts = [
            r for r in store.rows("retest_receipt")
            if str(r.get("原登记编号", "")).strip() == reg
            and (not sec or sec in str(r.get("河段", "")))
        ]
        same_point_other: list[dict[str, Any]] = []
        if original is not None:
            same_point_other = [
                s for s in samples
                if s.get("采样点") == original.get("采样点") and s.get("登记编号") != reg
            ]
        if any(c.get("status") == "已采纳" for c in candidates):
            status = "已采纳办结"
        elif candidates:
            status = "回传待采纳"
        elif pickups:
            status = "待复测"
        else:
            status = "无领取单"
        return {
            "found": bool(original is not None or pickups),
            "registration": reg,
            "section": str(section or "").strip(),
            "retest_status": status,
            "original_sample": original,
            "pickups": pickups,
            "candidates": candidates,
            "alerts": alerts,
            "receipts": receipts,
            # 同点位但不同日期/不同登记编号的采样：只作对照，绝不算本瓶复测
            "same_point_other_date_samples": same_point_other,
        }

    # ── 复采请求到达：登记一份复测候选 ───────────────────────
    def submit_retest_request(
        self, pickup_id: int, payload: dict[str, Any]
    ) -> tuple[dict[str, Any] | None, str]:
        with store.edit(self.MODULE) as db:
            pickups = store.rows(self.MODULE)
            pickup = next((p for p in pickups if p["id"] == pickup_id), None)
            if pickup is None:
                return None, f"样瓶复测领取单 {pickup_id} 不存在"
            if pickup.get("status") == "已办结":
                return None, (
                    f"领取单 {pickup.get('登记编号')} 已采纳正式复测并签发回执 "
                    f"{pickup.get('正式回执编号')}，同一瓶不能再报送第二份正式复测"
                )
            if pickup.get("status") == "已失效":
                return None, f"领取单 {pickup.get('登记编号')} 已作废，不能再登记复测"

            reading_raw = payload.get("复测读数") or payload.get("reading") or payload.get("读数")
            value = payload.get("复测值", payload.get("value"))
            value_num = parse_number(value) if value is not None else parse_number(reading_raw)
            person = str(payload.get("复测人") or payload.get("采样人") or "").strip()
            sampled_raw = payload.get("复测时间") or payload.get("采样时间")
            sampled_dt = parse_dt(sampled_raw) or datetime.now()
            sampled_at = sampled_dt.strftime("%Y-%m-%d %H:%M:%S")

            if value_num is None:
                return None, "复测读数缺少可解析的数值（例如 4.35mg/L）"
            if not person:
                return None, "缺少复测人，无法登记复采结果"
            if not is_truthy_flag(payload.get("符合采样要求", payload.get("采样要求符合", True))):
                return None, "该复采不符合采样要求，不能作为有效复测候选"

            deadline = parse_dt(pickup.get("复测时限"))
            if deadline is not None and sampled_dt > deadline:
                return None, f"复测时间 {sampled_at} 超出领取单时限 {pickup.get('复测时限')}，该结果不予受理"
            original_date = parse_dt(pickup.get("原采样日期"))
            if original_date is not None and sampled_dt < original_date:
                return None, "复测时间早于原采样日期，数据关系不成立"

            candidates = store.read(db, "retest_candidate")
            request_key = payload.get("request_key") or payload.get("client_request_id")
            if request_key and any(c.get("request_key") == request_key for c in candidates):
                existed = next(c for c in candidates if c.get("request_key") == request_key)
                return existed, f"该复采请求已到达（候选 {existed.get('候选编号')}），请勿重复提交"

            cid = max((int(c.get("id", 0)) for c in candidates), default=0) + 1
            bottle_reg = pickup.get("原登记编号")
            seq = max(
                (int(c.get("到达序号", 0) or 0) for c in candidates if c.get("原登记编号") == bottle_reg),
                default=0,
            ) + 1
            arrived = now_str()
            unit_match = re.search(r"[a-zA-Z%μ°/·]+$", str(reading_raw or "").strip())
            unit = unit_match.group(0) if unit_match else ""
            reading_text = str(reading_raw).strip() if reading_raw is not None else (
                f"{value_num:g}{unit}" if unit else f"{value_num:g}"
            )
            method = str(payload.get("采样方式") or "现场复采").strip()
            source = str(payload.get("来源说明") or payload.get("来源") or "现场复采回传").strip()
            candidate = {
                "id": cid,
                "status": "待采纳",
                "pending": True,
                "abnormal": False,
                "候选编号": f"RCAND-{cid:04d}",
                "登记编号": f"RETEST-{cid:04d}",
                "request_key": request_key or "",
                "pickup_id": pickup["id"],
                "领取单编号": pickup.get("登记编号", ""),
                "河段": pickup.get("河段", ""),
                "采样断面": pickup.get("采样断面", ""),
                "样瓶编号": pickup.get("样瓶编号", ""),
                # 原登记编号以领取单为准，客户端无法改写关联，杜绝同点异瓶误关联
                "原登记编号": bottle_reg,
                "指标": str(payload.get("指标") or pickup.get("原指标") or "溶解氧").strip(),
                "复测读数": reading_text,
                "复测值": value_num,
                "单位": unit,
                "复测人": person,
                "复测时间": sampled_at,
                "采样方式": method,
                "符合采样要求": True,
                "采样要求核验": str(payload.get("采样要求核验") or "通过"),
                "时限核验": "时限内" if (deadline is None or sampled_dt <= deadline) else "超时限",
                "来源说明": source,
                "到达序号": seq,
                "到达时间": arrived,
                "server_received_at": datetime.now().isoformat(timespec="microseconds"),
                "正式回执编号": "",
                "采纳人": "",
                "采纳时间": "",
                "负责人": person,
                "生效版本": "v1.0",
                "备注说明": f"第{seq}个到达的复测候选；{source}",
            }
            candidates.append(candidate)
            db.execute(
                "UPDATE modules SET records=? WHERE name=?",
                (json.dumps(candidates, ensure_ascii=False), "retest_candidate"),
            )
            store.link_ref("retest_pickup", pickup["id"], "retest_candidate", cid, "has_candidate")
            store.link_ref(
                "retest_candidate", cid, "water_sample", pickup.get("原采样id") or 0, "retest_of_original"
            ) if pickup.get("原采样id") else None

            bottle_count = sum(1 for c in candidates if c.get("原登记编号") == bottle_reg)
            pickup["status"] = "复测回传中"
            pickup["pending"] = True
            pickup["候选数"] = bottle_count
            pickup["最新候选编号"] = candidate["候选编号"]
            pickup["最新到达时间"] = arrived
            return candidate, (
                f"复采请求已先后到达：{pickup.get('样瓶编号')} 第{seq}个候选 "
                f"{candidate['候选编号']}（{candidate['复测读数']}，{person}），等待采纳"
            )

    # ── 采纳：唯一正式复测 + 正式回执 + 其余候选转待复查材料 ──
    def _apply_adoption(
        self,
        db,
        pickup: dict[str, Any],
        pickup_rows: list[dict[str, Any]],
        candidates: list[dict[str, Any]],
        receipts: list[dict[str, Any]],
        candidate: dict[str, Any],
        operator: str,
    ) -> tuple[dict[str, Any] | None, str]:
        bottle_reg = pickup.get("原登记编号")
        bottle_candidates = [c for c in candidates if c.get("原登记编号") == bottle_reg]
        adopted = next((c for c in bottle_candidates if c.get("status") == "已采纳"), None)
        if adopted is not None and adopted["id"] != candidate["id"]:
            return None, (
                f"同一瓶已采纳候选 {adopted.get('候选编号')}（{adopted.get('复测读数')}）"
                f"并签发正式回执 {adopted.get('正式回执编号')}，不能确认第二份正式复测"
            )
        existing_receipt = next(
            (r for r in receipts if r.get("回执编号") == candidate.get("正式回执编号")), None
        )
        if candidate.get("status") == "已采纳" and existing_receipt is not None:
            return {"candidate": candidate, "receipt": existing_receipt, "pickup": pickup}, "already"

        rid = max((int(r.get("id", 0)) for r in receipts), default=0) + 1
        now = now_str()
        receipt_no = f"RCPT-{rid:04d}"
        receipt = {
            "id": rid,
            "status": "已签发",
            "pending": False,
            "abnormal": False,
            "回执编号": receipt_no,
            "登记编号": receipt_no,
            "候选id": candidate["id"],
            "候选编号": candidate.get("候选编号", ""),
            "pickup_id": pickup["id"],
            "领取单编号": pickup.get("登记编号", ""),
            "河段": pickup.get("河段", ""),
            "采样断面": pickup.get("采样断面", ""),
            "样瓶编号": pickup.get("样瓶编号", ""),
            "原登记编号": bottle_reg,
            "指标": candidate.get("指标", ""),
            "采纳读数": candidate.get("复测读数", ""),
            "采纳复测值": candidate.get("复测值"),
            "复测人": candidate.get("复测人", ""),
            "复测时间": candidate.get("复测时间", ""),
            "采样方式": candidate.get("采样方式", ""),
            "采样要求核验": candidate.get("采样要求核验", "通过"),
            "时限核验": candidate.get("时限核验", "时限内"),
            "签发人": operator or "王河长",
            "签发时间": now,
            "负责人": operator or "王河长",
            "生效版本": "v1.0",
            "备注说明": f"采纳候选 {candidate.get('候选编号')} 作为 {pickup.get('样瓶编号')} 瓶的唯一正式复测结果",
        }
        receipts.append(receipt)

        candidate["status"] = "已采纳"
        candidate["pending"] = False
        candidate["abnormal"] = False
        candidate["正式回执编号"] = receipt_no
        candidate["采纳人"] = operator or "王河长"
        candidate["采纳时间"] = now

        for other in bottle_candidates:
            if other["id"] != candidate["id"] and other.get("status") == "待采纳":
                other["status"] = "待复查材料"
                other["pending"] = True
                other["保留说明"] = "同一瓶的另一份有效候选，保留为待复查材料，不生成第二份正式回执"

        pickup.update({
            "status": "已办结",
            "pending": False,
            "abnormal": False,
            "采纳候选id": candidate["id"],
            "采纳候选编号": candidate.get("候选编号", ""),
            "采纳读数": candidate.get("复测读数", ""),
            "采纳复测值": candidate.get("复测值"),
            "复测人": candidate.get("复测人", ""),
            "正式回执编号": receipt_no,
            "办结人": operator or "王河长",
            "办结时间": now,
            "可用状态": "已使用",
        })

        db.execute(
            "UPDATE modules SET records=? WHERE name=?",
            (json.dumps(candidates, ensure_ascii=False), "retest_candidate"),
        )
        db.execute(
            "UPDATE modules SET records=? WHERE name=?",
            (json.dumps(receipts, ensure_ascii=False), "retest_receipt"),
        )
        # 领取单头必须用包含 pickup 变更的同一份列表落库；
        # 在外层事务是 water_alert 时，store.rows 会重新读库拿到旧 JSON，不能用它。
        if not any(p is pickup or p.get("id") == pickup["id"] for p in pickup_rows):
            pickup_rows.append(pickup)
        db.execute(
            "UPDATE modules SET records=? WHERE name=?",
            (json.dumps(pickup_rows, ensure_ascii=False), self.MODULE),
        )
        store.link_ref("retest_candidate", candidate["id"], "retest_receipt", rid, "official_receipt")
        store.link_ref("retest_pickup", pickup["id"], "retest_receipt", rid, "official_receipt")
        return {"candidate": candidate, "receipt": receipt, "pickup": pickup}, "adopted"

    def adopt_candidate(
        self, pickup_id: int, candidate_id: int, operator: str = "王河长"
    ) -> tuple[dict[str, Any] | None, str]:
        with store.edit(self.MODULE) as db:
            pickups = store.rows(self.MODULE)
            pickup = next((p for p in pickups if p["id"] == pickup_id), None)
            if pickup is None:
                return None, f"样瓶复测领取单 {pickup_id} 不存在"
            candidates = store.read(db, "retest_candidate")
            receipts = store.read(db, "retest_receipt")
            candidate = next((c for c in candidates if c["id"] == candidate_id), None)
            if candidate is None or candidate.get("pickup_id") != pickup_id:
                return None, f"复测候选 {candidate_id} 不属于领取单 {pickup.get('登记编号')}"
            result, state = self._apply_adoption(
                db, pickup, pickups, candidates, receipts, candidate, operator
            )
            if result is None:
                return None, state
            if state == "already":
                return result, (
                    f"候选 {candidate.get('候选编号')} 已是正式复测，回执 {candidate.get('正式回执编号')}"
                )
            return result, (
                f"已采纳 {candidate.get('候选编号')}（{candidate.get('复测读数')}，{candidate.get('复测人')}）"
                f"为 {pickup.get('样瓶编号')} 瓶唯一正式复测，正式回执 {result['receipt']['回执编号']}；"
                f"其余有效候选已保留为待复查材料"
            )

    # ── 告警复核：用领取单办理，结论落库且 08 不会被连带办结 ──
    def review_alert(
        self,
        alert_id: int,
        conclusion: Any,
        candidate_id: int | str | None = None,
        reviewer: str = "王河长",
        remark: str = "",
    ) -> tuple[dict[str, Any] | None, str]:
        conclusion_norm = normalize_conclusion(conclusion)
        if conclusion_norm is None:
            return None, "复核结论必须明确选择「仍待复查」或「可以结束」"
        with store.edit("water_alert") as db:
            alerts = store.rows("water_alert")
            alert = next((a for a in alerts if int(a["id"]) == int(alert_id)), None)
            if alert is None:
                return None, f"水质告警 {alert_id} 不存在"
            if alert.get("status") in ("待复查", "已结束"):
                return None, (
                    f"告警 {alert.get('告警编号')} 已办理复核（结论：{alert.get('复核结论')}），"
                    f"不能重复办理；可在复核档案中回查采纳读数与正式回执"
                )

            pickups = store.read(db, self.MODULE)
            pickup = next((p for p in pickups if p.get("id") == alert.get("领取单id")), None)
            if pickup is None:
                pickup = next(
                    (p for p in pickups if p.get("登记编号") == alert.get("关联领取单编号")), None
                )
            if pickup is None:
                return None, f"告警 {alert.get('告警编号')} 未关联样瓶复测领取单，不能办理复核"

            candidates = store.read(db, "retest_candidate")
            receipts = store.read(db, "retest_receipt")
            bottle_candidates = [
                c for c in candidates
                if c.get("pickup_id") == pickup["id"]
                or c.get("原登记编号") == pickup.get("原登记编号")
            ]
            adopted = next((c for c in bottle_candidates if c.get("status") == "已采纳"), None)
            receipt: dict[str, Any] | None = None

            if adopted is not None:
                if candidate_id not in (None, "") and int(candidate_id) != int(adopted["id"]):
                    return None, (
                        f"该瓶已采纳 {adopted.get('候选编号')}（{adopted.get('复测读数')}）"
                        f"并签发回执 {adopted.get('正式回执编号')}，复核只能沿用该正式结果"
                    )
                receipt = next(
                    (r for r in receipts if r.get("回执编号") == adopted.get("正式回执编号")), None
                )
            else:
                if candidate_id in (None, ""):
                    if not bottle_candidates:
                        return None, (
                            f"领取单 {pickup.get('登记编号')}（{pickup.get('样瓶编号')}）"
                            f"尚未回传任何复测读数，不能办理 {alert.get('告警编号')} 复核；"
                            f"该瓶仍需监测员到现场复采"
                        )
                    return None, "请在复核时选择本次实际采用的复测候选"
                chosen = next((c for c in bottle_candidates if c["id"] == int(candidate_id)), None)
                if chosen is None:
                    return None, "所选复测候选不属于该领取单对应的原瓶"
                if chosen.get("status") == "待复查材料":
                    return None, "该候选已保留为待复查材料，不能再作为本次正式复测采纳"
                result, state = self._apply_adoption(
                    db, pickup, pickups, candidates, receipts, chosen, reviewer or "王河长"
                )
                if result is None:
                    return None, state
                adopted = chosen
                receipt = result["receipt"]

            suggestion = conclusion_from_value(
                adopted.get("复测值"), alert.get("阈值下限"), alert.get("阈值上限")
            )
            reviewed_at = now_str()
            alert.update({
                "status": "待复查" if conclusion_norm == "仍待复查" else "已结束",
                "pending": conclusion_norm == "仍待复查",
                "abnormal": conclusion_norm == "仍待复查",
                "复核结论": conclusion_norm,
                "复核状态": conclusion_norm,
                "采纳候选id": adopted["id"],
                "采纳候选编号": adopted.get("候选编号", ""),
                "采纳读数": adopted.get("复测读数", ""),
                "采纳复测值": adopted.get("复测值"),
                "复测人": adopted.get("复测人", ""),
                "复测时间": adopted.get("复测时间", ""),
                "正式回执编号": (receipt or {}).get("回执编号") or adopted.get("正式回执编号", ""),
                "复核人": reviewer or "王河长",
                "复核时间": reviewed_at,
                "复核备注": remark or "",
                "系统建议结论": suggestion or "",
            })
            store.link_ref("water_alert", alert["id"], "retest_pickup", pickup["id"], "review_via_pickup")
            store.link_ref("water_alert", alert["id"], "retest_candidate", adopted["id"], "adopted_result")
            if receipt is not None:
                store.link_ref("water_alert", alert["id"], "retest_receipt", receipt["id"], "review_receipt")

            message = (
                f"告警 {alert.get('告警编号')} 已凭领取单 {pickup.get('登记编号')} 办理复核："
                f"本次结论「{conclusion_norm}」；实际采纳 {adopted.get('复测读数')}"
                f"（复测人 {adopted.get('复测人')}，{adopted.get('复测时间')}），"
                f"关联正式回执 {alert['正式回执编号']}"
            )
            return alert, message


class RetestCandidateService(BaseModuleService):
    """复测候选读数的通用查询/登记服务；业务受理走 RetestPickupService。"""

    MODULE = "retest_candidate"
    ENTITY = "复测候选读数"
    OPERATION_TERM = "登记复测候选"
    LIST_FIELDS = [
        "候选编号", "登记编号", "pickup_id", "领取单编号", "河段", "采样断面",
        "样瓶编号", "原登记编号", "指标", "复测读数", "复测值", "复测人",
        "复测时间", "采样方式", "采样要求核验", "时限核验", "来源说明",
        "到达序号", "到达时间", "状态", "正式回执编号", "采纳人", "采纳时间",
        "保留说明", "负责人", "生效版本", "备注说明",
    ]
    REQUIRED_FIELDS = ["原登记编号", "复测读数", "复测人"]
    STATUS_ORDER = ["待采纳", "已采纳", "待复查材料"]
    ACTION_RULES: dict[str, str] = {}


class RetestReceiptService(BaseModuleService):
    """复测正式回执：采纳唯一正式复测时签发，可按回执编号/原登记编号回查。"""

    MODULE = "retest_receipt"
    ENTITY = "复测正式回执"
    OPERATION_TERM = "签发回执"
    LIST_FIELDS = [
        "回执编号", "登记编号", "候选id", "候选编号", "pickup_id", "领取单编号",
        "河段", "采样断面", "样瓶编号", "原登记编号", "指标", "采纳读数",
        "采纳复测值", "复测人", "复测时间", "采样方式", "采样要求核验", "时限核验",
        "签发人", "签发时间", "状态", "负责人", "生效版本", "备注说明",
    ]
    REQUIRED_FIELDS = ["回执编号", "原登记编号", "采纳读数", "复测人"]
    STATUS_ORDER = ["已签发"]
    ACTION_RULES: dict[str, str] = {}
