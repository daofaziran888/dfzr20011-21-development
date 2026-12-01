"""样瓶复测领取单业务测试：

覆盖任务场景的完整链路：
- 领取单/告警种子按原登记编号 + 河段绑定 07、08 两瓶；
- 同点位不同日期采样不会被追溯为该瓶复测；
- 两个有效复采请求先后到达（低读数先、较高读数迟到后），均在时限且合规；
- 同一瓶只能采纳一份正式复测并生成正式回执，另一份保留为待复查材料；
- 凭领取单办理 07 告警复核，结论可回查；08 无复测不能随 07 办结；
- 阈值事后调整不改变告警快照；
- 离线批量接口可按顺序路由复测请求。
"""
from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def reset_store(suffix: str):
    db_path = tempfile.mktemp(suffix=f"_{suffix}.sqlite3")
    Path(db_path).unlink(missing_ok=True)
    os.environ["WORKBENCH_DB"] = db_path
    import app.store as sm
    sm.store.path = Path(db_path)
    sm.store.__init__()
    return sm.store, Path(db_path)


class TestRetestPickupScenario(unittest.TestCase):
    """完整复刻 07/08 场景的服务层链路。"""

    @classmethod
    def setUpClass(cls):
        cls.store, cls.db_file = reset_store("retest")
        from app.services.retest_pickup import RetestPickupService
        from app.services.warning import WarningService
        from app.services.offline_sync import OfflineSyncService
        cls.retest = RetestPickupService()
        cls.warning = WarningService()
        cls.sync = OfflineSyncService()

    @classmethod
    def tearDownClass(cls):
        cls.db_file.unlink(missing_ok=True)

    def test_01_seed_pickups_and_alerts_for_07_08(self):
        """领取单与告警按 07/08 原登记编号齐备，初始均无复测候选。"""
        pickups = self.store.rows("retest_pickup")
        self.assertEqual(len(pickups), 2)
        by_reg = {p["原登记编号"]: p for p in pickups}
        self.assertIn("WATE-20261128-07", by_reg)
        self.assertIn("WATE-20261128-08", by_reg)
        p07 = by_reg["WATE-20261128-07"]
        self.assertEqual(p07["河段"], "淠河中段")
        self.assertEqual(p07["样瓶编号"], "YP-07")
        self.assertEqual(p07["status"], "待现场复采")
        self.assertEqual(p07["复测时限"], "2026-12-01 18:00:00")
        alerts = {a["原登记编号"]: a for a in self.store.rows("water_alert")}
        self.assertEqual(alerts["WATE-20261128-07"]["status"], "待复核")
        self.assertEqual(alerts["WATE-20261128-08"]["status"], "待复核")
        # 告警携带触发时刻阈值快照
        self.assertEqual(alerts["WATE-20261128-07"]["阈值下限"], "5.0mg/L")
        self.assertEqual(self.store.rows("retest_candidate"), [])
        self.assertEqual(self.store.rows("retest_receipt"), [])

    def test_02_trace_strict_by_registration_and_section(self):
        """按原登记编号+河段追溯；同点位不同日期的 09 号样只作对照。"""
        trace07 = self.retest.trace("WATE-20261128-07", "淠河中段")
        self.assertTrue(trace07["found"])
        self.assertEqual(trace07["retest_status"], "待复测")
        regs = [s["登记编号"] for s in trace07["same_point_other_date_samples"]]
        self.assertIn("WATE-20261201-09", regs)
        # 干扰样的日期/编号都不同，绝不能出现在候选或本瓶关联里
        self.assertEqual(trace07["candidates"], [])
        trace08 = self.retest.trace("WATE-20261128-08", "淠河中段")
        self.assertEqual(trace08["retest_status"], "待复测")
        self.assertEqual([p["样瓶编号"] for p in trace08["pickups"]], ["YP-08"])
        # 河段不匹配时不会把另一河段的单混进来（本场景两单同河段，验证参数被接受且严格）
        wrong = self.retest.trace("WATE-20261128-07", "淮河入河口")
        self.assertEqual(wrong["pickups"], [])

    def test_03_two_valid_requests_arrive_in_order(self):
        """07 的两份有效候选先后到达：低读数（离线监测员）先，较高读数（补采同事）后。"""
        c1, m1 = self.retest.submit_retest_request(1, {
            "复测读数": "4.35mg/L", "复测人": "李监测",
            "复测时间": "2026-11-30 09:20:00", "采样方式": "现场平行双样",
            "符合采样要求": True,
            "来源说明": "离线监测员现场复采低读数，联网后第1个到达",
        })
        self.assertIsNotNone(c1, m1)
        self.assertEqual(c1["到达序号"], 1)
        self.assertEqual(c1["原登记编号"], "WATE-20261128-07")
        self.assertEqual(c1["status"], "待采纳")

        c2, m2 = self.retest.submit_retest_request(1, {
            "复测读数": "5.72mg/L", "复测人": "张巡护",
            "复测时间": "2026-11-30 16:05:00", "符合采样要求": "是",
            "来源说明": "补采同事较高读数迟到回传，时限内且合规",
        })
        self.assertIsNotNone(c2, m2)
        self.assertEqual(c2["到达序号"], 2)

        wf = self.retest.get_workflow(1)
        self.assertEqual([c["id"] for c in wf["candidates"]], [c1["id"], c2["id"]])
        pickup = wf["pickup"]
        self.assertEqual(pickup["status"], "复测回传中")
        self.assertEqual(pickup["候选数"], 2)
        # 候选顺序即到达顺序，低读数在前
        self.assertLess(wf["candidates"][0]["复测值"], wf["candidates"][1]["复测值"])

    def test_04_reject_overdue_and_noncompliant(self):
        """超时限或不符合采样要求的结果不能成为候选。"""
        bad_overdue, msg = self.retest.submit_retest_request(1, {
            "复测读数": "9.9mg/L", "复测人": "陌生人", "复测时间": "2026-12-02 09:00:00",
        })
        self.assertIsNone(bad_overdue)
        self.assertIn("时限", msg)
        bad_comply, msg2 = self.retest.submit_retest_request(1, {
            "复测读数": "3.0mg/L", "复测人": "陌生人",
            "复测时间": "2026-11-30 10:00:00", "符合采样要求": False,
        })
        self.assertIsNone(bad_comply)
        self.assertIn("采样要求", msg2)

    def test_05_adopt_low_reading_issues_receipt_and_retains_other(self):
        """采纳第一份低读数 -> 唯一正式回执；第二份高读数保留为待复查材料；不能再采纳。"""
        candidates = self.store.rows("retest_candidate")
        low = next(c for c in candidates if c["复测值"] == 4.35)
        high = next(c for c in candidates if c["复测值"] == 5.72)

        result, msg = self.retest.adopt_candidate(1, low["id"], "王河长")
        self.assertIsNotNone(result, msg)
        receipt = result["receipt"]
        self.assertTrue(receipt["回执编号"].startswith("RCPT-"))
        self.assertEqual(receipt["采纳读数"], "4.35mg/L")
        self.assertEqual(receipt["复测人"], "李监测")

        low_now = self.store.find("retest_candidate", low["id"])
        high_now = self.store.find("retest_candidate", high["id"])
        self.assertEqual(low_now["status"], "已采纳")
        self.assertEqual(low_now["正式回执编号"], receipt["回执编号"])
        self.assertEqual(high_now["status"], "待复查材料")

        pickup = self.store.find("retest_pickup", 1)
        self.assertEqual(pickup["status"], "已办结")
        self.assertEqual(pickup["正式回执编号"], receipt["回执编号"])
        self.assertEqual(pickup["采纳复测人"] if "采纳复测人" in pickup else pickup["复测人"], "李监测")

        # 同一瓶不能把第二份报成正式复测
        result2, msg2 = self.retest.adopt_candidate(1, high["id"], "王河长")
        self.assertIsNone(result2)
        self.assertIn("第二份正式复测", msg2)
        # 办结后连新候选也不能再报送
        extra, msg3 = self.retest.submit_retest_request(1, {
            "复测读数": "6.1mg/L", "复测人": "再来一人", "复测时间": "2026-12-01 12:00:00",
        })
        self.assertIsNone(extra)
        self.assertIn("不能再报送", msg3)
        # 回执可按编号回查
        receipts = self.store.rows("retest_receipt")
        self.assertEqual(len(receipts), 1)
        self.assertEqual(receipts[0]["id"], receipt["id"])

    def test_06_review_07_alarm_keeps_pending_recheck(self):
        """办理 07 告警复核：采纳低读数仍低于快照下限 -> 仍待复查，档案可回查。"""
        alert, msg = self.retest.review_alert(1, "仍待复查", reviewer="王河长",
                                              remark="低读数 4.35 仍低于 5.0 快照下限")
        self.assertIsNotNone(alert, msg)
        self.assertEqual(alert["status"], "待复查")
        self.assertEqual(alert["复核结论"], "仍待复查")
        self.assertEqual(alert["采纳读数"], "4.35mg/L")
        self.assertEqual(alert["复测人"], "李监测")
        self.assertTrue(alert["正式回执编号"].startswith("RCPT-"))
        self.assertEqual(alert["复核人"], "王河长")
        # 最初低值读数与阈值快照原样保留
        self.assertEqual(alert["原始读数"], "4.12mg/L")
        self.assertEqual(alert["阈值版本"], "v1.0")
        self.assertEqual(alert["阈值下限"], "5.0mg/L")
        # 不能重复办理
        again, msg_again = self.retest.review_alert(1, "可以结束")
        self.assertIsNone(again)
        self.assertIn("已办理复核", msg_again)

    def test_07_08_cannot_complete_without_retest(self):
        """08 没有复测：复核被拒，08 的领取单与告警保持原状，仍可去现场。"""
        alert8, msg = self.retest.review_alert(2, "可以结束", reviewer="王河长")
        self.assertIsNone(alert8)
        self.assertIn("尚未回传任何复测读数", msg)
        pickup8 = self.store.find("retest_pickup", 2)
        alert8_row = self.store.find("water_alert", 2)
        self.assertEqual(pickup8["status"], "待现场复采")
        self.assertEqual(pickup8["候选数"], 0)
        self.assertEqual(alert8_row["status"], "待复核")
        self.assertEqual(alert8_row["复核结论"], "")

    def test_08_adjust_threshold_keeps_alarm_snapshot(self):
        """事后调整阈值到 v1.1，07 告警仍对照 v1.0 快照与最初低值/复测人。"""
        row, msg = self.warning.adjust_threshold(1, {
            "预警下限": "4.2mg/L", "生效版本": "v1.1", "负责人": "王河长",
            "调整说明": "复核后调整溶解氧下限",
        })
        self.assertIsNotNone(row, msg)
        self.assertEqual(row["预警下限"], "4.2mg/L")
        self.assertEqual(row["生效版本"], "v1.1")
        self.assertEqual(len(row["阈值调整历史"]), 1)
        history = row["阈值调整历史"][0]
        self.assertEqual(history["调整前"]["预警下限"], "5.0mg/L")
        self.assertEqual(history["调整后"]["预警下限"], "4.2mg/L")

        alert7 = self.store.find("water_alert", 1)
        self.assertEqual(alert7["阈值版本"], "v1.0")
        self.assertEqual(alert7["阈值下限"], "5.0mg/L")
        self.assertEqual(alert7["原始读数"], "4.12mg/L")
        self.assertEqual(alert7["复测人"], "李监测")
        self.assertEqual(alert7["复核结论"], "仍待复查")

        trace07 = self.retest.trace("WATE-20261128-07", "淠河中段")
        self.assertEqual(trace07["retest_status"], "已采纳办结")
        self.assertEqual(trace07["candidates"][1]["status"], "待复查材料")


