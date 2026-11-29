"""Render publishable aggregate trial evidence, without participant-level material."""

PUBLIC_CHANNEL_LABELS = {
    "github": "GitHub",
    "community": "社区",
    "referral": "朋友推荐",
    "unspecified": "来源待核",
}
CHANGE_REASON_LABELS = {
    "time": "时间或截止",
    "budget": "预算",
    "resources": "材料、设备或协作条件",
    "scope": "目标、范围或完成标准",
    "other": "多项同时变化或其他原因",
    "unrecorded": "原因待核",
}
SHARE_CARD_LABELS = {
    "weight": "制定减肥计划",
    "fitness": "健身",
    "reading": "自律阅读",
    "english": "学英语",
    "study-abroad": "留学",
    "twenty-minutes": "只有二十分钟",
    "weekly-review": "每周回顾",
}
REPOSITORY = "https://github.com/Fangx-AI/awesome-xiaodou"
ACCESS_STAGE_LABELS = {
    "find": "搜不到独立 App",
    "install": "无法下载或安装",
    "launch": "已安装但打不开",
    "login": "已打开但无法登录",
    "activate": "已登录但无法开通",
    "send": "已开通但发不出第一条消息",
    "other": "其他或不确定",
}
ACCESS_SURFACE_LABELS = {
    "store_app": "手机应用商店",
    "store_web": "商店网页",
    "product_web": "小豆官网",
    "xiaodou_app": "小豆独立 App",
    "unknown": "位置待核",
}
INVITE_STATUS_LABELS = {
    "no_code": "手头没有邀请码",
    "waitlisted": "已加入等候名单",
    "rejected": "邀请码已用、无效或过期",
    "rate_limited": "验证次数受限",
    "other": "其他开通提示",
    "unknown": "开通原因待核",
}


def fraction(metric):
    n, total = metric["numerator"], metric["denominator"]
    value = metric["percent"]
    return f"{n}/{total}（{value:g}%）" if value is not None else "暂无可评分样本"


def signed(value, unit):
    return f"{value:+g} {unit}" if value is not None else "—"


def pair_line(label, result):
    counts = (f"皇帝模式 {result['emperor_only']}，普通小豆 {result['regular_only']}，"
              f"都通过 {result['both']}，都未通过 {result['neither']}")
    coverage = f"{result['pairs']} 可评分，{result['unscored_pairs']} 无法配对"
    return f"| {label} | {coverage} | {counts} | {signed(result['emperor_minus_regular_pp'], '个百分点')} |"


def second_start_line(counts):
    return (f"第二轮已开始 {counts['started']} 人，未开始 {counts['not_started']} 人，"
            f"启动情况未知 {counts['unknown']} 人。")


def comparison_lines(result):
    follow_up = result["follow_up_questions"]
    delta = signed(follow_up["emperor_minus_regular_mean"], "个")
    return [
        "| 指标 | 配对样本 | 各组通过情况 | 皇帝模式与普通小豆的差 |",
        "| --- | --- | --- | --- |",
        pair_line("拿到可做的第一步", result["outcomes"]["first_action"]),
        pair_line("在约定窗口内实际完成第一步", result["outcomes"]["finished_first_action"]),
        pair_line("计划变了仍能继续", result["outcomes"]["replan"]),
        pair_line("保留已完成", result["replan_checks"]["preserved"]),
        pair_line("只改相关事项", result["replan_checks"]["affected_only"]),
        pair_line("给出可做的下一步", result["replan_checks"]["replan_actionable"]),
        "",
        f"追问数有 {follow_up['pairs']} 个完整配对，{follow_up['unscored_pairs']} 个无法配对，"
        f"每人平均追问数之差为 {delta}。首步通过情况见上表。",
        "",
    ]


