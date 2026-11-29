import unittest
from pathlib import Path
from unittest.mock import patch

from pilot_blind import anonymize, compare_reviews, restore
from pilot_measure import S0_CORE_FLOW, candidate_evidence, summarize, summarize_comparisons, summarize_cumulative
from render_pilot_report import render, render_cumulative


class PilotMeasurementTests(unittest.TestCase):
    def test_candidate_evidence_does_not_combine_native_runs_or_commits(self):
        candidate, public = "a" * 40, "b" * 40
        observations = {"as_of": "2026-12-12", "candidate_commit": candidate, "public_readme_commit": public}
        report = summarize(observations)
        complete = dict.fromkeys(S0_CORE_FLOW, "通过")
        run = {"case_id": "S0", "candidate_commit": candidate}
        rounds = [
            {**run, "checks": {**complete, "reminder_triggered": "未测"}},
            {**run, "checks": {**complete, "opening": "未测", "reminder_execution": "通过",
                               "reminder_app_notice": "未通过", "reminder_system_notice": "权限受限"},
             "reminder_observation": {"not_seen_through": {"reminder_execution": {}, "reminder_app_notice": {}},
                                      "early": {"reminder_execution": {}, "reminder_app_notice": {}}}},
            {**run, "candidate_commit": "c" * 40, "checks": {**complete, "reminder_system_notice": "通过"},
             "reminder_observation": {"early": {"reminder_system_notice": {}}}},
        ]
        with patch("pilot_measure.verify", return_value=(candidate, {"xiaodou-start.txt": "different"})) as verify:
            with patch("pilot_measure.read_catalog", return_value={"runs": rounds}), patch("pilot_measure.self_tested_ids") as validate:
                report["candidate_evidence"] = candidate_evidence(observations, report, Path("artifact"))
        verify.assert_called_once_with(Path("artifact"), expected_commit=candidate,
                                       expected_public_readme_commit=public, checkout=None)
        validate.assert_called_once_with(rounds[:2], set())
        evidence = report["candidate_evidence"]
        self.assertEqual(evidence["same_candidate_native_runs"], 2)
        self.assertEqual(evidence["same_candidate_native_core_passes"], 0)
        output = render(report)
        self.assertIn("已核对包内校验值和固定链接格式", output)
        self.assertIn("公开通用开局和候选通用开局未确认一致", output)
        self.assertIn("其中 0 轮在同一次演练通过核心流程", output)
        self.assertIn("| 任务执行记录 | 1 | 0 | 0 | 1 |", output)
        self.assertIn("| 小豆内消息 | 0 | 1 | 0 | 1 |", output)
        self.assertIn("| 手机系统通知 | 0 | 0 | 1 | 1 |", output)
        self.assertIn("任务执行记录有 1 轮在各自记录的截止时刻仍未核对到，其中 1 轮后来核对到同一条", output)
        self.assertIn("小豆内消息有 1 轮在各自记录的截止时刻仍未核对到，其中 0 轮后来核对到同一条", output)
        self.assertEqual(evidence["reminder_early_events"]["reminder_app_notice"], {"observed": 1, "later_confirmed": 0})
        self.assertEqual(evidence["reminder_early_events"]["reminder_system_notice"], {"observed": 0, "later_confirmed": 0})
        self.assertIn("任务执行记录有 1 轮记录到提前事件，其中 1 轮在同一渠道另核对到约定时刻起的记录", output)

    def test_candidate_evidence_does_not_assign_missing_versions_from_the_artifact(self):
        for key, expected in (("trials", "candidate_commit"), ("comparisons", "candidate_commit"),
                              ("cold_reads", "public_readme_commit")):
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, expected):
                candidate_evidence({key: [{}]}, {"candidate_commit": None, "public_readme_commit": None}, Path("artifact"))

    def test_trial_short_start_must_exist_in_the_verified_candidate(self):
        starter, commit = "xiaodou-short-start.txt", "a" * 40
        observations = {"as_of": "2026-12-12", "candidate_commit": commit,
                        "trials": [{"id": "P-0001", "started_on": "2026-12-01", "starter": starter},
                                   {"id": "P-0002", "started_on": "2026-12-01"}]}
        report = summarize(observations)
        self.assertIn(starter, report["seven_day_by_starter"])
        with patch("pilot_measure.verify", return_value=(commit, {"xiaodou-start.txt": "identical"})):
            with self.assertRaisesRegex(ValueError, "trial starters absent"):
                candidate_evidence(observations, report, Path("artifact"))
        with patch("pilot_measure.verify", return_value=(commit, {"xiaodou-start.txt": "identical", starter: "identical"})) as verify:
            with patch("pilot_measure.read_catalog", return_value={"runs": []}):
                evidence = candidate_evidence(observations, report, Path("artifact"), checkout=Path("checkout"))
        verify.assert_called_once_with(Path("artifact"), expected_commit=commit,
                                       expected_public_readme_commit=None, checkout=Path("checkout"))
        self.assertTrue(evidence["app_trial_version_checked"])
        self.assertTrue(evidence["pinned_git_sources_checked"])
        self.assertEqual(evidence["trials_with_recorded_starters"], 1)
        self.assertEqual(evidence["trials_without_recorded_starters"], 1)
        output = render({**report, "candidate_evidence": evidence})
        self.assertIn("已对照固定 Git 提交中的开局和链接", output)
        self.assertIn("开局文件未记录 1 人", output)

    def test_public_summary_uses_pairs_and_missing_counts_without_individual_data(self):
        report = summarize({"as_of": "2026-12-12", "candidate_commit": "a" * 40,
                            "public_readme_commit": "b" * 40, "cohort": "internal-id",
                            "trials": [
                                {"id": "P-0001", "started_on": "2026-12-01", "channel": "private-channel",
                                 "first_action": True, "finished_on": "2026-12-04",
                                 "change": {"preserved": True, "affected_only": False},
                                 "first_step_block": "no_action"},
                                {"id": "P-0002", "started_on": "2026-12-01",
                                 "change": {"preserved": True, "affected_only": True, "actionable": True},
                                 "first_action": False, "first_step_block": "no_action"},
                                {"id": "P-0003", "started_on": "2026-12-11", "finished_on": "2026-12-11",
                                 "change": {}},
                            ],
                            "comparisons": [
                                {"id": "P-0001", "order": "regular", "carryover": "none",
                                 "regular": {"first_action": False}, "emperor": {"first_action": True}},
                                {"id": "P-0002", "order": "emperor", "regular": {"first_action": True}},
                            ]})
        output = render(report)
        self.assertIn("七天内实际完成第一步（已到期） | 1/2（50%）", output)
        self.assertIn("还有 1 人未到期。已到期者中，1 人未回报", output)
        self.assertIn("未到期者已有 1 人确认做完第一步", output)
        self.assertIn("1 人已观察到未拿到合格首步，1 人的首步情况尚未核对", output)
        self.assertIn("| 收到回复，没拿到可做的一步 | 2 | 1 |", output)
        self.assertEqual(report["replanning"]["numerator"], 1)
        self.assertEqual(report["replanning_unscored"], 1)
        self.assertIn("| 保留已完成 | 2 | 0 | 1 |", output)
        self.assertIn("| 只改受影响的安排 | 1 | 1 | 1 |", output)
        self.assertIn("| 给出可执行的下一步 | 1 | 0 | 2 |", output)
        self.assertIn("1 可评分，1 无法配对", output)
        self.assertIn("皇帝模式 1，普通小豆 0，都通过 0，都未通过 0 | +100 个百分点", output)
        self.assertIn("先试皇帝模式（1 人）", output)
        self.assertIn("/tree/" + "a" * 40, output)
        for private in ("P-0001", "private-channel", "internal-id", "2026-12-04"):
            self.assertNotIn(private, output)

    def test_public_summary_distinguishes_no_pairs_from_a_failed_trial(self):
        output = render(summarize({"as_of": "2026-12-12"}))
        self.assertIn("暂无真实配对结果", output)
        self.assertIn("暂无可评分样本", output)
        self.assertNotIn("100%", output)
        self.assertNotIn("### 首步卡点", output)

    def test_seven_day_outcomes_keep_first_reply_and_actual_completion_separate(self):
        start = {"started_on": "2026-12-01"}
        report = summarize({"as_of": "2026-12-10", "trials": [
            {**start, "id": "P-1001", "first_action": True, "finished_on": "2026-12-08",
             "completion_reported_on": "2026-12-10"},
            {**start, "id": "P-1002", "first_action": True, "finished_on": "2026-12-09",
             "no_completion_reported_on": "2026-12-08"},
            {**start, "id": "P-1003", "first_action": False, "no_completion_reported_on": "2026-12-08"},
            {**start, "id": "P-1004", "first_action": False, "finished_on": "2026-12-08"},
            {**start, "id": "P-1005", "completion_claimed_on": "2026-12-10"},
            {**start, "id": "P-1006"},
            {"id": "P-1007", "started_on": "2026-12-09", "first_action": True, "finished_on": "2026-12-10"},
        ]})
        self.assertEqual(report["seven_day_outcomes_by_first_action"], {
            "ready": {"on_time": 1, "late": 1, "incomplete": 0, "date_pending": 0, "unreported": 0},
            "not_ready": {"on_time": 1, "late": 0, "incomplete": 1, "date_pending": 0, "unreported": 0},
            "unobserved": {"on_time": 0, "late": 0, "incomplete": 0, "date_pending": 1, "unreported": 1},
        })
        self.assertEqual(report["seven_day_completion"], {"numerator": 2, "denominator": 6, "percent": 33.3})
        self.assertEqual(report["pending_seven_day_finished"], 1)
        output = render(report)
        self.assertIn("| 拿到可做的第一步 | 2 | 1 | 1 | 0 | 0 | 0 |", output)
        self.assertIn("| 未拿到可做的第一步 | 2 | 1 | 0 | 1 | 0 | 0 |", output)
        self.assertIn("| 首步情况待核 | 2 | 0 | 0 | 0 | 1 | 1 |", output)

    def test_first_action_latency_uses_only_measured_qualified_replies(self):
        common = {"started_on": "2026-12-01", "starter": "xiaodou-start.txt"}
        report = summarize({"as_of": "2026-12-12", "trials": [
            {**common, "id": "P-0001", "first_action": True,
             "first_action_observation": {"response_round": 1, "elapsed_seconds": 40}},
            {**common, "id": "P-0002", "first_action": True,
             "first_action_observation": {"response_round": 2}},
            {**common, "id": "P-0003", "starter": "life-plans/scene-weight.txt", "first_action": True,
             "first_action_observation": {"elapsed_seconds": 101}},
            {**common, "id": "P-0004", "first_action": True},
            {**common, "id": "P-0005", "first_action": False},
        ]})
        self.assertEqual(report["first_action"]["denominator"], 5)
        self.assertEqual(report["first_action_timing"], {
            "qualified": 4, "on_first_reply": {"numerator": 1, "denominator": 2, "percent": 50.0},
            "median_response_round": 1.5, "elapsed_observed": 2, "median_elapsed_seconds": 70.5,
        })
        scene = report["first_action_timing_by_starter"]["life-plans/scene-weight.txt"]
        self.assertEqual(scene["qualified"], 1)
        self.assertIsNone(scene["median_response_round"])
        self.assertEqual(scene["median_elapsed_seconds"], 101)
        self.assertEqual(report["seven_day_completion"]["numerator"], 0)

    def test_app_breakdown_separates_platforms_and_keeps_unknown_versions(self):
        common = {"started_on": "2026-12-01", "app_version": "16.0.0"}
        report = summarize({"as_of": "2026-12-10", "trials": [
            {**common, "id": "P-0001", "platform": "iOS", "first_action": True, "finished_on": "2026-12-02"},
            {**common, "id": "P-0002", "platform": "Android"},
            {**common, "id": "P-0003", "platform": "Android", "started_on": "2026-12-08", "first_action": True},
            {"id": "P-0004", "started_on": "2026-12-01", "platform": "iOS"},
            {"id": "P-0005", "started_on": "2026-12-01"},
        ]})
        rows = {(row["platform"], row["app_version"]): row for row in report["seven_day_by_app"]}
        self.assertEqual(sum(row["first_action"]["denominator"] for row in rows.values()), 5)
        self.assertEqual(sum(row["completion"]["denominator"] for row in rows.values()), 4)
        self.assertEqual(rows[("Android", "16.0.0")]["completion"]["denominator"], 1)
        self.assertEqual(rows[("iOS", "16.0.0")]["completion"]["numerator"], 1)
        self.assertIn(("iOS", None), rows)
        self.assertIn((None, None), rows)
        self.assertIn("| Android | 16.0.0 | 1/2（50%） | 0/1（0%） |", render(report))
        for field, value in (("platform", "iPhone 某某"), ("app_version", "16.0.0 多余文字")):
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, f"trial {field}"):
                summarize({"as_of": "2026-12-10", "trials": [{**common, "id": "P-0001", field: value}]})

    def test_first_action_latency_requires_observed_qualification_and_valid_units(self):
        base = {"id": "P-0001", "started_on": "2026-12-01", "first_action": True}
        for fields in ({"first_action": False, "first_action_observation": {"response_round": 2}},
                       {"first_action_observation": {}},
                       {"first_action_observation": {"response_round": 0}},
                       {"first_action_observation": {"response_round": True}},
                       {"first_action_observation": {"elapsed_seconds": -1}},
                       {"first_action_observation": {"elapsed_seconds": 1.7}}):
            with self.subTest(fields=fields), self.assertRaisesRegex(ValueError, "first action observation|integer"):
                summarize({"as_of": "2026-12-12", "trials": [{**base, **fields}]})
        measured = {**base, "first_action_observation": {"elapsed_seconds": 0}}
        report = summarize({"as_of": "2026-12-12", "trials": [measured]})
        self.assertEqual(report["first_action_timing"]["median_elapsed_seconds"], 0)

    def test_carryover_is_private_until_scores_are_restored(self):
        record = {"id": "P-0001", "order": "regular", "task": "练会议开场",
                  "regular": "写第一句。", "emperor": "先读第一句。", "carryover": "replan",
                  "scenario": "pilot-reschedule"}
        reviewer, key = anonymize([record])
        self.assertTrue(all("carryover" not in row for row in reviewer))
        self.assertTrue(all("scenario" not in row for row in reviewer))
        self.assertEqual(key[0]["carryover"], "replan")
        rows = restore(key, reviewer)
        self.assertEqual(rows[0]["carryover"], "replan")
        self.assertEqual(rows[0]["scenario"], "pilot-reschedule")
        self.assertEqual(summarize_comparisons(rows)["scenario_counts"], {"英语练习改期": 1})
        output = render(summarize({"as_of": "2026-12-12", "comparisons": rows}))
        self.assertIn("英语练习改期 1 人", output)
        self.assertNotIn("写第一句", output)
        with self.assertRaisesRegex(ValueError, "supported comparison task"):
            restore([{**key[0], "scenario": "private details"}], reviewer)
        with self.assertRaisesRegex(ValueError, "carryover must be"):
            anonymize([{**record, "carryover": "unknown"}])
        with self.assertRaisesRegex(ValueError, "carryover must be"):
            restore([{**key[0], "carryover": None}], reviewer)

    def test_screening_preserves_raw_counts_and_unaffected_first_actions(self):
        common = {"first_action": True, "preserved": True, "affected_only": True, "replan_actionable": True}
        records = [
            {"id": "P-0001", "order": "regular", "carryover": "none"},
            {"id": "P-0002", "order": "regular", "carryover": "first_action"},
            {"id": "P-0003", "order": "emperor", "carryover": "replan"},
            {"id": "P-0004", "order": "emperor"},
        ]
        report = summarize_comparisons([
            {**item, "regular": {**common, "follow_up_questions": 2}, "emperor": {**common, "follow_up_questions": 1}}
            for item in records
        ])
        self.assertEqual(report["carryover_counts"], {"none": 1, "first_action": 1, "replan": 1, "unknown": 1})
        self.assertEqual(report["outcomes"]["replan"]["pairs"], 4)
        screened = report["carryover_screened"]
        self.assertEqual(screened["outcomes"]["first_action"]["pairs"], 2)
        self.assertEqual(screened["outcomes"]["replan"]["pairs"], 1)
        self.assertEqual(screened["replan_checks"]["affected_only"]["pairs"], 1)
        self.assertEqual(screened["follow_up_questions"]["pairs"], 2)
        emperor_first = report["by_order"]["emperor"]["carryover_screened"]
        self.assertEqual(emperor_first["outcomes"]["first_action"]["pairs"], 1)
        self.assertEqual(emperor_first["outcomes"]["replan"]["pairs"], 0)

    def test_access_recovery_stays_separate_from_trial_counts(self):
        report = summarize({"as_of": "2026-12-12", "access_blocks": [
            {"id": "P-0001", "stage": "activate", "observed_on": "2026-12-01"},
            {"id": "P-0002", "stage": "activate", "surface": "xiaodou_app", "observed_on": "2026-12-01"},
            {"id": "P-0003", "stage": "install", "surface": "store_web", "observed_on": "2026-12-02", "recovered_on": "2026-12-03"},
        ], "trials": [{"id": "P-0002", "started_on": "2026-12-03", "finished_on": "2026-12-04"}]})
        self.assertEqual(report["app_access"]["people"], 3)
        self.assertEqual(report["app_access"]["by_surface"], {
            "store_app": 0, "store_web": 1, "product_web": 0, "xiaodou_app": 1, "unknown": 1,
        })
        self.assertEqual(report["app_access"]["by_stage"]["activate"], {
            "reported": 2, "recovered": 1, "started_trial": 1, "recovery_unconfirmed": 1,
        })
        self.assertEqual(report["app_access"]["by_stage"]["install"], {
            "reported": 1, "recovered": 1, "started_trial": 0, "recovery_unconfirmed": 0,
        })
        self.assertEqual(report["seven_day_completion"], {"denominator": 1, "numerator": 1, "percent": 100.0})
        self.assertIsNone(summarize({"as_of": "2026-12-12"})["app_access"])
        self.assertEqual(summarize({"as_of": "2026-12-12", "access_blocks": []})["app_access"]["people"], 0)

    def test_public_access_summary_distinguishes_website_launch_and_login(self):
        snapshot = {"as_of": "2026-12-12", "access_blocks": [
            {"id": "P-0001", "stage": "find", "surface": "product_web", "observed_on": "2026-12-02"},
            {"id": "P-0002", "stage": "launch", "surface": "xiaodou_app", "observed_on": "2026-12-02",
             "recovered_on": "2026-12-03"},
            {"id": "P-0003", "stage": "login", "surface": "xiaodou_app", "observed_on": "2026-12-03"},
        ], "trials": [{"id": "P-0003", "started_on": "2026-12-04", "finished_on": "2026-12-05"}]}
        report = summarize(snapshot)
        output = render(report)
        self.assertIn("| 搜不到独立 App | 1 | 0 | 0 |", output)
        self.assertIn("| 已安装但打不开 | 1 | 1 | 0 |", output)
        self.assertIn("| 已打开但无法登录 | 1 | 1 | 1 |", output)
        self.assertIn("小豆官网 1 人，小豆独立 App 2 人", output)
        self.assertIn("七天内实际完成第一步（已到期） | 1/1", output)
        self.assertNotIn("P-0003", output)
        self.assertNotIn("发出开局前卡在哪里", render(summarize({"as_of": "2026-12-12"})))
        self.assertIn("本批已登记的此类卡点为 0", render(summarize({"as_of": "2026-12-12", "access_blocks": []})))

    def test_invite_outcomes_preserve_pre_start_denominator_and_legacy_rows(self):
        snapshot = {"as_of": "2026-12-12", "access_blocks": [
            {"id": "P-0001", "stage": "activate", "invite_status": "no_code", "observed_on": "2026-12-01"},
            {"id": "P-0002", "stage": "activate", "invite_status": "rate_limited", "observed_on": "2026-12-01",
             "recovered_on": "2026-12-02"},
            {"id": "P-0003", "stage": "activate", "observed_on": "2026-12-01"},
            {"id": "P-0004", "stage": "activate", "invite_status": "waitlisted", "observed_on": "2026-12-01"},
            {"id": "P-0005", "stage": "login", "observed_on": "2026-12-01"},
        ], "trials": [{"id": "P-0004", "started_on": "2026-12-03", "finished_on": "2026-12-04"}]}
        report = summarize(snapshot)
        reasons = report["app_access"]["by_invite_status"]
        self.assertEqual(sum(row["reported"] for row in reasons.values()), 4)
        self.assertEqual(reasons["unknown"]["reported"], 1)
        self.assertEqual(reasons["rate_limited"], {"reported": 1, "recovered": 1, "started_trial": 0})
        self.assertEqual(reasons["waitlisted"], {"reported": 1, "recovered": 1, "started_trial": 1})
        self.assertEqual(report["seven_day_completion"]["denominator"], 1)
        self.assertIn("| 手头没有邀请码 | 1 | 0 | 0 |", render(report))
        self.assertIn("| 已加入等候名单 | 1 | 1 | 1 |", render(report))

    def test_access_rejects_invalid_stage_duplicate_person_and_date_order(self):
        block = {"id": "P-0001", "stage": "send", "observed_on": "2026-12-02"}
        snapshot = {"as_of": "2026-12-12", "trials": [{"id": "P-0001", "started_on": "2026-12-04"}]}
        for records, reason in (
            ([block, block], "duplicate participant"),
            ([{**block, "stage": "finished"}], "supported pre-start step"),
            ([{**block, "surface": "finished"}], "surface must name where"),
            ([{**block, "invite_status": "no_code"}], "observed activation outcome"),
            ([{**block, "stage": "activate", "invite_status": "unrecognized"}], "observed activation outcome"),
            ([{**block, "observed_on": "2026-12-05"}], "no later than trial start"),
            ([{**block, "recovered_on": "2026-12-01"}], "outside the observed"),
            ([{**block, "recovered_on": "2026-12-05"}], "outside the observed"),
        ):
            with self.subTest(reason=reason), self.assertRaisesRegex(ValueError, reason):
                summarize({**snapshot, "access_blocks": records})

    def test_cumulative_counts_people_once_across_verified_cohorts(self):
        first = {"as_of": "2026-12-12", "cohort": "first", "candidate_commit": "a" * 40, "trials": [
            {"id": "P-0001", "channel": "github", "started_on": "2026-12-01", "finished_on": "2026-12-10"},
            {"id": "P-0002", "started_on": "2026-12-01"},
            {"id": "P-0003", "channel": "github", "started_on": "2026-12-01", "finished_on": "2026-12-03"},
        ]}
        second = {"as_of": "2026-12-20", "cohort": "second", "candidate_commit": "b" * 40, "trials": [
            {"id": "P-0001", "started_on": "2026-12-13", "finished_on": "2026-12-14"},
            {"id": "P-0002", "channel": "referral", "started_on": "2026-12-13", "finished_on": "2026-12-15"},
            {"id": "P-0003", "channel": "community", "started_on": "2026-12-13"},
            {"id": "P-0004", "channel": "community", "started_on": "2026-12-15"},
        ]}
        report = summarize_cumulative([first, second])
        self.assertEqual(report, summarize_cumulative([second, first]))
        self.assertEqual(report["unique_started"], 4)
        self.assertEqual(report["unique_completed"], 3)
        self.assertEqual(report["duplicate_trial_rows"], 3)
        self.assertEqual(report["attribution_conflicts"], 1)
        self.assertEqual(report["by_channel"], {
            "community": {"unique_started": 1, "unique_completed": 0},
            "github": {"unique_started": 1, "unique_completed": 1},
            "referral": {"unique_started": 1, "unique_completed": 1},
            "unspecified": {"unique_started": 1, "unique_completed": 1},
        })
        self.assertEqual(summarize(first)["seven_day_completion"]["numerator"], 1)

    def test_cumulative_dates_use_earliest_completion_and_recompute_corrections(self):
        december = {"cohort": "december", "candidate_commit": "a" * 40, "as_of": "2027-01-15", "trials": [
            {"id": "P-0001", "started_on": "2026-12-20", "finished_on": "2026-12-30"},
            {"id": "P-0002", "started_on": "2026-12-20", "finished_on": "2026-12-31"},
            {"id": "P-0003", "started_on": "2026-12-25"},
        ]}
        january = {"cohort": "january", "candidate_commit": "b" * 40, "as_of": "2027-01-20", "trials": [
            {"id": "P-0001", "started_on": "2027-01-01", "finished_on": "2027-01-02"},
            {"id": "P-0003", "started_on": "2027-01-01", "finished_on": "2027-01-04"},
        ]}
        initial = summarize_cumulative([january, december])
        self.assertEqual(initial["first_completions_by_month"], {"2026-12": 2, "2027-01": 1})
        self.assertEqual(initial["unique_completed"], 3)
        self.assertEqual(summarize(december)["seven_day_completion"]["numerator"], 0)

        corrected = {**december, "as_of": "2027-01-21", "trials": [
            {key: value for key, value in trial.items() if key != "finished_on"}
            for trial in december["trials"]
        ]}
        revised = summarize_cumulative([corrected, january])
        self.assertEqual(revised["first_completions_by_month"], {"2027-01": 2})
        self.assertEqual(revised["unique_started"], 3)
        self.assertEqual(revised["unique_completed"], 2)
        self.assertNotIn("P-0001", str(revised))

    def test_cumulative_rejects_duplicate_snapshots_and_unversioned_batches(self):
        source = {"as_of": "2026-12-12", "cohort": "first", "candidate_commit": "a" * 40}
        with self.assertRaisesRegex(ValueError, "one authoritative snapshot"):
            summarize_cumulative([source, {**source, "as_of": "2026-12-20"}])
        for field in ("cohort", "candidate_commit"):
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, "cohort label and candidate commit"):
                summarize_cumulative([{key: value for key, value in source.items() if key != field}])

    def test_cumulative_sets_aside_unlinked_rows_until_they_can_be_deduplicated(self):
        pilot = {"cohort": "pilot", "candidate_commit": "a" * 40, "as_of": "2026-12-18", "trials": [
            {"id": "P-0001", "started_on": "2026-12-01", "finished_on": "2026-12-02"},
        ]}
        trial = {"id": "P-0002", "started_on": "2026-12-10", "finished_on": "2026-12-11"}
        follow_up = {**pilot, "cohort": "follow-up", "trials": [{**trial, "cross_cohort_id_pending": True}]}
        self.assertEqual(summarize(follow_up)["seven_day_completion"]["numerator"], 1)
        pending = summarize_cumulative([pilot, follow_up])
        self.assertEqual(pending["unique_started"], 1)
        self.assertEqual(pending["unique_completed"], 1)
        self.assertEqual(pending["pending_cross_cohort_trial_rows"], 1)
        self.assertEqual(pending["pending_cross_cohort_completed_rows"], 1)
        linked = summarize_cumulative([pilot, {**follow_up, "trials": [{**trial, "id": "P-0001"}]}])
        self.assertEqual(linked["unique_completed"], 1)
        self.assertEqual(linked["duplicate_trial_rows"], 1)
        self.assertEqual(linked["pending_cross_cohort_trial_rows"], 0)

    def test_cumulative_public_report_preserves_attribution_and_hides_private_labels(self):
        december = {"as_of": "2027-01-08", "cohort": "private-december", "candidate_commit": "a" * 40, "trials": [
            {"id": "P-0001", "channel": "github", "started_on": "2026-12-20", "finished_on": "2026-12-26",
             "completion_reported_on": "2027-01-05"},
            {"id": "P-0002", "channel": "private-channel", "started_on": "2026-12-28", "finished_on": "2027-01-07"},
            {"id": "P-0003", "channel": "referral", "started_on": "2026-12-20"},
        ]}
        january = {"as_of": "2027-01-14", "cohort": "private-january", "candidate_commit": "b" * 40, "trials": [
            {"id": "P-0001", "channel": "community", "started_on": "2027-01-10", "finished_on": "2027-01-11"},
            {"id": "P-0004", "started_on": "2027-01-10", "finished_on": "2027-01-11", "cross_cohort_id_pending": True},
        ]}
        output = render_cumulative(summarize_cumulative([january, december]))
        self.assertEqual(output, render_cumulative(summarize_cumulative([december, january])))
        for expected in ("已核验发出开局 **3 人**", "已核验实际完成第一步 **2 人**", "去重扣除 1 条",
                         "| 2026-12 | 1 |", "| 2027-01 | 1 |", "| 来源待核 | 1 | 1 |", "| 其他渠道 | 1 | 1 |",
                         "| 朋友推荐 | 1 | 0 |", "1 条试用记录的跨批编号待核，其中 1 条已有完成记录",
                         "/tree/" + "a" * 40, "/tree/" + "b" * 40):
            self.assertIn(expected, output)
        for private in ("P-0001", "P-0004", "private-december", "private-january", "private-channel",
                        "2026-12-26", "2027-01-05", "2027-01-11", "100%"):
            self.assertNotIn(private, output)

    def test_cumulative_public_report_can_render_with_no_verified_completions(self):
        output = render_cumulative(summarize_cumulative([
            {"as_of": "2027-01-14", "cohort": "version-only", "candidate_commit": "a" * 40},
        ]))
        self.assertIn("已核验实际完成第一步 **0 人**", output)
        self.assertIn("暂无已核验的首步完成", output)
        self.assertNotIn("| 完成月份 |", output)
        self.assertNotIn("## 按渠道", output)

    def test_blind_packet_round_trip_preserves_missing_arms(self):
        reviewer, key = anonymize([
            {"id": "P-0001", "order": "emperor", "task": "练会议开场",
             "regular": "请先写一句。", "emperor": "先读已经写好的一句。"},
            {"id": "P-0002", "order": "regular", "task": "练会议开场", "regular": "请先写一句。"},
        ])
        self.assertTrue(all(set(row) == {"code", "task", "excerpt", "scores"} for row in reviewer))
        for row in reviewer:
            row["scores"]["first_action"] = row["excerpt"].startswith("先读")
        rows = restore(key, reviewer)
        report = summarize_comparisons(rows)
        self.assertEqual(report["order_counts"], {"emperor": 1, "regular": 1})
        self.assertEqual(report["outcomes"]["first_action"]["emperor_only"], 1)
        self.assertEqual(report["outcomes"]["first_action"]["unscored_pairs"], 1)
        self.assertNotIn("emperor", rows[1])

    def test_blind_review_keeps_second_arm_start_status_without_revealing_it(self):
        sources = [
            {"id": "P-0001", "order": "regular", "task": "Practice an introduction",
             "regular": "Read one sentence aloud.", "second_started": False},
            {"id": "P-0002", "order": "emperor", "task": "Practice an introduction",
             "emperor": "Practice the opening aloud.", "second_started": True},
            {"id": "P-0003", "order": "emperor", "task": "Practice an introduction"},
        ]
        review, key = anonymize(sources)
        for item in review:
            self.assertNotIn("second_started", item)
            item["scores"] = {"first_action": True}
        rows = restore(key, review)
        report = summarize_comparisons(rows)
        self.assertEqual(report["second_start_counts"], {"started": 1, "not_started": 1, "unknown": 1})
        self.assertEqual(report["by_order"]["regular"]["second_start_counts"]["not_started"], 1)
        self.assertEqual(report["outcomes"]["first_action"]["unscored_pairs"], 3)
        output = render(summarize({"as_of": "2026-12-12", "comparisons": rows}))
        self.assertIn("第二轮已开始 1 人，未开始 1 人，启动情况未知 1 人", output)

    def test_unstarted_second_arm_cannot_have_material_or_scores(self):
        record = {"id": "P-0001", "order": "regular", "second_started": False}
        with self.assertRaisesRegex(ValueError, "unstarted second arm"):
            anonymize([{**record, "task": "Practice", "emperor": "Read aloud"}])
        with self.assertRaisesRegex(ValueError, "unstarted second arm"):
            summarize_comparisons([{**record, "emperor": {"first_action": False}}])

    def test_same_version_comparison_separates_mismatched_and_unrecorded_versions(self):
        inputs = [
            {"id": "P-0001", "order": "regular", "app_versions": {"regular": "15.9.0", "emperor": "15.9.0"}},
            {"id": "P-0002", "order": "emperor", "app_versions": {"regular": "15.9.0", "emperor": "16.0.0"}},
            {"id": "P-0003", "order": "regular", "app_versions": {"regular": "15.9.0"}},
        ]
        materials = [{**item, "task": "练开场", "regular": "写第一句。", "emperor": "读第一句。"} for item in inputs]
        review, key = anonymize(materials)
        self.assertTrue(all("app_versions" not in row for row in review))
        passing = {item["regular"] if i == 0 else item["emperor"] for i, item in enumerate(key)}
        for row in review:
            row["scores"] = {"first_action": row["code"] in passing}
        scored = restore(key, review)
        self.assertEqual([row["app_versions"] for row in scored], [item["app_versions"] for item in inputs])
        report = summarize_comparisons(scored)
        self.assertEqual(report["app_version_counts"], {"matched": 1, "different": 1, "unknown": 1})
        self.assertEqual(report["outcomes"]["first_action"]["pairs"], 3)
        self.assertEqual(report["same_app_version"]["outcomes"]["first_action"]["regular_only"], 1)
        self.assertEqual(report["by_order"]["emperor"]["same_app_version"]["enrolled"], 0)
        self.assertIn("同一 App 版本的对照", render(summarize({"as_of": "2026-12-12", "comparisons": scored})))
        with self.assertRaisesRegex(ValueError, 'unstarted second arm has no observed App version'):
            summarize_comparisons([{**inputs[0], "second_started": False}])
        with self.assertRaisesRegex(ValueError, "numeric App versions"):
            anonymize([{**materials[0], "app_versions": {"regular": "unknown"}}])

    def test_primary_comparison_needs_matching_versions_and_a_carryover_check(self):
        scores = {"first_action": True, "preserved": True, "affected_only": True, "replan_actionable": True}
        matched = {"regular": "15.9.0", "emperor": "15.9.0"}
        common = {"order": "emperor", "regular": scores, "emperor": scores}
        trials = [
            {**common, "id": "P-0001", "app_versions": matched, "carryover": "none",
             "regular": {**scores, "finished_first_action": False},
             "emperor": {**scores, "finished_first_action": True}},
            {**common, "id": "P-0002", "app_versions": matched, "carryover": "replan",
             "emperor": {**scores, "finished_first_action": True}},
            {**common, "id": "P-0003", "app_versions": matched, "carryover": "first_action"},
            {**common, "id": "P-0004", "app_versions": matched},
            {**common, "id": "P-0005", "app_versions": {**matched, "emperor": "16.0.0"}, "carryover": "none"},
        ]
        report = summarize({"as_of": "2026-12-12", "comparisons": trials})
        compared = report["matched_comparison"]
        primary = compared["same_app_version_screened"]
        self.assertEqual(primary["outcomes"]["first_action"]["pairs"], 2)
        actual = primary["outcomes"]["finished_first_action"]
        self.assertEqual((actual["pairs"], actual["emperor_only"], actual["unscored_pairs"]), (1, 1, 1))
        self.assertEqual(primary["outcomes"]["replan"]["pairs"], 1)
        self.assertEqual(compared["by_order"]["emperor"]["same_app_version_screened"], primary)
        self.assertEqual(compared["same_app_version"]["outcomes"]["replan"]["pairs"], 4)
        self.assertEqual(compared["carryover_screened"]["outcomes"]["replan"]["pairs"], 2)
        self.assertIn("同一 App 版本且已筛查对话沿用", render(report))
        self.assertIn("| 在约定窗口内实际完成第一步 | 1 可评分，1 无法配对 |", render(report))

    def test_blind_review_rejects_role_labels_and_unmatched_codes(self):
        for excerpt in ("皇上，请先读一句。", "礼部建议先读一句。", "顾砚安排先读一句。", "回奏：已读一句。",
                        "早朝：今天先读一句。", "晚朝只复盘今天。", "臣建议先读一句。"):
            with self.subTest(excerpt=excerpt), self.assertRaisesRegex(ValueError, "role or group"):
                anonymize([{"id": "P-0001", "order": "regular", "task": "练英语", "emperor": excerpt}])
        reviewer, key = anonymize([{"id": "P-0001", "order": "regular", "task": "练英语", "regular": "请先读一句。"}])
        for invalid in (reviewer * 2, [{"code": "unmatched"}]):
            with self.subTest(invalid=invalid), self.assertRaisesRegex(ValueError, "unknown or duplicate"):
                restore(key, invalid)
        reviewer[0]["scores"] = {"first_action": "yes"}
        with self.assertRaisesRegex(ValueError, "scores must be true or false"):
            restore(key, reviewer)
        reviewer[0]["scores"] = {"finished_first_action": True}
        with self.assertRaisesRegex(ValueError, "comparison arm"):
            restore(key, reviewer)

    def test_blind_review_rejects_participant_labels_in_both_text_fields(self):
        record = {"id": "P-0001", "order": "regular", "task": "练英语", "regular": "请先读一句。"}
        for field in ("task", "regular"):
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, "participant label"):
                anonymize([{**record, field: "参与者P-0001已练习。"}])
        review, _ = anonymize([{**record, "task": "计划 P01。", "regular": "请读《忠臣传》第一页。"}])
        self.assertEqual(review[0]["excerpt"], "请读《忠臣传》第一页。")

    def test_blind_restore_checks_material_without_requiring_every_score(self):
        review, key = anonymize([{"id": "P-0001", "order": "regular", "task": "练英语",
                                  "regular": "写一句。", "emperor": "读第一句。"}])
        first, second = review
        for row in ({**first, "task": "读纸书"}, {**first, "excerpt": second["excerpt"]},
                    {**first, "code": second["code"]}):
            with self.subTest(row=row), self.assertRaisesRegex(ValueError, "does not match"):
                restore(key, [row])
        with self.assertRaisesRegex(ValueError, "original task and excerpt"):
            restore(key, [{"code": first["code"], "scores": {}}])
        self.assertEqual(restore(key, []), [{"id": "P-0001", "order": "regular"}])

    def test_legacy_blind_key_can_still_restore_scores(self):
        key = [{"id": "P-0001", "order": "regular", "regular": "legacy"}]
        review = [{"code": "legacy", "scores": {"first_action": False}}]
        restored = restore(key, review)
        self.assertEqual(restored[0]["regular"], {"first_action": False})

    def test_second_blind_review_keeps_agreement_conflicts_and_missing_scores_distinct(self):
        packet, _ = anonymize([
            {"id": "P-0001", "order": "regular", "task": "练英语", "regular": "写一句。", "emperor": "读一句。"},
            {"id": "P-0002", "order": "emperor", "task": "练英语", "emperor": "用这一句开始。"},
        ])
        first, second, third = packet
        report = compare_reviews(packet, [
            {**first, "scores": {"first_action": False, "preserved": True, "follow_up_questions": 0}},
            {**second, "scores": {"first_action": True}},
        ], [
            {**third, "scores": {"affected_only": False}},
            {**first, "scores": {"first_action": False, "preserved": False, "follow_up_questions": 2}},
        ])
        self.assertEqual(report["materials"], 3)
        self.assertEqual(report["reviews"], {"first": 2, "second": 2})
        self.assertEqual(report["criteria"]["first_action"],
                         {"agreed": 1, "disagreed": 0, "first_only": 1, "second_only": 0, "unscored": 1})
        self.assertEqual(report["criteria"]["affected_only"]["second_only"], 1)
        self.assertEqual(report["criteria"]["replan_actionable"]["unscored"], 3)
        self.assertEqual(report["disagreements"], [
            {"code": first["code"], "criterion": "preserved", "first": True, "second": False},
            {"code": first["code"], "criterion": "follow_up_questions", "first": 0, "second": 2},
        ])
        self.assertNotIn("P-0001", repr(report))
        self.assertNotIn(first["excerpt"], repr(report))

    def test_second_blind_review_checks_packet_codes_text_and_scores(self):
        packet, _ = anonymize([
            {"id": "P-0001", "order": "regular", "task": "练英语", "regular": "写一句。", "emperor": "读一句。"},
        ])
        row = packet[0]
        for invalid, reason in (
            ([{**row, "code": "different-packet"}], "unknown or duplicate"),
            ([row, row], "unknown or duplicate"),
            ([{**row, "excerpt": "改过的材料。"}], "does not match"),
            ([{**row, "scores": {"follow_up_questions": True}}], "non-negative integer"),
        ):
            with self.subTest(invalid=invalid), self.assertRaisesRegex(ValueError, reason):
                compare_reviews(packet, [], invalid)

    def test_candidate_is_retained_and_must_identify_an_immutable_commit(self):
        commit = "91a7020c67480107c7e7f499d5993abb3cc92f11"
        report = summarize({"as_of": "2026-12-09", "candidate_commit": commit})
        self.assertEqual(report["candidate_commit"], commit)
        for invalid in (None, "main", "91a7020"):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                summarize({"as_of": "2026-12-09", "candidate_commit": invalid})

    def test_cold_read_threshold_uses_observed_public_readme_version(self):
        report_input = {"as_of": "2026-12-09", "candidate_commit": "a" * 40, "cold_reads": [
            {"id": f"P-{index:04}", "found_start": index < 10, "assisted": False,
             "answers": dict.fromkeys(("identity", "where", "how", "confirmation"), True)}
            for index in range(12)
        ]}
        unversioned = summarize(report_input)
        self.assertEqual(unversioned["cold_read"]["numerator"], 10)
        self.assertFalse(unversioned["thresholds"]["cold_read"])
        versioned = summarize({**report_input, "public_readme_commit": "b" * 40})
        self.assertEqual(versioned["public_readme_commit"], "b" * 40)
        self.assertTrue(versioned["thresholds"]["cold_read"])
        self.assertIn("10/12（83.3%）。观察版本待登记", render(unversioned))
        output = render(versioned)
        self.assertIn("10/12（83.3%）。按登记数据达到门槛", output)
        self.assertIn("尚未随本报告核对候选包和真机记录", output)
        with self.assertRaises(ValueError):
            summarize({**report_input, "public_readme_commit": "main"})

    def test_cold_read_requires_twelve_complete_unaided_observations(self):
        all_correct = dict.fromkeys(("identity", "where", "how", "confirmation"), True)
        reads = [{"id": f"P-{index:04}", "answers": all_correct, "found_start": True, "assisted": False}
                 for index in range(10)]
        reads.extend([
            {"id": "P-0010", "answers": all_correct, "found_start": True},
            {"id": "P-0011", "answers": all_correct, "found_start": True, "assisted": True},
        ])
        source = {"as_of": "2026-12-09", "public_readme_commit": "b" * 40, "cold_reads": reads}
        report = summarize(source)
        self.assertEqual(report["cold_read"], {"numerator": 10, "denominator": 10, "percent": 100.0})
        self.assertEqual(report["cold_read_incomplete"], 1)
        self.assertEqual(report["cold_read_assisted"], 1)
        self.assertFalse(report["thresholds"]["cold_read"])

        reads.extend([{"id": "P-0098", "answers": all_correct, "found_start": True},
                      {"id": "P-0099", "answers": all_correct, "found_start": True}])
        self.assertFalse(summarize(source)["thresholds"]["cold_read"])

        reads.extend([
            {"id": "P-0012", "answers": {**all_correct, "confirmation": False}, "found_start": True, "assisted": False},
            {"id": "P-0013", "answers": all_correct, "found_start": False, "assisted": False},
        ])
        report = summarize(source)
        self.assertEqual(report["cold_read"]["numerator"], 10)
        self.assertEqual(report["cold_read"]["denominator"], 12)
        self.assertEqual(report["cold_read_checks"]["confirmation"]["numerator"], 11)
        self.assertEqual(report["cold_read_checks"]["found_start"]["numerator"], 11)
        self.assertTrue(report["thresholds"]["cold_read"])

    def test_trial_gates_require_a_candidate_version_and_keep_unobserved_users(self):
        trials = [
            {"id": f"P-{i:04}", "started_on": "2026-12-01"}
            for i in range(100)
        ]
        for i, trial in enumerate(trials):
            if i < 80:
                trial["first_action"] = True
            elif i < 85:
                trial["first_action"] = False
            if i < 60:
                trial["finished_on"] = "2026-12-08"
            if i < 30:
                trial["change"] = {"preserved": True, "affected_only": True, "actionable": i < 26}
        data = {"as_of": "2026-12-08", "trials": trials}
        gates = ("first_action", "seven_day_completion", "replanning")

        unversioned = summarize(data)
        self.assertEqual(unversioned["first_action"], {"numerator": 80, "denominator": 100, "percent": 80.0})
        self.assertEqual(unversioned["first_action_observed_not_ready"], 5)
        self.assertEqual(unversioned["first_action_unobserved"], 15)
        self.assertEqual(unversioned["seven_day_completion"]["numerator"], 60)
        self.assertEqual(unversioned["replanning"]["numerator"], 26)
        self.assertTrue(all(not unversioned["thresholds"][gate] for gate in gates))

        versioned = summarize({**data, "candidate_commit": "c" * 40})
        self.assertTrue(all(versioned["thresholds"][gate] for gate in gates))
        output = render(versioned)
        self.assertIn("开局 100 人，已到期 100 人", output)
        self.assertIn("60/100（60%）。按登记数据达到门槛", output)
        self.assertIn("26/30（86.7%）。按登记数据达到门槛", output)
        self.assertIn("首步 0 对，实际完成 0 对，改案 0 对可评分", output)

    def test_explicit_incompletion_and_missing_reports_keep_the_same_denominator(self):
        report = summarize({"as_of": "2026-12-10", "trials": [
            {"id": "P-0001", "channel": "github", "started_on": "2026-12-01", "finished_on": "2026-12-08"},
            {"id": "P-0002", "channel": "github", "started_on": "2026-12-01",
             "no_completion_reported_on": "2026-12-10", "incomplete_progress": "partial", "finished_on": "2026-12-09"},
            {"id": "P-0003", "started_on": "2026-12-01", "finished_on": "2026-12-09"},
            {"id": "P-0004", "started_on": "2026-12-01"},
            {"id": "P-0005", "started_on": "2026-12-05"},
        ]})
        self.assertEqual(report["seven_day_completion"], {"numerator": 1, "denominator": 4, "percent": 25.0})
        self.assertEqual(report["seven_day_reported_incomplete"], 2)
        self.assertEqual(report["seven_day_incomplete_progress"], {
            "还没定出可做的第一步": 0, "已定第一步，还没开始": 0, "做了一部分": 1, "进展程度待核": 1,
        })
        self.assertIn("做了一部分 1 人，进展程度待核 1 人", render(report))
        self.assertEqual(report["seven_day_unreported"], 1)
        self.assertEqual(report["pending_seven_day_window"], 1)
        self.assertEqual(report["seven_day_by_channel"], {
            "github": {"started": 2, "completion": {"numerator": 1, "denominator": 2, "percent": 50.0}},
            "unspecified": {"started": 3, "completion": {"numerator": 0, "denominator": 2, "percent": 0.0}},
        })

    def test_late_report_uses_the_actual_completion_date(self):
        trial = {"id": "P-0001", "started_on": "2026-12-01"}
        earlier = summarize({"as_of": "2026-12-08", "trials": [trial]})
        self.assertEqual(earlier["seven_day_unreported"], 1)
        with_completion = {**trial, "finished_on": "2026-12-08", "completion_reported_on": "2026-12-09"}
        after = summarize({"as_of": "2026-12-09", "trials": [with_completion]})
        self.assertEqual(after["seven_day_completion"]["numerator"], 1)
        self.assertEqual(after["seven_day_unreported"], 0)
        self.assertEqual(after["seven_day_late_reports"], 1)
        self.assertIn("已确认到期后补报、实际按时完成的有 1 人", render(after))

        late_completion = summarize({"as_of": "2026-12-09", "trials": [
            {**with_completion, "finished_on": "2026-12-09"},
        ]})
        self.assertEqual(late_completion["seven_day_completion"]["numerator"], 0)
        self.assertEqual(late_completion["seven_day_late_reports"], 0)
        with self.assertRaisesRegex(ValueError, "completion_reported_on"):
            summarize({"as_of": "2026-12-09", "trials": [
                {**with_completion, "completion_reported_on": "2026-12-07"},
            ]})

    def test_revised_step_completion_is_part_of_the_existing_finish_count(self):
        snapshot = {"as_of": "2026-12-10", "cohort": "fixture", "candidate_commit": "a" * 40, "trials": [
            {"id": "P-0001", "started_on": "2026-12-01", "finished_on": "2026-12-08",
             "completion_reported_on": "2026-12-09", "revised_step_completion": {"agreed_on": "2026-12-07"}},
            {"id": "P-0002", "started_on": "2026-12-01", "finished_on": "2026-12-09",
             "revised_step_completion": {"agreed_on": "2026-12-09", "same_day_order_verified": True}},
            {"id": "P-0003", "started_on": "2026-12-09", "finished_on": "2026-12-10",
             "revised_step_completion": {"agreed_on": "2026-12-09"}},
            {"id": "P-0004", "started_on": "2026-12-01", "finished_on": "2026-12-02"},
        ]}
        report = summarize(snapshot)
        self.assertEqual(report["revised_step_completions"], {"on_time": 1, "late": 1, "window_open": 1})
        self.assertEqual(report["seven_day_completion"], {"numerator": 2, "denominator": 3, "percent": 66.7})
        self.assertEqual(report["seven_day_late_reports"], 1)
        self.assertEqual(summarize_cumulative([snapshot])["unique_completed"], 4)
        output = render(report)
        self.assertIn("先约定新标准、再完成的首步中，七天内完成且已到期 1 人", output)
        self.assertNotIn("2026-12-07", output)

    def test_revised_step_completion_rejects_uncertain_or_impossible_order(self):
        trial = {"id": "P-0001", "started_on": "2026-12-01", "finished_on": "2026-12-08"}
        cases = (
            {"revised_step_completion": {"agreed_on": "2026-12-08"}},
            {"revised_step_completion": {"agreed_on": "2026-12-08", "same_day_order_verified": False}},
            {"revised_step_completion": {"agreed_on": "2026-12-08", "same_day_order_verified": 1}},
            {"revised_step_completion": {"agreed_on": "2026-12-09"}},
            {"revised_step_completion": {"agreed_on": "2026-11-30"}},
            {"revised_step_completion": {"agreed_on": "2026-12-07", "same_day_order_verified": True}},
        )
        for fields in cases:
            with self.subTest(fields=fields), self.assertRaisesRegex(ValueError, "revised_step_completion"):
                summarize({"as_of": "2026-12-09", "trials": [{**trial, **fields}]})
        del trial["finished_on"]
        with self.assertRaisesRegex(ValueError, "revised_step_completion"):
            summarize({"as_of": "2026-12-09", "trials": [
                {**trial, "revised_step_completion": {"agreed_on": "2026-12-07"}},
            ]})

    def test_claimed_completions_wait_for_a_verified_date_without_disappearing(self):
        claimed = {"id": "P-0001", "started_on": "2026-12-01", "completion_claimed_on": "2026-12-09"}
        missed_window = {**claimed, "id": "P-0002", "no_completion_reported_on": "2026-12-08"}
        within_window = {**claimed, "id": "P-0003", "started_on": "2026-12-05"}
        missing = {"id": "P-0004", "started_on": "2026-12-01"}
        snapshot = {"as_of": "2026-12-10", "cohort": "fixture", "candidate_commit": "a" * 40,
                    "trials": [claimed, missed_window, within_window, missing]}
        report = summarize(snapshot)
        self.assertEqual(report["completion_claims_pending"], 3)
        self.assertEqual(report["seven_day_completion_date_pending"], 1)
        self.assertEqual(report["seven_day_completion"], {"numerator": 0, "denominator": 3, "percent": 0.0})
        self.assertEqual(report["seven_day_reported_incomplete"], 1)
        self.assertEqual(report["seven_day_unreported"], 1)
        self.assertEqual(summarize_cumulative([snapshot])["unique_completed"], 0)
        output = render(report)
        self.assertIn("另有 1 人称已做完，实际日期待核", output)
        self.assertIn("共收到 3 条完成日期待核的回报", output)
        self.assertNotIn("P-0001", output)

        verified = {"id": "P-0001", "started_on": "2026-12-01", "finished_on": "2026-12-08",
                    "completion_reported_on": "2026-12-09"}
        revised = {**snapshot, "trials": [verified, missed_window, within_window, missing]}
        updated = summarize(revised)
        self.assertEqual(updated["completion_claims_pending"], 2)
        self.assertEqual(updated["seven_day_completion_date_pending"], 0)
        self.assertEqual(updated["seven_day_completion"]["numerator"], 1)
        self.assertEqual(updated["seven_day_completion"]["denominator"], 3)
        self.assertEqual(updated["seven_day_late_reports"], 1)
        self.assertEqual(summarize_cumulative([revised])["unique_completed"], 1)

    def test_opening_version_changes_keep_attribution_without_changing_completion(self):
        trial = {"started_on": "2026-12-01", "finished_on": "2026-12-05"}
        rows = [
            {**trial, "id": "P-0001", "opening_version_change": {"day": "2026-12-09"}},
            {**trial, "id": "P-0002", "opening_version_change": {"day": "2026-12-04"}},
            {**trial, "id": "P-0003", "opening_version_change": {"day": "2026-12-05"}},
            {**trial, "id": "P-0004", "opening_version_change": {"day": "2026-12-05", "before_finish": True}},
            {**trial, "id": "P-0005", "opening_version_change": {"day": "2026-12-05", "before_finish": False}},
            {**trial, "id": "P-0006"},
            {"id": "P-0007", "started_on": "2026-12-08", "finished_on": "2026-12-10",
             "opening_version_change": {"day": "2026-12-09"}},
            {"id": "P-0008", "started_on": "2026-12-01", "opening_version_change": {"day": "2026-12-05"}},
        ]
        report = summarize({"as_of": "2026-12-12", "trials": rows})
        self.assertEqual(report["opening_version_changes"], {
            "observed": 7, "during_window": 6, "completed_before": 2,
            "completed_after": 2, "completed_order_unknown": 1,
        })
        self.assertEqual(report["seven_day_completion"]["numerator"], 6)
        self.assertEqual(report["seven_day_completion"]["denominator"], 7)
        self.assertEqual(report["pending_seven_day_finished"], 1)
        output = render(report)
        self.assertIn("换版前完成 2 人，换版后完成 2 人，同日先后待核 1 人", output)
        self.assertNotIn("P-000", output)

    def test_replans_are_split_only_when_order_relative_to_opening_change_is_known(self):
        good = dict.fromkeys(("preserved", "affected_only", "actionable"), True)
        report = summarize({"as_of": "2026-12-12", "trials": [
            {"id": "P-0001", "started_on": "2026-12-01", "opening_version_change": {"day": "2026-12-05"},
             "changes": [
                {"event": 1, "observed_on": "2026-12-04", "scores": good},
                {"event": 2, "observed_on": "2026-12-05", "scores": good},
                {"event": 3, "observed_on": "2026-12-06", "scores": {"preserved": False}},
             ]},
            {"id": "P-0002", "started_on": "2026-12-01", "opening_version_change": {"day": "2026-12-05"},
             "change": {}},
            {"id": "P-0003", "started_on": "2026-12-01", "change": good},
        ]})
        self.assertEqual(report["replanning_around_opening_version_change"], {
            "before": {"numerator": 1, "denominator": 1, "percent": 100.0},
            "after": {"numerator": 0, "denominator": 1, "percent": 0.0},
            "order_unknown": {"numerator": 1, "denominator": 2, "percent": 50.0},
        })
        self.assertEqual(report["replanning"]["denominator"], 5)
        self.assertEqual(report["replanning"]["numerator"], 3)
        self.assertIn("换版前 1/1（100%），换版后 0/1（0%），顺序待核 1/2（50%）", render(report))

    def test_opening_version_change_rejects_out_of_range_or_ambiguous_inputs(self):
        trial = {"id": "P-0001", "started_on": "2026-12-01", "finished_on": "2026-12-05"}
        for change, reason in (
            ({"day": "2026-11-30"}, "outside the observed interval"),
            ({"day": "2026-12-13"}, "outside the observed interval"),
            ({"day": "2026-12-04", "before_finish": True}, "on the same day"),
            ({"day": "2026-12-05", "before_finish": 1}, "requires a boolean"),
        ):
            with self.subTest(change=change), self.assertRaisesRegex(ValueError, reason):
                summarize({"as_of": "2026-12-12", "trials": [{**trial, "opening_version_change": change}]})

    def test_completion_claim_requires_an_observed_report_and_no_verified_date(self):
        trial = {"id": "P-0001", "started_on": "2026-12-01", "completion_claimed_on": "2026-12-08"}
        for invalid in ({"completion_claimed_on": "2026-11-30"}, {"completion_claimed_on": "2026-12-11"},
                        {"finished_on": "2026-12-07"}):
            with self.subTest(invalid=invalid), self.assertRaisesRegex(ValueError, "completion_claimed_on"):
                summarize({"as_of": "2026-12-10", "trials": [{**trial, **invalid}]})

    def test_explicit_incompletion_requires_the_completed_window_and_consistent_result(self):
        for evidence in ({"no_completion_reported_on": "2026-12-07"},
                         {"no_completion_reported_on": "2026-12-08", "finished_on": "2026-12-08"},
                         {"incomplete_progress": "partial"},
                         {"no_completion_reported_on": "2026-12-08", "incomplete_progress": "finished"}):
            with self.subTest(evidence=evidence), self.assertRaises(ValueError):
                summarize({"as_of": "2026-12-10", "trials": [
                    {"id": "P-0001", "started_on": "2026-12-01", **evidence},
                ]})

    def test_starter_groups_keep_pending_windows_and_unknown_files_distinct(self):
        entries = [
            {"id": "P-0001", "started_on": "2026-12-01", "finished_on": "2026-12-03",
             "starter": "life-plans/health.txt"},
            {"id": "P-0002", "started_on": "2026-12-06", "starter": "life-plans/health.txt"},
            {"id": "P-0003", "started_on": "2026-12-01", "starter": "xiaodou-start.txt"},
            {"id": "P-0004", "started_on": "2026-12-01"},
        ]
        report = summarize({"as_of": "2026-12-10", "trials": entries})
        self.assertEqual(report["seven_day_by_starter"], {
            "life-plans/health.txt": {"started": 2, "completion": {"numerator": 1, "denominator": 1, "percent": 100.0}},
            "unspecified": {"started": 1, "completion": {"numerator": 0, "denominator": 1, "percent": 0.0}},
            "xiaodou-start.txt": {"started": 1, "completion": {"numerator": 0, "denominator": 1, "percent": 0.0}},
        })
        for invalid in (None, "xiaodou-pilot-start.txt", "life-plans/typo.txt"):
            with self.subTest(invalid=invalid), self.assertRaisesRegex(ValueError, "supported file"):
                summarize({"as_of": "2026-12-10", "trials": [{**entries[0], "starter": invalid}]})

    def test_shared_scene_comes_from_reported_exposure_not_the_starter(self):
        common = {"started_on": "2026-12-01", "starter": "life-plans/health.txt", "channel": "referral"}
        entries = [
            {**common, "id": "P-0001", "shared_scene": "fitness", "finished_on": "2026-12-03"},
            {**common, "id": "P-0002", "shared_scene": "weight"},
            {**common, "id": "P-0003", "finished_on": "2026-12-05"},
            {**common, "id": "P-0004", "shared_scene": "twenty-minutes", "finished_on": "2026-12-05"},
            {**common, "id": "P-0005", "shared_scene": "weekly-review"},
        ]
        report = summarize({"as_of": "2026-12-10", "trials": entries})
        self.assertEqual(report["seven_day_by_shared_scene"], {
            "fitness": {"started": 1, "completion": {"numerator": 1, "denominator": 1, "percent": 100.0}},
            "twenty-minutes": {"started": 1, "completion": {"numerator": 1, "denominator": 1, "percent": 100.0}},
            "unspecified": {"started": 1, "completion": {"numerator": 1, "denominator": 1, "percent": 100.0}},
            "weekly-review": {"started": 1, "completion": {"numerator": 0, "denominator": 1, "percent": 0.0}},
            "weight": {"started": 1, "completion": {"numerator": 0, "denominator": 1, "percent": 0.0}},
        })
        self.assertEqual(report["seven_day_by_starter"]["life-plans/health.txt"]["started"], 5)
        self.assertEqual(report["seven_day_by_channel"]["referral"]["completion"]["numerator"], 3)
        self.assertIn("| 只有二十分钟 | 1 | 1/1（100%） |", render(report))
        self.assertIn("| 每周回顾 | 1 | 0/1（0%） |", render(report))
        with self.assertRaisesRegex(ValueError, "supported public share card"):
            summarize({"as_of": "2026-12-10", "trials": [{**entries[0], "shared_scene": "health"}]})

    def test_paired_report_exposes_opposing_results_by_first_mode(self):
        records = [
            {"id": "P-0001", "order": "regular",
             "regular": {"first_action": False, "follow_up_questions": 3},
             "emperor": {"first_action": True, "follow_up_questions": 1}},
            {"id": "P-0002", "order": "emperor",
             "regular": {"first_action": True, "follow_up_questions": 1},
             "emperor": {"first_action": False, "follow_up_questions": 3}},
            {"id": "P-0003", "order": "regular", "regular": {"first_action": True}},
        ]
        report = summarize_comparisons(records)
        self.assertEqual(report["outcomes"]["first_action"]["emperor_minus_regular_pp"], 0)
        self.assertEqual(report["follow_up_questions"]["emperor_minus_regular_mean"], 0)
        regular_first = report["by_order"]["regular"]
        emperor_first = report["by_order"]["emperor"]
        self.assertEqual(regular_first["enrolled"], 2)
        self.assertEqual(regular_first["outcomes"]["first_action"]["unscored_pairs"], 1)
        self.assertEqual(regular_first["outcomes"]["first_action"]["emperor_minus_regular_pp"], 100)
        self.assertEqual(regular_first["follow_up_questions"]["emperor_minus_regular_mean"], -2)
        self.assertEqual(emperor_first["enrolled"], 1)
        self.assertEqual(emperor_first["outcomes"]["first_action"]["emperor_minus_regular_pp"], -100)
        self.assertEqual(emperor_first["follow_up_questions"]["emperor_minus_regular_mean"], 2)

    def test_paired_replan_scores_observed_failures_and_keeps_unknowns_separate(self):
        passed = {"preserved": True, "affected_only": True, "replan_actionable": True}
        report = summarize_comparisons([
            {"id": "P-0001", "order": "regular", "regular": {"preserved": False}, "emperor": passed},
            {"id": "P-0002", "order": "emperor", "regular": {"preserved": True}, "emperor": passed},
            {"id": "P-0003", "order": "emperor", "regular": {"affected_only": False},
             "emperor": {"replan_actionable": False}},
            {"id": "P-0004", "order": "regular", "emperor": passed},
        ])
        self.assertEqual(report["outcomes"]["replan"], {
            "pairs": 2, "unscored_pairs": 2, "emperor_only": 1, "regular_only": 0,
            "both": 0, "neither": 1, "emperor_minus_regular_pp": 50.0,
        })
        self.assertEqual(report["replan_checks"]["preserved"], {
            "pairs": 2, "unscored_pairs": 2, "emperor_only": 1, "regular_only": 0,
            "both": 1, "neither": 0, "emperor_minus_regular_pp": 50.0,
        })
        self.assertEqual(report["replan_checks"]["affected_only"]["pairs"], 0)
        self.assertEqual(report["by_order"]["emperor"]["outcomes"]["replan"]["neither"], 1)

    def test_zero_questions_and_a_failed_first_action_are_observed(self):
        report = summarize_comparisons([
            {"id": "P-0001", "order": "regular",
             "regular": {"first_action": False, "follow_up_questions": 0},
             "emperor": {"first_action": True, "follow_up_questions": 2}},
            {"id": "P-0002", "order": "emperor",
             "regular": {"first_action": True, "follow_up_questions": 2},
             "emperor": {"first_action": True, "follow_up_questions": 1}},
            {"id": "P-0003", "order": "regular",
             "regular": {"first_action": True},
             "emperor": {"first_action": True, "follow_up_questions": 0}},
            {"id": "P-0004", "order": "emperor",
             "regular": {"follow_up_questions": 0},
             "emperor": {"first_action": True, "follow_up_questions": 0}},
        ])
        self.assertEqual(report["outcomes"]["first_action"]["pairs"], 3)
        self.assertEqual(report["outcomes"]["first_action"]["emperor_only"], 1)
        self.assertEqual(report["follow_up_questions"], {
            "pairs": 2, "unscored_pairs": 2, "regular_total": 2, "emperor_total": 3,
            "emperor_fewer": 1, "regular_fewer": 1, "equal": 0, "emperor_minus_regular_mean": 0.5,
        })

    def test_replanning_keeps_observed_changes_with_missing_evidence(self):
        passed = {"preserved": True, "affected_only": True, "actionable": True}
        scores = [passed] * 26 + [{"preserved": False}, {}, {"actionable": True}] + [passed]
        trials = [{"id": f"P-{index:04}", "started_on": "2026-12-01", "change": change}
                  for index, change in enumerate(scores)]
        trials.append({"id": "P-0100", "started_on": "2026-12-01"})
        report = summarize({"as_of": "2026-12-10", "candidate_commit": "c" * 40, "trials": trials})
        self.assertEqual(report["replanning"], {"numerator": 27, "denominator": 30, "percent": 90.0})
        self.assertEqual(report["replanning_unscored"], 2)
        self.assertTrue(report["thresholds"]["replanning"])

        trials.extend({"id": f"P-{index:04}", "started_on": "2026-12-01", "change": {}}
                      for index in (101, 102))
        report = summarize({"as_of": "2026-12-10", "candidate_commit": "c" * 40, "trials": trials})
        self.assertEqual(report["replanning"], {"numerator": 27, "denominator": 32, "percent": 84.4})
        self.assertFalse(report["thresholds"]["replanning"])

    def test_distinct_plan_changes_keep_repeat_participants_and_missing_scores_visible(self):
        first = {"event": 1, "observed_on": "2026-12-03",
                 "scores": {"preserved": True, "affected_only": True, "actionable": True}}
        second = {"event": 2, "observed_on": "2026-12-03"}
        trial = {"id": "P-0001", "started_on": "2026-12-01", "changes": [first, second]}
        batch = {"as_of": "2026-12-12", "trials": [
            trial,
            {"id": "P-0002", "started_on": "2026-12-01", "change": {"preserved": False}},
        ]}
        report = summarize(batch)
        self.assertEqual(report["replanning"], {"numerator": 1, "denominator": 3, "percent": 33.3})
        self.assertEqual(report["replanning_participants"], 2)
        self.assertEqual(report["replanning_unscored"], 1)
        self.assertIn("共确认 2 人的 3 次变动", render(report))
        updated = {**trial, "changes": [first, {**second, "scores": first["scores"]}]}
        updated_report = summarize({**batch, "trials": [updated, batch["trials"][1]]})
        self.assertEqual(updated_report["replanning"]["numerator"], 2)
        self.assertEqual(updated_report["replanning"]["denominator"], 3)
        for changes, reason in (([first, first], "unique within the trial"),
                                ([{**second, "observed_on": "2026-11-30"}], "outside the observed interval")):
            with self.subTest(reason=reason), self.assertRaisesRegex(ValueError, reason):
                summarize({**batch, "trials": [{**trial, "changes": changes}]})
        with self.assertRaisesRegex(ValueError, "either change or changes"):
            summarize({**batch, "trials": [{**trial, "change": {}}]})

    def test_replan_recovery_keeps_the_original_event_and_first_reply_score(self):
        all_passed = {"preserved": True, "affected_only": True, "actionable": True}
        failed = {"preserved": False}
        events = [
            {"event": 1, "observed_on": "2026-12-03", "reason": "time", "scores": failed, "recovery_scores": all_passed},
            {"event": 2, "observed_on": "2026-12-03", "scores": failed, "recovery_scores": {"actionable": False}},
            {"event": 3, "observed_on": "2026-12-04", "scores": failed},
            {"event": 4, "observed_on": "2026-12-04", "reason": "time", "scores": all_passed},
            {"event": 5, "observed_on": "2026-12-04", "reason": "budget"},
        ]
        trial = {"id": "P-0001", "started_on": "2026-12-01", "changes": events}
        batch = {"as_of": "2026-12-12", "trials": [trial]}
        report = summarize(batch)
        self.assertEqual(report["replanning"], {"numerator": 1, "denominator": 5, "percent": 20.0})
        self.assertEqual(report["replanning_recovery"], {"passed": 1, "failed": 1, "unverified": 1})
        self.assertEqual(report["replanning_by_reason"], {
            "time": {"passed": 1, "failed": 1, "unobserved": 0},
            "budget": {"passed": 0, "failed": 0, "unobserved": 1},
            "unrecorded": {"passed": 0, "failed": 2, "unobserved": 0},
        })
        self.assertIn("| 时间或截止 | 1 | 1 | 0 |", render(report))
        self.assertIn("首次改案确认有误的 3 次中，补充后核对通过 1 次", render(report))
        with self.assertRaisesRegex(ValueError, "supported categories"):
            summarize({**batch, "trials": [{**trial, "changes": [{**events[0], "reason": ["time"]}]}]})
        with self.assertRaisesRegex(ValueError, "observed initial failure"):
            event = {**events[3], "recovery_scores": all_passed}
            summarize({**batch, "trials": [{**trial, "changes": [event]}]})

    def test_cold_read_paths_and_copy_attempts_do_not_change_the_scored_cohort(self):
        answers = dict.fromkeys(("identity", "where", "how", "confirmation"), True)
        report = summarize({"as_of": "2026-12-12", "cold_reads": [
            {"id": "P-0001", "first_click": "quick", "assisted": False,
             "found_start": True, "answers": answers, "copy_result": "blocked", "copy_method": "code_button",
             "starter_matches_goal": False},
            {"id": "P-0002", "first_click": "install", "assisted": False, "found_start": False},
            {"id": "P-0003", "first_click": "example", "assisted": False},
            {"id": "P-0004", "first_click": "custom", "assisted": True,
             "found_start": True, "answers": answers, "copy_result": "copied", "starter_matches_goal": True,
             "reached_starter": "custom"},
            {"id": "P-0005", "first_click": "scene", "found_start": True, "copy_result": "copied",
             "reached_starter": "scene"},
            {"id": "P-0006", "assisted": False, "found_start": True, "starter_matches_goal": True,
             "reached_starter": "package"},
            {"id": "P-0007", "first_click": "resume", "assisted": False, "found_start": True,
             "copy_result": "partial", "copy_method": "plain_text", "reached_starter": "custom_short"},
        ]})
        self.assertEqual(report["cold_read"], {"numerator": 1, "denominator": 1, "percent": 100.0})
        self.assertEqual(report["cold_read_first_clicks"], {
            "首页直接复制短开局": {"found": 1, "not_found": 0, "unobserved": 0},
            "带着进度接着办": {"found": 1, "not_found": 0, "unobserved": 0},
            "下载或开通说明": {"found": 0, "not_found": 1, "unobserved": 0},
            "案例或三省六部分工": {"found": 0, "not_found": 0, "unobserved": 1},
        })
        self.assertEqual(report["cold_read_copy_attempts"], {"copied": 0, "partial": 1, "blocked": 1})
        self.assertEqual(report["cold_read_copy_methods"], {
            "代码块复制按钮": {"copied": 0, "partial": 0, "blocked": 1},
            "纯文本入口": {"copied": 0, "partial": 1, "blocked": 0},
        })
        self.assertEqual(report["cold_read_starter_matches"], {"matched": 1, "wrong_goal": 1, "unobserved": 1})
        self.assertCountEqual(report["cold_read_routes_to_starter"], [
            {"first": "带着进度接着办", "starter": "自填目标的通用短开局", "readers": 1},
            {"first": "首次操作未记录", "starter": "下载包中的开局", "readers": 1},
        ])
        self.assertIn("| 首页直接复制短开局 | 1 | 0 | 0 |", render(report))
        self.assertIn("| 带着进度接着办 | 自填目标的通用短开局 | 1 |", render(report))
        self.assertIn("选了不适用的开局 1 人", render(report))
        self.assertIn("| 纯文本入口 | 0 | 1 | 0 |", render(report))
        for attributes, reason in (({"first_click": "anything-else"}, "first_click"),
                                   ({"reached_starter": "package", "found_start": False}, "reached_starter"),
                                   ({"reached_starter": "install", "found_start": True}, "reached_starter"),
                                   ({"copy_result": "unknown"}, "copy_result"),
                                   ({"copy_method": "plain_text"}, "copy_method"),
                                   ({"copy_method": "unknown", "copy_result": "copied"}, "copy_method"),
                                     ({"starter_matches_goal": True}, "starter_matches_goal"),
                                   ({"copy_result": "copied", "found_start": False}, "copied starter")):
            with self.subTest(attributes=attributes), self.assertRaisesRegex(ValueError, reason):
                summarize({"as_of": "2026-12-12", "cold_reads": [{"id": "P-0001", **attributes}]})

    def test_cold_read_contexts_preserve_the_same_overall_score(self):
        answers = dict.fromkeys(("identity", "where", "how", "confirmation"), True)
        base = {"assisted": False, "found_start": True, "answers": answers}
        report = summarize({"as_of": "2026-12-12", "cold_reads": [
            {**base, "id": "P-0001", "entry_surface": "pinned_repository", "viewport_width": 390},
            {**base, "id": "P-0002", "entry_surface": "readme_file", "viewport_width": 768, "found_start": False},
            {**base, "id": "P-0003"},
            {**base, "id": "P-0004", "entry_surface": "live_repository", "viewport_width": 320, "assisted": True},
        ]})
        self.assertEqual(report["cold_read"], {"numerator": 2, "denominator": 3, "percent": 66.7})
        contexts = {row["surface"]: row for row in report["cold_read_contexts"]}
        self.assertEqual(len(contexts), 2)
        self.assertEqual(contexts["固定版仓库首页"]["passed"], 1)
        self.assertEqual(contexts["README 文件页"]["viewport"], "宽屏（768 px 起）")
        self.assertIn("| 固定版仓库首页 | 窄屏（小于 768 px） | 1 | 1 |", render(report))
        for attributes, reason in (({"entry_surface": "main"}, "entry_surface"),
                                   ({"viewport_width": True}, "viewport_width"),
                                   ({"viewport_width": 0}, "viewport_width")):
            with self.subTest(attributes=attributes), self.assertRaisesRegex(ValueError, reason):
                summarize({"as_of": "2026-12-12", "cold_reads": [{"id": "P-0001", **attributes}]})

    def test_counts_are_nonnegative_integers(self):
        for invalid in (-1, True, 1.5, None):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                summarize_comparisons([{"id": "P-0001", "order": "regular",
                                        "regular": {"follow_up_questions": invalid}}])

    def test_returns_share_the_same_completed_window_denominator(self):
        report = summarize({"as_of": "2026-12-09", "trials": [
            {"id": "P-0001", "started_on": "2026-12-01", "channel": "github", "first_action": True,
             "finished_on": "2026-12-03",
             "return": {"day": "2026-12-07", "prompted": False}},
            {"id": "P-0002", "started_on": "2026-12-01", "channel": "referral",
             "return": {"day": "2026-12-09", "prompted": True}},
            {"id": "P-0003", "started_on": "2026-12-01",
             "return": {"day": "2026-12-08"}},
            {"id": "P-0004", "started_on": "2026-12-02", "channel": "github",
             "return": {"day": "2026-12-09", "prompted": None}},
        ]})
        for key in ("unprompted_return", "prompted_return", "prompt_unknown_return"):
            self.assertEqual(report[key], {"numerator": 1, "denominator": 3, "percent": 33.3})
        github = report["channel_engagement"]["github"]
        self.assertEqual(github["first_action"]["denominator"], 2)
        self.assertEqual(github["prompted_return"], {"numerator": 0, "denominator": 1, "percent": 0.0})
        self.assertEqual(report["channel_engagement"]["referral"]["prompted_return"]["numerator"], 1)
        self.assertIn("| GitHub | 2 | 1/2（50%） | 1/2（50%） | 1/1（100%） | 0/1（0%） | 0/1（0%） |", render(report))
        self.assertIn("| 第 6–8 天已回访，是否经提醒待核 | 1/3（33.3%） |", render(report))


if __name__ == "__main__":
    unittest.main()
