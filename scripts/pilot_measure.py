"""Summarize anonymous pilot records without publishing individual data."""
import argparse
import json
import re
from collections import Counter
from datetime import date, timedelta
from pathlib import Path
from statistics import median
from subprocess import TimeoutExpired

from build_catalog import REMINDER_TRIGGER_EVIDENCE, S0_CORE_FLOW, read as read_catalog, self_tested_ids
from build_life_plans import (
    ENGLISH_SHORT_STARTER, GENERAL_SHORT_STARTER, PLAN_FILES, PLAN_PACK, PLAN_STARTER_FILES, SCENE_FILES, SCENE_SHORT_FILES,
)
from render_pilot_report import (
    ACCESS_STAGE_LABELS, ACCESS_SURFACE_LABELS, CHANGE_REASON_LABELS, INVITE_STATUS_LABELS, SHARE_CARD_LABELS,
    render, render_cumulative,
)
from verify_candidate import SHORT_STARTER, verify

READ_ANSWERS = ("identity", "where", "how", "confirmation")
READ_SURFACES = {"pinned_repository": "固定版仓库首页", "live_repository": "实时仓库首页",
                 "readme_file": "README 文件页", None: "页面未记录"}
READ_PATHS = {
    "quick": "首页直接复制短开局",
    "weight_short": "单页减肥短开局",
    "custom_short": "自填目标的通用短开局",
    "scene": "首页推荐场景",
    "custom": "自填目标",
    "catalog": "全部计划或分类",
    "install": "下载或开通说明",
    "example": "案例或三省六部分工",
    "resume": "带着进度接着办",
    "other": "其他入口",
    "none": "没有点击链接或折叠区",
}
READ_STARTERS = {
    **{key: READ_PATHS[key] for key in ("quick", "weight_short", "custom_short", "scene", "custom")},
    "plan": "单个生活计划开局",
    "package": "下载包中的开局",
    "other": "其他开局",
}
READ_COPY_METHODS = {"code_button": "代码块复制按钮", "plain_text": "纯文本入口",
                     "manual_selection": "直接选中页面文字", "other": "其他方法"}
READ_COPY_RESULTS = ("copied", "partial", "blocked")
CHANGE_SCORES = ("preserved", "affected_only", "actionable")
APP_VERSION = re.compile(r"[0-9]{1,4}(?:\.[0-9]{1,4}){1,3}")
COMPARISON_ARMS = ("regular", "emperor")
COMPARISON_REPLAN_FIELDS = ("preserved", "affected_only", "replan_actionable")
COMPARISON_FIELDS = ("first_action", *COMPARISON_REPLAN_FIELDS)
CARRYOVER_STAGES = ("none", "first_action", "replan")
COMPARISON_SCENARIOS = {
    "pilot-reschedule": "英语练习改期",
    "monthly-partial-intake": "减肥计划补问",
    "comparison-reading-threshold": "阅读改完成标准",
    "comparison-event-budget": "读书会改物料预算",
}
TRIAL_STARTERS = ("xiaodou-start.txt", SHORT_STARTER, GENERAL_SHORT_STARTER.name, ENGLISH_SHORT_STARTER.name, PLAN_PACK.name,
                  *(f"life-plans/{path.stem}.txt" for path in PLAN_FILES),
                  *(f"life-plans/{path.name}" for path in SCENE_FILES.values()),
                  *(f"life-plans/{path.name}" for path in SCENE_SHORT_FILES.values()),
                  *(f"life-plans/{path.name}" for path in PLAN_STARTER_FILES.values()))
FIRST_STEP_BLOCKS = {
    "no_reply": "已发开局，没收到回复",
    "no_action": "收到回复，没拿到可做的一步",
    "missing_material": "缺材料或权限",
    "no_time": "暂时没有空档",
    "other": "其他已核对的卡点",
}
INCOMPLETE_PROGRESS = {
    "not_agreed": "还没定出可做的第一步",
    "not_started": "已定第一步，还没开始",
    "partial": "做了一部分",
    "unknown": "进展程度待核",
}
SEVEN_DAY_OUTCOMES = ("on_time", "late", "incomplete", "date_pending", "unreported")


def check_keys(value, allowed, label):
    if not isinstance(value, dict) or value.keys() - set(allowed):
        raise ValueError(f"{label}: expected only {', '.join(allowed)}")


def check_flags(value, allowed, label):
    check_keys(value, allowed, label)
    if any(type(flag) is not bool for flag in value.values()):
        raise ValueError(f"{label}: scores must be true or false")


