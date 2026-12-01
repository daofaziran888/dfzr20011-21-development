"""样瓶复测领取单与告警复核的专用接口。

路径均为多段路径，避免与通用 /api/{module}/{entry_id} 动态路由冲突：
- GET  /api/retest_pickup/{id}/workflow            领取单完整工作流聚合
- POST /api/retest_pickup/{id}/retest-requests    一份复采请求到达（复测候选）
- POST /api/retest_pickup/{id}/candidates/{cid}/adopt  采纳唯一正式复测并签发回执
- GET  /api/cross/retest/trace                    按原登记编号+河段追溯复测状态
- POST /api/water_alert/{id}/review               凭领取单办理告警复核
- POST /api/warning/{id}/adjust                  调整阈值（留历史，不动告警快照）
"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException, Query

from app.schemas import ActionResult
from app.services.retest_pickup import RetestPickupService
from app.services.warning import WarningService

router = APIRouter(prefix="/api", tags=["样瓶复测与告警复核"])

retest_service = RetestPickupService()
warning_service = WarningService()


@router.get("/retest_pickup/{pickup_id}/workflow")
def pickup_workflow(pickup_id: int) -> dict[str, Any]:
    """领取单详情：原瓶采样、全部候选、回执、关联告警与同点异日期对照采样。"""
    workflow = retest_service.get_workflow(pickup_id)
    if workflow is None:
        raise HTTPException(status_code=404, detail=f"样瓶复测领取单 {pickup_id} 不存在")
    return workflow


@router.post("/retest_pickup/{pickup_id}/retest-requests", response_model=ActionResult)
def submit_retest_request(pickup_id: int, payload: dict[str, Any]) -> ActionResult:
    """接收一份复采请求（手机恢复联网后两个请求按调用先后抵达）。"""
    candidate, message = retest_service.submit_retest_request(pickup_id, payload or {})
    return ActionResult(ok=candidate is not None, message=message, entry=candidate)


@router.post(
    "/retest_pickup/{pickup_id}/candidates/{candidate_id}/adopt",
    response_model=ActionResult,
)
def adopt_retest_candidate(
    pickup_id: int, candidate_id: int, payload: dict[str, Any] | None = None
) -> ActionResult:
    """采纳某一候选为该瓶唯一正式复测，生成正式回执；重复采纳第二份会被拒绝。"""
    body = payload or {}
    operator = str(body.get("采纳人") or body.get("复核人") or body.get("operator") or "王河长")
    result, message = retest_service.adopt_candidate(pickup_id, candidate_id, operator)
    if result is None:
        return ActionResult(ok=False, message=message)
    return ActionResult(ok=True, message=message, entry=result.get("candidate"))


@router.get("/cross/retest/trace")
def retest_trace(
    原登记编号: str = Query(..., description="原采样记录登记编号，如 WATE-20261128-07"),
    河段: str | None = Query(default=None, description="河段，如 淠河中段"),
) -> dict[str, Any]:
    """按原登记编号和河段严格追到复测状态；同点位不同日期采样仅作对照。"""
    return retest_service.trace(原登记编号, 河段)


@router.post("/water_alert/{alert_id}/review", response_model=ActionResult)
def review_water_alert(alert_id: int, payload: dict[str, Any]) -> ActionResult:
    """使用样瓶复测领取单办理告警复核：选定/沿用采纳结果并记录结论。"""
    body = payload or {}
    alert, message = retest_service.review_alert(
        alert_id=alert_id,
        conclusion=body.get("conclusion", body.get("复核结论", "")),
        candidate_id=body.get("candidate_id", body.get("采纳候选id")),
        reviewer=str(body.get("reviewer") or body.get("复核人") or "王河长"),
        remark=str(body.get("remark") or body.get("复核备注") or ""),
    )
    return ActionResult(ok=alert is not None, message=message, entry=alert)


@router.post("/warning/{threshold_id}/adjust", response_model=ActionResult)
def adjust_warning_threshold(threshold_id: int, payload: dict[str, Any]) -> ActionResult:
    """调整预警阈值并保留调整历史；历史告警的阈值快照不受影响。"""
    row, message = warning_service.adjust_threshold(threshold_id, payload or {})
    return ActionResult(ok=row is not None, message=message, entry=row)