def access_lines(result):
    lines = ["## 发出开局前卡在哪里", ""]
    if not result["people"]:
        return [*lines, "本批已登记的此类卡点为 0。", ""]
    lines.extend([
        "| 步骤 | 报告人数 | 已确认恢复 | 后来发出开局 |",
        "| --- | ---: | ---: | ---: |",
    ])
    for stage, counts in result["by_stage"].items():
        if counts["reported"]:
            lines.append(f"| {ACCESS_STAGE_LABELS[stage]} | {counts['reported']} | "
                         f"{counts['recovered']} | {counts['started_trial']} |")
    surfaces = "，".join(f"{ACCESS_SURFACE_LABELS[key]} {count} 人"
                        for key, count in result["by_surface"].items() if count)
    lines.extend(["", f"提示位置包括 {surfaces}。每人记录开局前最后一个已确认的卡点。"])
    invite = result.get("by_invite_status", {})
    if any(counts["reported"] for counts in invite.values()):
        lines.extend(["", "| 开通页看到的情况 | 报告人数 | 已确认恢复 | 后来发出开局 |",
                      "| --- | ---: | ---: | ---: |"])
        for status, counts in invite.items():
            if counts["reported"]:
                lines.append(f"| {INVITE_STATUS_LABELS[status]} | {counts['reported']} | "
                             f"{counts['recovered']} | {counts['started_trial']} |")
        lines.append("")
    return [*lines, "七天完成率从已发出开局并走完观察窗口的人数计算。", ""]


def checkpoint_lines(report):
    thresholds = report["thresholds"]
    evidence = report.get("candidate_evidence")
    cold = report["cold_read"]
    finished = report["seven_day_completion"]
    changes = report["replanning"]
    screenings = report["matched_comparison"]["same_app_version_screened"]["outcomes"]

    def measurement(key, metric, version):
        result = fraction(metric)
        if not metric["denominator"]:
            return result
        if not version:
            return f"{result}。观察版本待登记"
        status = "达到门槛" if thresholds[key] else "未达门槛"
        return f"{result}。按登记数据{status}"

    if evidence is None:
        native = "尚未随本报告核对候选包和真机记录"
    else:
        native = (f"{evidence['same_candidate_native_core_passes']} 轮完成核心流程，"
                  f"同一候选共登记 {evidence['same_candidate_native_runs']} 轮")

    return [
        "## 阶段证据速览", "",
        "| 阶段 | 验收项 | 本批观察 |",
        "| --- | --- | --- |",
        f"| S0 | 首页冷读（至少 12 人，至少 10/12 通过） | "
        f"{measurement('cold_read', cold, report['public_readme_commit'])} |",
        f"| S0 | 同一候选版的真机开局、回报、改案和原生操作 | {native} |",
        f"| S1 | 至少 100 人开局（七天完成率以已到期样本统计） | "
        f"开局 {report['first_action']['denominator']} 人，已到期 {finished['denominator']} 人 |",
        f"| S1 | 七天内完成首步（至少 100 人到期，至少 60% 完成） | "
        f"{measurement('seven_day_completion', finished, report['candidate_commit'])} |",
        f"| S1 | 改案（至少 30 次，至少 85% 保留进展且能继续） | "
        f"{measurement('replanning', changes, report['candidate_commit'])} |",
        f"| S1 | 普通小豆与皇帝模式（同版本且已筛查对话沿用） | "
        f"首步 {screenings['first_action']['pairs']} 对，实际完成 {screenings['finished_first_action']['pairs']} 对，"
        f"改案 {screenings['replan']['pairs']} 对可评分 |",
        "",
        "此表汇总批次记录。阶段验收还需复核试用者资格和版本，公布经核验的兼容范围及脱敏对照结果。", "",
    ]