def read_day(value, label):
    if not isinstance(value, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
        raise ValueError(f"{label}: expected YYYY-MM-DD")
    return date.fromisoformat(value)


def check_ids(records, label):
    if not isinstance(records, list):
        raise ValueError(f"{label}: expected an array")
    seen = set()
    for index, record in enumerate(records, 1):
        uid = record.get("id") if isinstance(record, dict) else None
        if not isinstance(uid, str) or not re.fullmatch(r"P-[0-9]{4,12}", uid):
            raise ValueError(f"{label} row {index}: expected an anonymous ID (e.g. P-0001)")
        if uid in seen:
            raise ValueError(f"{label} row {index}: duplicate participant")
        seen.add(uid)


def ratio(numerator, denominator):
    return {
        "numerator": numerator, "denominator": denominator,
        "percent": round(100 * numerator / denominator, 1) if denominator else None,
    }


def summarize_groups(groups):
    return {
        label: {"started": counts["started"],
                "completion": ratio(counts["finished"], counts["eligible"])}
        for label, counts in sorted(groups.items())
    }


def summarize_first_action_timing(observations):
    rounds = [row["response_round"] for row in observations if "response_round" in row]
    seconds = [row["elapsed_seconds"] for row in observations if "elapsed_seconds" in row]
    return {
        "qualified": len(observations),
        "on_first_reply": ratio(rounds.count(1), len(rounds)),
        "median_response_round": median(rounds) if rounds else None,
        "elapsed_observed": len(seconds),
        "median_elapsed_seconds": median(seconds) if seconds else None,
    }


def score_required_checks(scores, checks):
    grades = [scores.get(check) for check in checks]
    if False in grades:
        return False
    return None if None in grades else True


def trial_changes(item, start, as_of):
    if "change" in item:
        if "changes" in item:
            raise ValueError("use either change or changes for a trial")
        check_flags(item["change"], CHANGE_SCORES, "change")
        return [(None, item["change"], None, "unrecorded")]
    events = item.get("changes", [])
    if not isinstance(events, list):
        raise ValueError("changes must be a list of distinct events")
    seen, observations = set(), []
    for event in events:
        check_keys(event, ("event", "observed_on", "scores", "recovery_scores", "reason"), "change event")
        number = event.get("event")
        if type(number) is not int or number < 1 or number in seen:
            raise ValueError("change event number must be a positive integer unique within the trial")
        seen.add(number)
        observed = read_day(event.get("observed_on"), "change observed_on")
        if not start <= observed <= as_of:
            raise ValueError("change observed_on is outside the observed interval")
        grades = event.get("scores", {})
        check_flags(grades, CHANGE_SCORES, "change scores")
        recovery = None
        if "recovery_scores" in event:
            recovery = event["recovery_scores"]
            check_flags(recovery, CHANGE_SCORES, "change recovery scores")
            if score_required_checks(grades, CHANGE_SCORES) is not False:
                raise ValueError("change recovery scores require an observed initial failure")
        reason = event.get("reason", "unrecorded")
        if not isinstance(reason, str) or reason not in CHANGE_REASON_LABELS:
            raise ValueError("change reason must be one of the supported categories")
        observations.append((observed, grades, recovery, reason))
    return observations


def opening_version_change(item, start, due, end, as_of):
    change = item["opening_version_change"]
    check_keys(change, ("day", "before_finish"), "opening version change")
    day = read_day(change.get("day"), "opening version change day")
    if not start <= day <= as_of:
        raise ValueError("opening version change day is outside the observed interval")
    elif "before_finish" in change and (type(change["before_finish"]) is not bool or end != day):
        raise ValueError("before_finish requires a boolean and completion on the same day as the opening version change")
    outcome = None
    if end is not None and end <= due <= as_of:
        if end < day or change.get("before_finish") is False:
            outcome = "completed_before"
        elif day < end or change.get("before_finish") is True:
            outcome = "completed_after"
        else:
            outcome = "completed_order_unknown"
    return day, outcome


def score_comparison_pairs(records):
    outcomes = {(True, True): "both", (True, False): "regular_only",
                (False, True): "emperor_only", (False, False): "neither"}
    criteria = {
        "first_action": ("first_action",),
        "finished_first_action": ("finished_first_action",),
        "replan": COMPARISON_REPLAN_FIELDS,
        **{field: (field,) for field in COMPARISON_REPLAN_FIELDS},
    }
    scores = {
        name: {"pairs": 0, "emperor_only": 0, "regular_only": 0, "both": 0, "neither": 0}
        for name in criteria
    }
    follow_ups = {"pairs": 0, "regular_total": 0, "emperor_total": 0,
                  "emperor_fewer": 0, "regular_fewer": 0, "equal": 0}
    for item in records:
        arms = [item.get(arm, {}) for arm in COMPARISON_ARMS]
        if all("follow_up_questions" in arm and "first_action" in arm for arm in arms):
            regular, emperor = (arm["follow_up_questions"] for arm in arms)
            follow_ups["pairs"] += 1
            follow_ups["regular_total"] += regular
            follow_ups["emperor_total"] += emperor
            if emperor < regular:
                follow_ups["emperor_fewer"] += 1
            elif regular < emperor:
                follow_ups["regular_fewer"] += 1
            else:
                follow_ups["equal"] += 1

        for name, fields in criteria.items():
            pair = tuple(score_required_checks(arm, fields) for arm in arms)
            if None not in pair:
                result = scores[name]
                result["pairs"] += 1
                result[outcomes[pair]] += 1

    for values in scores.values():
        count = values["pairs"]
        values["unscored_pairs"] = len(records) - count
        delta = values["emperor_only"] - values["regular_only"]
        values["emperor_minus_regular_pp"] = round(100 * delta / count, 1) if count else None
    count = follow_ups["pairs"]
    follow_ups["unscored_pairs"] = len(records) - count
    follow_ups["emperor_minus_regular_mean"] = (
        round((follow_ups["emperor_total"] - follow_ups["regular_total"]) / count, 2) if count else None
    )
    return {
        "enrolled": len(records),
        "outcomes": {name: scores[name] for name in ("first_action", "finished_first_action", "replan")},
        "replan_checks": {name: scores[name] for name in COMPARISON_REPLAN_FIELDS},
        "follow_up_questions": follow_ups,
    }


def check_carryover(item):
    if "carryover" in item and item["carryover"] not in CARRYOVER_STAGES:
        raise ValueError("carryover must be none, first_action or replan")


def check_comparison_scenario(item):
    if "scenario" in item:
        value = item["scenario"]
        if not isinstance(value, str) or value not in COMPARISON_SCENARIOS:
            raise ValueError("scenario must name a supported comparison task")


def check_second_start(item):
    if "second_started" not in item:
        return
    if type(item["second_started"]) is not bool:
        raise ValueError("second_started must be a boolean")
    second = "emperor" if item["order"] == "regular" else "regular"
    if not item["second_started"] and item.get(second) is not None:
        raise ValueError("a comparison with an unstarted second arm cannot have second-arm material")


def check_comparison_app_versions(item):
    versions = item.get("app_versions", {})
    check_keys(versions, COMPARISON_ARMS, "comparison app_versions")
    if any(not isinstance(version, str) or not APP_VERSION.fullmatch(version) for version in versions.values()):
        raise ValueError("comparison app_versions must contain numeric App versions")
    if item.get("second_started") is False:
        second = "emperor" if item["order"] == "regular" else "regular"
        if second in versions:
            raise ValueError("an unstarted second arm has no observed App version")


def comparison_report(records):
    counts = dict.fromkeys((*CARRYOVER_STAGES, "unknown"), 0)
    second_starts = {"started": 0, "not_started": 0, "unknown": 0}
    version_counts = {"matched": 0, "different": 0, "unknown": 0}
    same_version = []
    screened = []
    same_version_screened = []
    for item in records:
        start_status = {True: "started", False: "not_started", None: "unknown"}[item.get("second_started")]
        second_starts[start_status] += 1
        versions = item.get("app_versions", {})
        versions_match = len(versions) == len(COMPARISON_ARMS) and versions["regular"] == versions["emperor"]
        if len(versions) < len(COMPARISON_ARMS):
            version_counts["unknown"] += 1
        elif versions_match:
            version_counts["matched"] += 1
            same_version.append(item)
        else:
            version_counts["different"] += 1
        value = item.get("carryover", "unknown")
        counts[value] += 1
        if value not in ("none", "replan"):
            continue
        checked = item
        if value == "replan":
            # The first action and its follow-ups preceded the conflicting information.
            checked = {
                arm: {key: score for key, score in item.get(arm, {}).items() if key not in COMPARISON_REPLAN_FIELDS}
                for arm in COMPARISON_ARMS
            }
        screened.append(checked)
        if versions_match:
            same_version_screened.append(checked)
    return {
        **score_comparison_pairs(records),
        "second_start_counts": second_starts,
        "app_version_counts": version_counts,
        "same_app_version": score_comparison_pairs(same_version),
        "same_app_version_screened": score_comparison_pairs(same_version_screened),
        "carryover_counts": counts,
        "carryover_screened": score_comparison_pairs(screened),
    }


def check_comparison_scores(result, *, include_observations=False):
    fields = (*COMPARISON_FIELDS, "finished_first_action") if include_observations else COMPARISON_FIELDS
    check_keys(result, (*fields, "follow_up_questions"), "comparison arm")
    check_flags({key: result[key] for key in fields if key in result}, fields, "comparison arm")
    if "follow_up_questions" in result:
        count = result["follow_up_questions"]
        if type(count) is not int or count < 0:
            raise ValueError("follow_up_questions must be a non-negative integer")


def summarize_comparisons(records):
    check_ids(records, "comparisons")
    by_order = {arm: [] for arm in COMPARISON_ARMS}
    scenario_counts = dict.fromkeys((*COMPARISON_SCENARIOS, "unspecified"), 0)
    for item in records:
        check_keys(item, ("id", "order", "carryover", "scenario", "second_started", "app_versions", *COMPARISON_ARMS), "comparison")
        if item.get("order") not in COMPARISON_ARMS:
            raise ValueError("comparison order must name the first arm: regular or emperor")
        check_carryover(item)
        check_comparison_scenario(item)
        check_second_start(item)
        check_comparison_app_versions(item)
        scenario_counts[item.get("scenario", "unspecified")] += 1
        for result in (item.get(arm, {}) for arm in COMPARISON_ARMS):
            check_comparison_scores(result, include_observations=True)
        by_order[item["order"]].append(item)

    return {
        **comparison_report(records),
        "order_counts": {arm: len(items) for arm, items in by_order.items()},
        "scenario_counts": {COMPARISON_SCENARIOS.get(key, "场景未登记"): count
                            for key, count in scenario_counts.items() if count},
        "by_order": {arm: comparison_report(items) for arm, items in by_order.items()},
    }


def summarize_access(records, starts, as_of):
    check_ids(records, "access_blocks")
    count_fields = ("reported", "recovered", "started_trial")
    by_stage = {stage: dict.fromkeys(count_fields, 0) for stage in ACCESS_STAGE_LABELS}
    by_invite_status = {status: dict.fromkeys(count_fields, 0) for status in INVITE_STATUS_LABELS}
    by_surface = dict.fromkeys(ACCESS_SURFACE_LABELS, 0)
    for item in records:
        check_keys(item, ("id", "stage", "surface", "invite_status", "observed_on", "recovered_on"), "access block")
        stage = item.get("stage")
        if not isinstance(stage, str) or stage not in ACCESS_STAGE_LABELS:
            raise ValueError("access block stage must name a supported pre-start step")
        invite = item.get("invite_status", "unknown")
        if "invite_status" in item and (stage != "activate" or not isinstance(invite, str) or invite not in INVITE_STATUS_LABELS):
            raise ValueError("invite_status must name an observed activation outcome")
        surface = item.get("surface", "unknown")
        if not isinstance(surface, str) or surface not in ACCESS_SURFACE_LABELS:
            raise ValueError("access block surface must name where the participant saw the problem")
        observed = read_day(item.get("observed_on"), "observed_on")
        start = starts.get(item["id"])
        if observed > as_of or (start is not None and observed > start):
            raise ValueError("access block must be observed by as_of and no later than trial start")
        if "recovered_on" in item:
            recovered = read_day(item["recovered_on"], "recovered_on")
            if not observed <= recovered <= (start or as_of):
                raise ValueError("recovered_on is outside the observed pre-start interval")
        by_surface[surface] += 1
        groups = [by_stage[stage]]
        if stage == "activate":
            groups.append(by_invite_status[invite])
        for counts in groups:
            counts["reported"] += 1
            counts["recovered"] += "recovered_on" in item or start is not None
            counts["started_trial"] += start is not None

    for counts in by_stage.values():
        counts["recovery_unconfirmed"] = counts["reported"] - counts["recovered"]
    return {"by_stage": by_stage, "by_invite_status": by_invite_status, "by_surface": by_surface, "people": len(records)}


def summarize(data):
    check_keys(data, ("as_of", "cohort", "candidate_commit", "public_readme_commit",
                      "cold_reads", "trials", "comparisons", "access_blocks"), "report")
    as_of = read_day(data.get("as_of"), "as_of")
    cohort = data.get("cohort")
    if "cohort" in data and (not isinstance(cohort, str) or not re.fullmatch(r"[a-z0-9-]{1,40}", cohort)):
        raise ValueError("cohort must be a stable anonymous batch label")
    for field in ("candidate_commit", "public_readme_commit"):
        if field in data and (not isinstance(data[field], str) or not re.fullmatch(r"[0-9a-f]{40}", data[field])):
            raise ValueError(f"{field} must be the full lowercase Git commit ID")
    candidate_commit = data.get("candidate_commit")
    reads, trials = data.get("cold_reads", []), data.get("trials", [])
    check_ids(reads, "cold_reads")
    check_ids(trials, "trials")

    understood = scored_reads = assisted_reads = 0
    read_checks = dict.fromkeys((*READ_ANSWERS, "found_start"), 0)
    read_paths = {}
    read_transitions = Counter()
    read_contexts = {}
    copy_results = dict.fromkeys(READ_COPY_RESULTS, 0)
    copy_methods = {}
    starter_matches = {"matched": 0, "wrong_goal": 0, "unobserved": 0}
    for item in reads:
        flags = ("found_start", "assisted", "starter_matches_goal")
        check_keys(item, ("id", "answers", *flags, "first_click", "reached_starter", "copy_result", "copy_method",
                          "entry_surface", "viewport_width"), "cold read")
        answers = item.get("answers", {})
        check_flags(answers, READ_ANSWERS, "cold read answers")
        check_flags({key: item[key] for key in flags if key in item}, flags, "cold read")
        if "starter_matches_goal" in item and item.get("found_start") is not True:
            raise ValueError("starter_matches_goal requires an observed start entry")
        route = item.get("first_click")
        if "first_click" in item and (not isinstance(route, str) or route not in READ_PATHS):
            raise ValueError("first_click must name a cold-read route")
        starter = item.get("reached_starter")
        if "reached_starter" in item:
            if not isinstance(starter, str) or starter not in READ_STARTERS:
                raise ValueError("reached_starter must name an observed starter type")
            if item.get("found_start") is not True:
                raise ValueError("reached_starter requires an observed start entry")
        copy_result = item.get("copy_result")
        if "copy_result" in item and copy_result not in READ_COPY_RESULTS:
            raise ValueError("copy_result must describe an observed copy attempt")
        if copy_result in ("copied", "partial") and item.get("found_start") is False:
            raise ValueError("a copied starter conflicts with a missing start entry")
        copy_method = item.get("copy_method")
        if "copy_method" in item and (copy_result is None or not isinstance(copy_method, str) or copy_method not in READ_COPY_METHODS):
            raise ValueError("copy_method must describe how the reader made the recorded attempt")
        surface = item.get("entry_surface")
        if "entry_surface" in item and (not isinstance(surface, str) or surface not in READ_SURFACES):
            raise ValueError("entry_surface must name the repository or README page used")
        width = item.get("viewport_width")
        if "viewport_width" in item and (type(width) is not int or width <= 0):
            raise ValueError("viewport_width must be a positive whole number of CSS pixels")
        if item.get("assisted"):
            assisted_reads += 1
            continue
        if item.get("assisted") is not False:
            continue
        if route is not None:
            status = {True: "found", False: "not_found", None: "unobserved"}[item.get("found_start")]
            counts = read_paths.setdefault(route, dict.fromkeys(("found", "not_found", "unobserved"), 0))
            counts[status] += 1
        if starter is not None:
            first = READ_PATHS[route] if route is not None else "首次操作未记录"
            read_transitions[first, READ_STARTERS[starter]] += 1
        if copy_result is not None:
            copy_results[copy_result] += 1
            if copy_method is not None:
                counts = copy_methods.setdefault(copy_method, dict.fromkeys(READ_COPY_RESULTS, 0))
                counts[copy_result] += 1
        if item.get("found_start") is True:
            match = {True: "matched", False: "wrong_goal", None: "unobserved"}[item.get("starter_matches_goal")]
            starter_matches[match] += 1
        if "found_start" not in item:
            continue
        if not all(key in answers for key in READ_ANSWERS):
            continue
        scored_reads += 1
        for key, correct in answers.items():
            read_checks[key] += correct
        read_checks["found_start"] += item["found_start"]
        passed = item["found_start"] and all(answers.values())
        understood += passed
        viewport = "宽度未记录" if width is None else ("窄屏（小于 768 px）" if width < 768 else "宽屏（768 px 起）")
        counts = read_contexts.setdefault((READ_SURFACES[surface], viewport), {"scored": 0, "passed": 0})
        counts["scored"] += 1
        counts["passed"] += passed

    ready = first_action_observed = 0
    seven_day_eligible = finished = reported_incomplete = changes = good_changes = 0
    seven_day_late_reports = pending_seven_day_finished = 0
    completion_claims_pending = seven_day_completion_date_pending = 0
    revised_step_completions = dict.fromkeys(("on_time", "late", "window_open"), 0)
    outcomes_by_first_action = {
        status: dict.fromkeys(SEVEN_DAY_OUTCOMES, 0)
        for status in ("ready", "not_ready", "unobserved")
    }
    incomplete_progress = dict.fromkeys(INCOMPLETE_PROGRESS, 0)
    unscored_changes = change_participants = 0
    change_checks = {key: {"passed": 0, "failed": 0, "unobserved": 0} for key in CHANGE_SCORES}
    change_recovery = {"passed": 0, "failed": 0, "unverified": 0}
    changes_by_reason = {}
    channels, starters, shared_scenes = {}, {}, {}
    channel_engagement = {}
    app_versions = {}
    first_step_blocks = {}
    first_action_timing = {}
    version_changes = dict.fromkeys(("observed", "during_window", "completed_before",
                                    "completed_after", "completed_order_unknown"), 0)
    changes_around_switch = {key: {"observed": 0, "passed": 0}
                             for key in ("before", "after", "order_unknown")}
    starts = {}
    for item in trials:
        check_keys(item, ("id", "channel", "starter", "shared_scene", "platform", "app_version",
                          "started_on", "first_action", "first_action_observation", "finished_on",
                          "completion_reported_on", "completion_claimed_on", "revised_step_completion",
                          "no_completion_reported_on", "incomplete_progress",
                          "first_step_block", "cross_cohort_id_pending", "opening_version_change",
                          "change", "changes", "return"), "trial")
        channel = item.get("channel", "unspecified")
        if not isinstance(channel, str) or not re.fullmatch(r"[a-z0-9-]{1,32}", channel):
            raise ValueError("trial channel must be an anonymous label")
        starter = item.get("starter", "unspecified")
        if "starter" in item and starter not in TRIAL_STARTERS:
            raise ValueError("trial starter must name a supported file from STARTERS.tsv")
        shared_scene = item.get("shared_scene", "unspecified")
        if "shared_scene" in item and (not isinstance(shared_scene, str) or shared_scene not in SHARE_CARD_LABELS):
            raise ValueError("trial shared_scene must name a supported public share card")
        platform = item.get("platform", "")
        if "platform" in item and platform not in ("iOS", "iPadOS", "Android"):
            raise ValueError("trial platform must be iOS, iPadOS or Android")
        app_version = item.get("app_version", "")
        if "app_version" in item and (
            not isinstance(app_version, str) or not APP_VERSION.fullmatch(app_version)
        ):
            raise ValueError("trial app_version must be a numeric App version")
        flags = ("first_action", "cross_cohort_id_pending")
        check_flags({key: item[key] for key in flags if key in item}, flags, "trial")
        start = read_day(item.get("started_on"), "started_on")
        if start > as_of:
            raise ValueError("started_on is after as_of")
        starts[item["id"]] = start
        first_action_observed += "first_action" in item
        ready += item.get("first_action", False)
        timing = item.get("first_action_observation", {})
        if "first_action_observation" in item:
            check_keys(timing, ("response_round", "elapsed_seconds"), "first action observation")
            if not timing or item.get("first_action") is not True:
                raise ValueError("first action observation needs a qualified first action and at least one measurement")
            for key, minimum in (("response_round", 1), ("elapsed_seconds", 0)):
                if key in timing and (type(timing[key]) is not int or timing[key] < minimum):
                    raise ValueError(f"{key} must be an integer of at least {minimum}")
        if item.get("first_action") is True:
            first_action_timing.setdefault(starter, []).append(timing)
        due = start + timedelta(days=7)
        matured = due <= as_of
        seven_day_eligible += matured
        end = None
        if "finished_on" in item:
            end = read_day(item["finished_on"], "finished_on")
            if not start <= end <= as_of:
                raise ValueError("finished_on is outside the observed interval")
        if "revised_step_completion" in item:
            revision = item["revised_step_completion"]
            check_keys(revision, ("agreed_on", "same_day_order_verified"), "revised_step_completion")
            agreement_day = read_day(revision.get("agreed_on"), "revised_step_completion.agreed_on")
            if end is None or not start <= agreement_day <= end:
                raise ValueError("revised_step_completion requires a finish date and an agreement between start and finish")
            if agreement_day == end:
                if revision.get("same_day_order_verified") is not True:
                    raise ValueError("revised_step_completion requires verified agreement before action on the same day")
            elif "same_day_order_verified" in revision:
                raise ValueError("revised_step_completion.same_day_order_verified is only used on the same date")
            phase = "window_open" if not matured else "on_time" if end <= due else "late"
            revised_step_completions[phase] += 1
        switch_day = None
        if "opening_version_change" in item:
            switch_day, outcome = opening_version_change(item, start, due, end, as_of)
            version_changes["observed"] += 1
            version_changes["during_window"] += switch_day <= due
            if outcome is not None:
                version_changes[outcome] += 1
        if "completion_reported_on" in item:
            completed_report = read_day(item["completion_reported_on"], "completion_reported_on")
            if end is None or not end <= completed_report <= as_of:
                raise ValueError("completion_reported_on requires a finish date and must fall between finished_on and as_of")
            seven_day_late_reports += end <= due < completed_report
        date_pending = "completion_claimed_on" in item
        if date_pending:
            claimed = read_day(item["completion_claimed_on"], "completion_claimed_on")
            if end is not None or not start <= claimed <= as_of:
                raise ValueError("completion_claimed_on requires an unverified finish date and must fall between started_on and as_of")
            completion_claims_pending += 1

        reported_no_completion = "no_completion_reported_on" in item
        progress = item.get("incomplete_progress", "unknown")
        if "incomplete_progress" in item and (
            not reported_no_completion or not isinstance(progress, str) or progress not in INCOMPLETE_PROGRESS
        ):
            raise ValueError("incomplete_progress requires a dated non-completion report and a recognized status")
        if reported_no_completion:
            report_day = read_day(item["no_completion_reported_on"], "no_completion_reported_on")
            if not due <= report_day <= as_of:
                raise ValueError("no_completion_reported_on must fall between the seven-day cutoff and as_of")
            if end is not None and end <= due:
                raise ValueError("no_completion_reported_on conflicts with on-time completion")

        on_time = end is not None and end <= due
        if "first_step_block" in item:
            block = item["first_step_block"]
            if not isinstance(block, str) or block not in FIRST_STEP_BLOCKS:
                raise ValueError("unknown first_step_block")
            counts = first_step_blocks.setdefault(block, {"observed": 0, "later_finished_on_time": 0})
            counts["observed"] += 1
            counts["later_finished_on_time"] += on_time
        app_group = (platform, app_version)
        for groups, label in ((channels, channel), (starters, starter), (shared_scenes, shared_scene),
                              (app_versions, app_group)):
            counts = groups.setdefault(label, {"started": 0, "eligible": 0, "finished": 0})
            counts["started"] += 1
            counts["eligible"] += matured
            counts["finished"] += matured and on_time
        version_counts = app_versions[app_group]
        version_counts["ready"] = version_counts.get("ready", 0) + (item.get("first_action") is True)
        if matured:
            finished += on_time
            if on_time:
                outcome = "on_time"
            elif end is not None:
                outcome = "late"
            elif reported_no_completion:
                outcome = "incomplete"
            elif date_pending:
                outcome = "date_pending"
            else:
                outcome = "unreported"
            first_action = item.get("first_action")
            status = {True: "ready", False: "not_ready", None: "unobserved"}[first_action]
            outcomes_by_first_action[status][outcome] += 1
            if outcome in ("incomplete", "late"):
                reported_incomplete += 1
                incomplete_progress[progress] += 1
            elif outcome == "date_pending":
                seven_day_completion_date_pending += 1
        else:
            pending_seven_day_finished += on_time

        observed_changes = trial_changes(item, start, as_of)
        change_participants += bool(observed_changes)
        for observed_on, change, recovery, reason in observed_changes:
            changes += 1
            outcome = score_required_checks(change, CHANGE_SCORES)
            good_changes += outcome is True
            unscored_changes += outcome is None
            counts = changes_by_reason.setdefault(reason, {"passed": 0, "failed": 0, "unobserved": 0})
            counts[{True: "passed", False: "failed", None: "unobserved"}[outcome]] += 1
            if outcome is False:
                result = score_required_checks(recovery or {}, CHANGE_SCORES)
                change_recovery[{True: "passed", False: "failed", None: "unverified"}[result]] += 1
            if switch_day is not None:
                timing = "order_unknown"
                if observed_on is not None and observed_on != switch_day:
                    timing = "before" if observed_on < switch_day else "after"
                counts = changes_around_switch[timing]
                counts["observed"] += 1
                counts["passed"] += outcome is True
            for key, counts in change_checks.items():
                result = change.get(key)
                counts["passed"] += result is True
                counts["failed"] += result is False
                counts["unobserved"] += result is None

        return_matured = start + timedelta(days=8) <= as_of
        engagement = channel_engagement.setdefault(
            channel, {"ready": 0, "eligible": 0, "unprompted": 0, "prompted": 0, "prompt_unknown": 0}
        )
        engagement["ready"] += item.get("first_action") is True
        engagement["eligible"] += return_matured
        if "return" in item:
            back = item["return"]
            check_keys(back, ("day", "prompted"), "return")
            prompted = back.get("prompted")
            if prompted is not None:
                check_flags({"prompted": prompted}, ("prompted",), "return")
            day = read_day(back.get("day"), "return day")
            if not start <= day <= as_of:
                raise ValueError("return day is outside the observed interval")
            if return_matured and 6 <= (day - start).days <= 8:
                if prompted is None:
                    engagement["prompt_unknown"] += 1
                else:
                    engagement["prompted" if prompted else "unprompted"] += 1

    totals = {
        field: sum(counts[field] for counts in channel_engagement.values())
        for field in ("eligible", "unprompted", "prompted", "prompt_unknown")
    }
    return {
        "as_of": as_of.isoformat(),
        "candidate_commit": candidate_commit,
        "public_readme_commit": data.get("public_readme_commit"),
        "cold_read": ratio(understood, scored_reads),
        "cold_read_assisted": assisted_reads,
        "cold_read_incomplete": len(reads) - scored_reads - assisted_reads,
        "cold_read_checks": {key: ratio(correct, scored_reads) for key, correct in read_checks.items()},
        "cold_read_first_clicks": {label: read_paths[key] for key, label in READ_PATHS.items() if key in read_paths},
        "cold_read_routes_to_starter": [
            {"first": first, "starter": starter, "readers": count}
            for (first, starter), count in sorted(read_transitions.items())
        ],
        "cold_read_copy_attempts": copy_results,
        "cold_read_copy_methods": {label: copy_methods[key] for key, label in READ_COPY_METHODS.items() if key in copy_methods},
        "cold_read_starter_matches": starter_matches,
        "cold_read_contexts": [
            {"surface": surface, "viewport": viewport, **counts}
            for (surface, viewport), counts in sorted(read_contexts.items())
            if (surface, viewport) != ("页面未记录", "宽度未记录")
        ],
        "app_access": summarize_access(data["access_blocks"], starts, as_of) if "access_blocks" in data else None,
        "first_action": ratio(ready, len(trials)),
        "first_action_observed_not_ready": first_action_observed - ready,
        "first_action_unobserved": len(trials) - first_action_observed,
        "first_step_blocks": {
            FIRST_STEP_BLOCKS[block]: first_step_blocks[block] for block in FIRST_STEP_BLOCKS if block in first_step_blocks
        },
        "first_action_timing": summarize_first_action_timing([
            row for group in first_action_timing.values() for row in group
        ]),
        "first_action_timing_by_starter": {
            starter: summarize_first_action_timing(group) for starter, group in sorted(first_action_timing.items())
        },
        "seven_day_completion": ratio(finished, seven_day_eligible),
        "opening_version_changes": version_changes,
        "replanning_around_opening_version_change": {
            key: ratio(counts["passed"], counts["observed"])
            for key, counts in changes_around_switch.items()
        },
        "seven_day_outcomes_by_first_action": outcomes_by_first_action,
        "seven_day_late_reports": seven_day_late_reports,
        "revised_step_completions": revised_step_completions,
        "completion_claims_pending": completion_claims_pending,
        "seven_day_completion_date_pending": seven_day_completion_date_pending,
        "seven_day_reported_incomplete": reported_incomplete,
        "seven_day_incomplete_progress": {
            label: incomplete_progress[key] for key, label in INCOMPLETE_PROGRESS.items()
        },
        "seven_day_unreported": seven_day_eligible - finished - reported_incomplete - seven_day_completion_date_pending,
        "pending_seven_day_window": len(trials) - seven_day_eligible,
        "pending_seven_day_finished": pending_seven_day_finished,
        "seven_day_by_channel": summarize_groups(channels),
        "channel_engagement": {
            channel: {
                "first_action": ratio(counts["ready"], channels[channel]["started"]),
                "unprompted_return": ratio(counts["unprompted"], counts["eligible"]),
                "prompted_return": ratio(counts["prompted"], counts["eligible"]),
                "prompt_unknown_return": ratio(counts["prompt_unknown"], counts["eligible"]),
            } for channel, counts in sorted(channel_engagement.items())
        },
        "seven_day_by_starter": summarize_groups(starters),
        "seven_day_by_shared_scene": summarize_groups(shared_scenes),
        "seven_day_by_app": [
            {"platform": platform or None, "app_version": version or None,
             "first_action": ratio(counts["ready"], counts["started"]),
             "completion": ratio(counts["finished"], counts["eligible"])}
            for (platform, version), counts in sorted(app_versions.items())
        ],
        "replanning": ratio(good_changes, changes),
        "replanning_participants": change_participants,
        "replanning_unscored": unscored_changes,
        "replanning_recovery": change_recovery,
        "replanning_checks": change_checks,
        "replanning_by_reason": changes_by_reason,
        "unprompted_return": ratio(totals["unprompted"], totals["eligible"]),
        "prompted_return": ratio(totals["prompted"], totals["eligible"]),
        "prompt_unknown_return": ratio(totals["prompt_unknown"], totals["eligible"]),
        "matched_comparison": summarize_comparisons(data.get("comparisons", [])),
        "thresholds": {
            "cold_read": "public_readme_commit" in data and scored_reads >= 12 and 12 * understood >= 10 * scored_reads,
            "first_action": candidate_commit is not None and len(trials) >= 100 and 100 * ready >= 80 * len(trials),
            "seven_day_completion": (candidate_commit is not None and seven_day_eligible >= 100
                                     and 100 * finished >= 60 * seven_day_eligible),
            "replanning": candidate_commit is not None and changes >= 30 and 100 * good_changes >= 85 * changes,
        },
    }


def summarize_cumulative(sources):
    cohorts = {}
    participant_channels = {}
    first_completions = {}
    trial_rows = 0
    pending_rows = pending_completed_rows = 0
    for source in sources:
        report = summarize(source)
        cohort = source.get("cohort")
        if cohort is None or report["candidate_commit"] is None:
            raise ValueError("cumulative records need a cohort label and candidate commit")
        if cohort in cohorts:
            raise ValueError("supply only one authoritative snapshot for each cohort")
        cohorts[cohort] = {"as_of": report["as_of"], "candidate_commit": report["candidate_commit"]}
        for trial in source.get("trials", []):
            if trial.get("cross_cohort_id_pending"):
                pending_rows += 1
                pending_completed_rows += "finished_on" in trial
                continue
            trial_rows += 1
            participant = trial["id"]
            channels = participant_channels.setdefault(participant, set())
            channel = trial.get("channel", "unspecified")
            if channel != "unspecified":
                channels.add(channel)
            if "finished_on" in trial:
                end = trial["finished_on"]
                first_completions[participant] = min(end, first_completions.get(participant, end))

    by_channel = {}
    attribution_conflicts = 0
    for participant, channels in participant_channels.items():
        attribution_conflicts += len(channels) > 1
        channel = next(iter(channels)) if len(channels) == 1 else "unspecified"
        counts = by_channel.setdefault(channel, {"unique_started": 0, "unique_completed": 0})
        counts["unique_started"] += 1
        counts["unique_completed"] += participant in first_completions

    by_month = {}
    for end in first_completions.values():
        month = end[:7]
        by_month[month] = by_month.get(month, 0) + 1

    return {
        "cohorts": dict(sorted(cohorts.items())),
        "unique_started": len(participant_channels),
        "unique_completed": len(first_completions),
        "first_completions_by_month": dict(sorted(by_month.items())),
        "pending_cross_cohort_trial_rows": pending_rows,
        "pending_cross_cohort_completed_rows": pending_completed_rows,
        "duplicate_trial_rows": trial_rows - len(participant_channels),
        "attribution_conflicts": attribution_conflicts,
        "by_channel": dict(sorted(by_channel.items())),
    }


def candidate_evidence(observations, report, directory, *, checkout=None):
    candidate = report["candidate_commit"]
    public_readme = report["public_readme_commit"]
    if not candidate and (observations.get("trials") or observations.get("comparisons")):
        raise ValueError("App trial observations need their actual candidate_commit")
    if not public_readme and observations.get("cold_reads"):
        raise ValueError("cold-read observations need the actual public_readme_commit")
    verified_commit, starters = verify(directory, expected_commit=candidate,
                                       expected_public_readme_commit=public_readme, checkout=checkout)
    trials = observations.get("trials", [])
    recorded_starters = [row["starter"] for row in trials if "starter" in row]
    missing_starters = set(recorded_starters) - starters.keys()
    if missing_starters:
        raise ValueError(f"trial starters absent from the candidate manifest: {', '.join(sorted(missing_starters))}")
    runs = [run for run in read_catalog("self-tests.json")["runs"]
            if run["case_id"] == "S0" and run.get("candidate_commit") == verified_commit]
    try:
        self_tested_ids(runs, set())
    except AssertionError as exc:
        raise ValueError(f"invalid matching S0 record: {exc}") from exc
    evidence_counts = {source: dict.fromkeys(("通过", "未通过", "权限受限", "未测"), 0)
                       for source in REMINDER_TRIGGER_EVIDENCE}
    reminder_cutoffs = {source: {"not_seen_through": 0, "later_seen": 0}
                        for source in REMINDER_TRIGGER_EVIDENCE}
    early_events = {source: {"observed": 0, "later_confirmed": 0} for source in REMINDER_TRIGGER_EVIDENCE}
    for run in runs:
        for source, counts in evidence_counts.items():
            counts[run["checks"].get(source, "未测")] += 1
        observation = run.get("reminder_observation", {})
        for source in observation.get("not_seen_through", {}):
            reminder_cutoffs[source]["not_seen_through"] += 1
            reminder_cutoffs[source]["later_seen"] += run["checks"][source] == "通过"
        for source in observation.get("early", {}):
            early_events[source]["observed"] += 1
            early_events[source]["later_confirmed"] += run["checks"][source] == "通过"
    return {
        "candidate_commit": verified_commit,
        "cold_read_version_checked": public_readme is not None,
        "app_trial_version_checked": candidate is not None,
        "pinned_git_sources_checked": checkout is not None,
        "trials_with_recorded_starters": len(recorded_starters),
        "trials_without_recorded_starters": len(trials) - len(recorded_starters),
        "public_starter_matches_candidate": starters["xiaodou-start.txt"] == "identical",
        "same_candidate_native_runs": len(runs),
        "same_candidate_native_core_passes": sum(
            all(run["checks"][check] == "通过" for check in S0_CORE_FLOW) for run in runs
        ),
        "reminder_evidence": evidence_counts,
        "reminder_observation_cutoffs": reminder_cutoffs,
        "reminder_early_events": early_events,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("records", type=Path, nargs="+")
    parser.add_argument("--cumulative", action="store_true", help="Count unique people across cohort snapshots")
    parser.add_argument("--public-markdown", action="store_true", help="Render aggregate Markdown without private labels")
    parser.add_argument("--candidate-artifact", type=Path, help="Verify one cohort against an extracted S0 candidate artifact")
    parser.add_argument("--checkout", type=Path, help="Compare candidate starter text and pinned links with this Git checkout")
    args = parser.parse_args()
    if not args.cumulative and len(args.records) != 1:
        parser.error("supply one records file or use --cumulative")
    if args.cumulative and args.candidate_artifact is not None:
        parser.error("--candidate-artifact verifies one cohort, without --cumulative")
    if args.checkout is not None and args.candidate_artifact is None:
        parser.error("--checkout requires --candidate-artifact")
    try:
        sources = (json.loads(path.read_text(encoding="utf-8-sig")) for path in args.records)
        if args.cumulative:
            report = summarize_cumulative(sources)
        else:
            observations = next(sources)
            report = summarize(observations)
            if args.candidate_artifact is not None:
                report["candidate_evidence"] = candidate_evidence(observations, report, args.candidate_artifact,
                                                                  checkout=args.checkout)
    except (OSError, ValueError, TimeoutExpired) as exc:
        parser.exit(2, f"Invalid pilot data: {exc}\n")
    if args.public_markdown:
        render_report = render_cumulative if args.cumulative else render
        print(render_report(report), end="")
    else:
        print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