class TestRetestAlternativeAdoption(unittest.TestCase):
    """另一路径：复核时直接选定较高读数并判可以结束，低读数转为待复查材料。"""

    @classmethod
    def setUpClass(cls):
        cls.store, cls.db_file = reset_store("retest_alt")
        from app.services.retest_pickup import RetestPickupService
        cls.retest = RetestPickupService()

    @classmethod
    def tearDownClass(cls):
        cls.db_file.unlink(missing_ok=True)

    def test_alternative_candidate_can_be_adopted_at_review(self):
        c_low, _ = self.retest.submit_retest_request(1, {
            "复测读数": "4.35mg/L", "复测人": "李监测", "复测时间": "2026-11-30 09:20:00",
        })
        c_high, _ = self.retest.submit_retest_request(1, {
            "复测读数": "5.72mg/L", "复测人": "张巡护", "复测时间": "2026-11-30 16:05:00",
        })
        # 复核时直接采纳第二份（较高、回到区间内）并结束告警
        alert, msg = self.retest.review_alert(
            1, "可以结束", candidate_id=c_high["id"], reviewer="王河长",
        )
        self.assertIsNotNone(alert, msg)
        self.assertEqual(alert["status"], "已结束")
        self.assertEqual(alert["采纳读数"], "5.72mg/L")
        self.assertEqual(alert["复测人"], "张巡护")
        self.assertTrue(alert["正式回执编号"])
        low = self.store.find("retest_candidate", c_low["id"])
        high = self.store.find("retest_candidate", c_high["id"])
        self.assertEqual(high["status"], "已采纳")
        self.assertEqual(low["status"], "待复查材料")
        # 复核内联采纳后，领取单头也必须立即办结（不能停留在回传中）
        pickup1 = self.store.find("retest_pickup", 1)
        self.assertEqual(pickup1["status"], "已办结")
        self.assertEqual(pickup1["采纳候选id"], c_high["id"])
        self.assertEqual(pickup1["正式回执编号"], high["正式回执编号"])
        # 建议结论：5.72 在 5.0~12.0 内
        wf = self.retest.get_workflow(1)
        self.assertEqual(wf["suggested_conclusion"], "可以结束")