def render(report):
    lines = ["# 小豆七天试用汇总", "", f"统计截至 {report['as_of']}。", ""]
    for key, label, path in (("candidate_commit", "试用候选版本", ""),
                             ("public_readme_commit", "首页冷读固定版本", "#readme")):
        if commit := report[key]:
            lines.append(f"- [{label} {commit[:7]}]({REPOSITORY}/tree/{commit}{path})")
    if lines[-1]:
        lines.append("")
    lines.extend(checkpoint_lines(report))
    if evidence := report.get("candidate_evidence"):
        commit = evidence["candidate_commit"]
        cold_read = "与包内声明一致" if evidence["cold_read_version_checked"] else "未登记"
        app_trial = "与包内声明一致" if evidence["app_trial_version_checked"] else "未登记"
        provenance = "已对照固定 Git 提交中的开局和链接" if evidence["pinned_git_sources_checked"] else "已核对包内校验值和固定链接格式"
        starter = "一致" if evidence["public_starter_matches_candidate"] else "未确认一致"
        lines.extend([
            "## 版本与真机记录", "",
            f"{provenance}。冷读首页提交{cold_read}，App 试用候选提交{app_trial}。"
            f"公开通用开局和候选通用开局{starter}。 [核对的候选提交 {commit[:7]}]({REPOSITORY}/tree/{commit})", "",
        ])
        if evidence["trials_with_recorded_starters"] or evidence["trials_without_recorded_starters"]:
            lines.extend([f"七天试用中，已记录开局文件且在包内核对到 {evidence['trials_with_recorded_starters']} 人，"
                          f"开局文件未记录 {evidence['trials_without_recorded_starters']} 人。", ""])
        lines.extend([f"同一候选版本已有 {evidence['same_candidate_native_runs']} 轮真机登记，"
                      f"其中 {evidence['same_candidate_native_core_passes']} 轮在同一次演练通过核心流程。", ""])
        if evidence["same_candidate_native_runs"]:
            channels = (("reminder_execution", "任务执行记录"), ("reminder_app_notice", "小豆内消息"),
                        ("reminder_system_notice", "手机系统通知"))
            lines.extend([
                "| 到点证据 | 确认 | 未通过 | 权限受限 | 未测 |",
                "| --- | ---: | ---: | ---: | ---: |",
            ])
            for channel, label in channels:
                counts = evidence["reminder_evidence"][channel]
                lines.append(f"| {label} | {counts['通过']} | {counts['未通过']} | "
                             f"{counts['权限受限']} | {counts['未测']} |")
            lines.append("")
            cutoffs = evidence.get("reminder_observation_cutoffs", {})
            early_events = evidence.get("reminder_early_events", {})
            for channel, label in channels:
                early = early_events.get(channel)
                if early and early["observed"]:
                    lines.append(f"- {label}有 {early['observed']} 轮记录到提前事件，"
                                 f"其中 {early['later_confirmed']} 轮在同一渠道另核对到约定时刻起的记录。")
                counts = cutoffs.get(channel)
                if counts and counts["not_seen_through"]:
                    lines.append(f"- {label}有 {counts['not_seen_through']} 轮在各自记录的截止时刻仍未核对到，"
                                 f"其中 {counts['later_seen']} 轮后来核对到同一条。")
            if lines[-1]:
                lines.append("")
    if (access := report.get("app_access")) is not None:
        lines.extend(access_lines(access))
    started = report["first_action"]["denominator"]
    unreported = report["seven_day_unreported"]
    incomplete = report["seven_day_reported_incomplete"]
    pending = report["pending_seven_day_window"]
    date_pending = report.get("seven_day_completion_date_pending", 0)
    claimed = report.get("completion_claims_pending", 0)
    pending_text = f"另有 {date_pending} 人称已做完，实际日期待核。" if date_pending else ""
    lines.extend([
        "## 从开局到完成", "",
        "| 观察项 | 汇总 |",
        "| --- | --- |",
        f"| 首页冷读 | {fraction(report['cold_read'])} |",
        f"| 已确认发出开局 | {started} 人 |",
        f"| 拿到可做的第一步 | {fraction(report['first_action'])} |",
        f"| 七天内实际完成第一步（已到期） | {fraction(report['seven_day_completion'])} |",
        f"| 改案保留进度且能继续 | {fraction(report['replanning'])} |",
        f"| 第 6–8 天主动回访 | {fraction(report['unprompted_return'])} |",
        f"| 第 6–8 天提醒后回访 | {fraction(report['prompted_return'])} |",
        f"| 第 6–8 天已回访，是否经提醒待核 | {fraction(report['prompt_unknown_return'])} |",
        "",
        f"开局后，{report['first_action_observed_not_ready']} 人已观察到未拿到合格首步，"
        f"{report['first_action_unobserved']} 人的首步情况尚未核对。",
        f"七天窗口还有 {pending} 人未到期。已到期者中，{unreported} 人未回报，"
        f"{incomplete} 人明确到期未完成或到期后才完成。"
        f"{pending_text}"
        f"未到期者已有 {report['pending_seven_day_finished']} 人确认做完第一步，到期后并入完成率。",
        f"已确认到期后补报、实际按时完成的有 {report.get('seven_day_late_reports', 0)} 人。",
        "",
    ])
    if claimed > date_pending:
        lines.extend([f"共收到 {claimed} 条完成日期待核的回报。日期核实后再更新完成数。", ""])
    revised = report.get("revised_step_completions", {})
    if any(revised.values()):
        lines.extend([
            f"已核对先约定新标准、再完成的首步中，七天内完成且已到期 {revised['on_time']} 人，"
            f"到期后完成 {revised['late']} 人，尚未到期但已完成 {revised['window_open']} 人。"
            "这些人已计入对应的整体结果。", "",
        ])
    version_changes = report.get("opening_version_changes", {})
    if version_changes.get("observed"):
        lines.extend([
            "### 试用中更换开局版本", "",
            f"有 {version_changes['observed']} 人确认更换开局版本，其中 {version_changes['during_window']} 人在七天内更换。",
            f"在已走完七天窗口且按时完成的换版者中，换版前完成 {version_changes['completed_before']} 人，"
            f"换版后完成 {version_changes['completed_after']} 人，同日先后待核 {version_changes['completed_order_unknown']} 人。",
            "以上依据已核对的换版记录。整体完成率仍按首次开局日期汇总。", "",
        ])
        replanning = report.get("replanning_around_opening_version_change", {})
        if any(metric["denominator"] for metric in replanning.values()):
            lines.extend([
                f"有换版记录的用户，其改案保真情况为换版前 {fraction(replanning['before'])}，"
                f"换版后 {fraction(replanning['after'])}，顺序待核 {fraction(replanning['order_unknown'])}。"
                "同日或未记日期的改案归入顺序待核。", "",
            ])
    outcomes = report["seven_day_outcomes_by_first_action"]
    if report["seven_day_completion"]["denominator"]:
        lines.extend([
            "### 拿到首步后做完了吗", "",
            "仅列已走完七天观察窗口的人。首步是否合格按首次会话记录，完成按核对后的实际日期记录。", "",
            "| 首次会话 | 已到期 | 七天内完成 | 七天后完成 | 确认未完成 | 完成日期待核 | 未回报 |",
            "| --- | ---: | ---: | ---: | ---: | ---: | ---: |",
        ])
        for status, label in (("ready", "拿到可做的第一步"), ("not_ready", "未拿到可做的第一步"),
                              ("unobserved", "首步情况待核")):
            row = outcomes[status]
            if total := sum(row.values()):
                lines.append(f"| {label} | {total} | {row['on_time']} | {row['late']} | "
                             f"{row['incomplete']} | {row['date_pending']} | {row['unreported']} |")
        lines.append("")
    if report["cold_read_first_clicks"]:
        lines.extend([
            "### 首次读者从哪里开始", "",
            "| 第一处 | 找到开局 | 未找到 | 后续未观察 |",
            "| --- | ---: | ---: | ---: |",
        ])
        for label, result in report["cold_read_first_clicks"].items():
            lines.append(f"| {label} | {result['found']} | {result['not_found']} | {result['unobserved']} |")
        lines.extend(["", "仅统计观察者未提示时的首次操作。", ""])
    if routes := report.get("cold_read_routes_to_starter"):
        lines.extend([
            "### 首次读者最后找到了哪种开局", "",
            "| 第一次操作 | 最后找到的开局 | 人数 |",
            "| --- | --- | ---: |",
        ])
        for row in routes:
            lines.append(f"| {row['first']} | {row['starter']} | {row['readers']} |")
        lines.extend(["", "仅列未经提示、已核对到具体开局类型的观察。", ""])
    copied = report["cold_read_copy_attempts"]
    if report["cold_read_contexts"]:
        lines.extend([
            "### 首次读者使用的页面与宽度", "",
            "| 页面 | 浏览器宽度 | 已评分 | 通过 |",
            "| --- | --- | ---: | ---: |",
        ])
        for row in report["cold_read_contexts"]:
            lines.append(f"| {row['surface']} | {row['viewport']} | {row['scored']} | {row['passed']} |")
        lines.extend(["", "仅列至少知道页面或宽度、且完成未提示评分的观察。", ""])
    if any(copied.values()):
        lines.extend([
            f"主动尝试复制开局时，复制到全文 {copied['copied']} 人，"
            f"只复制到一部分 {copied.get('partial', 0)} 人，复制卡住 {copied['blocked']} 人。", "",
        ])
    methods = report.get("cold_read_copy_methods", {})
    if methods:
        lines.extend(["| 已记录的复制方法 | 全文 | 部分 | 卡住 |", "| --- | ---: | ---: | ---: |"])
        for method, counts in methods.items():
            lines.append(f"| {method} | {counts['copied']} | {counts['partial']} | {counts['blocked']} |")
        lines.append("")
    matches = report["cold_read_starter_matches"]
    if matches["matched"] or matches["wrong_goal"]:
        lines.extend([
            f"独立找到开局的读者中，找到适合原目标的开局 {matches['matched']} 人，"
            f"选了不适用的开局 {matches['wrong_goal']} 人，是否适用待核 {matches['unobserved']} 人。", "",
        ])
    if incomplete:
        progress = "，".join(
            f"{label} {count} 人" for label, count in report["seven_day_incomplete_progress"].items()
        )
        lines.extend([f"截至七天窗口结束的进展：{progress}。", ""])
    if report["first_step_blocks"]:
        lines.extend([
            "### 首步卡点", "",
            "| 最先确认的卡点 | 人数 | 后来在七天内做完 |",
            "| --- | ---: | ---: |",
        ])
        for label, counts in report["first_step_blocks"].items():
            lines.append(f"| {label} | {counts['observed']} | {counts['later_finished_on_time']} |")
        lines.extend(["", "每位参与者记一个已核对的卡点，暂未回报的情况留空。", ""])
    if report["seven_day_by_app"]:
        lines.extend([
            "### 按开局时的 App 版本查看", "",
            "| 系统 | 小豆版本 | 拿到可做的第一步 | 七天内完成（已到期） |",
            "| --- | --- | --- | --- |",
        ])
        for group in report["seven_day_by_app"]:
            lines.append(f"| {group['platform'] or '待核'} | {group['app_version'] or '待核'} | "
                         f"{fraction(group['first_action'])} | {fraction(group['completion'])} |")
        lines.extend(["", "同版本的不同系统分别列出。人数和目标可能不同，分组用于定位兼容问题。", ""])
    public_channels = report["channel_engagement"].keys() & PUBLIC_CHANNEL_LABELS.keys()
    if public_channels:
        lines.extend([
            "### 按首次获知渠道查看", "",
            "| 渠道 | 已开局 | 拿到可做的第一步 | 七天内完成 | 主动回访 | 提醒后回访 | 已回访，提醒待核 |",
            "| --- | ---: | --- | --- | --- | --- | --- |",
        ])
        for channel in sorted(public_channels):
            engagement = report["channel_engagement"][channel]
            counts = report["seven_day_by_channel"][channel]
            label = PUBLIC_CHANNEL_LABELS[channel]
            lines.append(
                f"| {label} | {counts['started']} | {fraction(engagement['first_action'])} | "
                f"{fraction(counts['completion'])} | {fraction(engagement['unprompted_return'])} | "
                f"{fraction(engagement['prompted_return'])} | {fraction(engagement['prompt_unknown_return'])} |"
            )
        lines.extend([
            "", "首步以已开局人数为分母。七天完成和第 6–8 天回访分别用已走完整个观察窗口的人数。",
            "自定义渠道保留在总体统计中，公开报告只列预设类别。", "",
        ])
    shared = report.get("seven_day_by_shared_scene", {})
    reported_cards = shared.keys() & SHARE_CARD_LABELS.keys()
    if reported_cards:
        lines.extend(["### 按用户自报的分享卡查看", "", "| 分享卡 | 已开局 | 七天内完成 |", "| --- | ---: | ---: |"])
        for card, label in SHARE_CARD_LABELS.items():
            if card in reported_cards:
                counts = shared[card]
                lines.append(f"| {label} | {counts['started']} | {fraction(counts['completion'])} |")
        lines.extend(["", "分享卡由试用者自行报告。完成比分母限已走完七天观察窗口的用户。", ""])
    lines.extend([
        "## 真实计划变动", "",
        f"共确认 {report['replanning_participants']} 人的 {report['replanning']['denominator']} 次变动。"
        f"三项都通过的有 {report['replanning']['numerator']} 次，另有 "
        f"{report['replanning_unscored']} 次因材料不足尚无法判定，保留在分母。", "",
        "| 改案核对项 | 通过 | 失败 | 未观察 |",
        "| --- | ---: | ---: | ---: |",
    ])
    for key, label in (("preserved", "保留已完成"), ("affected_only", "只改受影响的安排"),
                       ("actionable", "给出可执行的下一步")):
        counts = report["replanning_checks"][key]
        lines.append(f"| {label} | {counts['passed']} | {counts['failed']} | {counts['unobserved']} |")
    recovery = report.get("replanning_recovery", {})
    if any(recovery.values()):
        lines.extend([
            "", f"首次改案确认有误的 {sum(recovery.values())} 次中，补充后核对通过 {recovery['passed']} 次，"
            f"仍有误 {recovery['failed']} 次，后续待核 {recovery['unverified']} 次。",
            "同一次变动沿用原编号，改案保真率按首次实际方案评分。",
        ])
    by_reason = report.get("replanning_by_reason", {})
    if any(key != "unrecorded" for key in by_reason):
        lines.extend([
            "", "### 哪些变化需要更多帮助", "",
            "| 主要变化 | 改案通过 | 失败 | 未观察 |",
            "| --- | ---: | ---: | ---: |",
        ])
        for key, label in CHANGE_REASON_LABELS.items():
            if key in by_reason:
                counts = by_reason[key]
                lines.append(f"| {label} | {counts['passed']} | {counts['failed']} | {counts['unobserved']} |")
    lines.extend([
        "",
        "## 普通小豆与皇帝模式", "",
    ])
    compared = report["matched_comparison"]
    if not compared["enrolled"]:
        return "\n".join([*lines, "暂无真实配对结果。", ""])
    counts = compared["carryover_counts"]
    versions = compared["app_version_counts"]
    scenarios = "、".join(f"{label} {count} 人" for label, count in compared["scenario_counts"].items())
    lines.extend([
        f"共登记 {compared['enrolled']} 人开始第一轮。{second_start_line(compared['second_start_counts'])}场景分布为 {scenarios}。",
        f"两轮核对为同一 App 版本 {versions['matched']} 人，版本不同 {versions['different']} 人，"
        f"版本资料不全 {versions['unknown']} 人。",
        f"两段对话核对后，{counts['none']} 人未发现具体内容沿用，"
        f"{counts['first_action']} 人在首步前发现沿用，{counts['replan']} 人在改案时发现沿用，"
        f"{counts['unknown']} 人尚未核对。样本数小或顺序结果不一致时，暂不判断哪个模式更好。", "",
        "### 同一 App 版本且已筛查对话沿用", "",
    ])
    if compared["same_app_version_screened"]["enrolled"]:
        lines.extend(comparison_lines(compared["same_app_version_screened"]))
    else:
        lines.extend(["暂无同时核对过两轮 App 版本与对话沿用的配对。", ""])
    lines.extend(["### 同一 App 版本的对照", ""])
    if versions["matched"]:
        lines.extend(comparison_lines(compared["same_app_version"]))
    else:
        lines.extend(["暂无两轮都核对过同一 App 版本的记录。", ""])
    lines.extend([
        "### 全样本观察", "", *comparison_lines(compared),
        "### 已核对对话沿用的样本", "",
        "把首步前已受影响的配对留在全样本。到改案才发现沿用的配对，在这里保留首步评分。", "",
        *comparison_lines(compared["carryover_screened"]),
    ])
    for arm, label in (("regular", "先试普通小豆"), ("emperor", "先试皇帝模式")):
        order = compared["by_order"][arm]
        lines.extend([f"### {label}（{order['enrolled']} 人）", "", second_start_line(order["second_start_counts"]),
                      f"两轮 App 版本一致的有 {order['app_version_counts']['matched']} 人。", "",
                      *comparison_lines(order),
                      "**已核对对话沿用的样本**", "", *comparison_lines(order["carryover_screened"])])
    return "\n".join(lines)