class TestOfflineBatchRetestRouting(unittest.TestCase):
    """离线批量回传中两个复测请求按顺序到达，并与普通模块数据混发。"""

    @classmethod
    def setUpClass(cls):
        cls.store, cls.db_file = reset_store("retest_batch")
        from app.services.offline_sync import OfflineSyncService
        cls.sync = OfflineSyncService()

    @classmethod
    def tearDownClass(cls):
        cls.db_file.unlink(missing_ok=True)

    def test_batch_routes_retest_requests_in_order(self):
        batch = [
            {"_module": "retest_pickup", "_kind": "retest", "pickup_id": 1,
             "复测读数": "4.35mg/L", "复测人": "李监测", "复测时间": "2026-11-30 09:20:00",
             "来源说明": "离线低读数"},
            {"_module": "retest_pickup", "_kind": "retest", "pickup_id": 1,
             "复测读数": "5.72mg/L", "复测人": "张巡护", "复测时间": "2026-11-30 16:05:00",
             "来源说明": "迟到高读数"},
            {"_module": "weather", "观测时间": "2026-12-01", "气温": "11°C",
             "风速": "2级", "降雨量": "0mm", "登记编号": "WEAT-RT",
             "负责人": "测试", "生效版本": "v1.0", "备注说明": "混发普通数据"},
        ]
        result = self.sync.receive_offline_batch(batch)
        self.assertEqual(result["received"], 3)
        self.assertEqual(result["failed"], 0, result["errors"])
        self.assertEqual(result["synced"], 3)
        candidates = self.store.rows("retest_candidate")
        self.assertEqual([c["到达序号"] for c in candidates], [1, 2])
        self.assertEqual([c["复测人"] for c in candidates], ["李监测", "张巡护"])
        pickup = self.store.find("retest_pickup", 1)
        self.assertEqual(pickup["status"], "复测回传中")
        # 普通气象数据也落库
        self.assertTrue(any(w.get("登记编号") == "WEAT-RT" for w in self.store.rows("weather")))
        # 同步日志记录了复测候选份数
        logs = self.store.rows("offline_sync")
        self.assertTrue(any("复测候选2份" in (log.get("备注说明") or "") for log in logs))

    def test_batch_retest_missing_pickup_reported_failed(self):
        result = self.sync.receive_offline_batch([
            {"_module": "retest_pickup", "_kind": "retest",
             "复测读数": "1.0", "复测人": "X", "复测时间": "2026-12-01 08:00:00"},
        ])
        self.assertEqual(result["failed"], 1)
        self.assertGreater(len(result["errors"]), 0)


if __name__ == "__main__":
    unittest.main()