def render_cumulative(report):
    snapshots = list(report["cohorts"].values())
    days = sorted({snapshot["as_of"] for snapshot in snapshots})
    commits = sorted({snapshot["candidate_commit"] for snapshot in snapshots})
    coverage = f"各批统计截止日期从 {days[0]} 到 {days[-1]}。" if days else "暂无快照。"
    lines = [
        "# 小豆累计首步完成", "",
        f"汇总 {len(snapshots)} 批有效快照。{coverage}", "",
        f"- 已核验发出开局 **{report['unique_started']:,} 人**",
        f"- 已核验实际完成第一步 **{report['unique_completed']:,} 人**",
        f"- 跨批去重扣除 {report['duplicate_trial_rows']:,} 条重复试用记录", "",
        "每人最多计一次。超过七天后完成的也计入这里。各批七天完成率以该批报告为准。", "",
        "## 按实际完成月份", "",
    ]
    if report["first_completions_by_month"]:
        lines.extend(["| 完成月份 | 首次完成人数 |", "| --- | ---: |"])
        for month, count in report["first_completions_by_month"].items():
            lines.append(f"| {month} | {count:,} |")
        lines.extend(["", "补报和更正按核验后的实际完成日期归入对应月份。", ""])
    else:
        lines.extend(["暂无已核验的首步完成。", ""])

    if report["by_channel"]:
        lines.extend(["## 按渠道", "", "| 渠道 | 已开局 | 已完成首步 |", "| --- | ---: | ---: |"])
        other_started = other_completed = 0
        for channel, counts in report["by_channel"].items():
            started, completed = counts["unique_started"], counts["unique_completed"]
            if channel in PUBLIC_CHANNEL_LABELS:
                lines.append(f"| {PUBLIC_CHANNEL_LABELS[channel]} | {started:,} | {completed:,} |")
            else:
                other_started += started
                other_completed += completed
        if other_started:
            lines.append(f"| 其他渠道 | {other_started:,} | {other_completed:,} |")
        lines.extend(["", f"{report['attribution_conflicts']:,} 人的渠道记录互相冲突，暂计在「来源待核」。", ""])

    lines.extend([
        "## 核验范围", "",
        f"另有 {report['pending_cross_cohort_trial_rows']:,} 条试用记录的跨批编号待核，"
        f"其中 {report['pending_cross_cohort_completed_rows']:,} 条已有完成记录。这些记录暂未计入累计。", "",
    ])
    if commits:
        lines.extend(["本次汇总采用的候选版本", ""])
        lines.extend(f"- [{commit[:7]}]({REPOSITORY}/tree/{commit})" for commit in commits)
        lines.append("")
    return "\n".join(lines)
