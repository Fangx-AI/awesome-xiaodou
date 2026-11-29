"""Validate the source catalog and regenerate Markdown/CSV views (Python 3)."""
import csv
import json
import re
from collections import Counter
from datetime import date, datetime
from pathlib import Path

from build_life_plans import PLAN_STARTER_FILES

ROOT = Path(__file__).resolve().parents[1]
S0_CHECKS = {
    'opening': '开局',
    'replan': '门下退回与改案',
    'progress': '报进度',
    'withdrawal': '撤回后未创建',
    'expired_preview': '过期确认未创建',
    'reminder_preview': '确认前预览',
    'reminder_created': '确认后创建',
    'reminder_triggered': '实际触发',
    'reminder_execution': '任务执行记录',
    'reminder_app_notice': '小豆内提醒消息',
    'reminder_system_notice': '手机系统通知',
}
REMINDER_TRIGGER_EVIDENCE = ('reminder_execution', 'reminder_app_notice', 'reminder_system_notice')
REMINDER_APP_STATES = {'foreground': '小豆在前台', 'background': '小豆在后台', 'locked': '手机锁屏'}
S0_CORE_FLOW = ('opening', 'replan', 'progress', 'reminder_preview', 'reminder_created', 'reminder_triggered')
S0_REQUIRED_CHECKS = S0_CHECKS.keys() - {'expired_preview', *REMINDER_TRIGGER_EVIDENCE}
S0_STATUSES = {'通过', '未通过', '权限受限', '未测'}

def read(name):
    return json.loads((ROOT / 'data' / name).read_text(encoding='utf-8'))

def self_tested_ids(runs, known_ids):
    tested = set()
    pilot_evidence = set()
    pilot_reminders = set()
    for run in runs:
        case_id = run['case_id']
        assert case_id in known_ids or case_id == 'S0', 'unknown case ID in self-test record'
        date.fromisoformat(run['date'])
        assert run['client'] == '小豆 App' and run['version'].strip(), 'record the real App version'
        evidence = (ROOT / run['evidence_path']).resolve()
        register = ROOT / 'docs' / 'field-tests'
        reserved = {register / name for name in ('README.md', 'pilot-s0.md', 'pilot-observer.md', 'cold-read.md', 'seven-day.md')}
        assert evidence.is_relative_to(register) and evidence not in reserved and evidence.is_file(), 'add redacted evidence'
        if case_id == 'S0':
            assert evidence not in pilot_evidence, 'S0 runs require distinct evidence records'
            pilot_evidence.add(evidence)
            check_s0(run)
            if 'reminder_observation' in run:
                marker = run['reminder_observation']['preview']['marker']
                assert marker not in pilot_reminders, 'S0 runs require distinct reminder markers'
                pilot_reminders.add(marker)
        else:
            assert run['outcome'] in {'通过', '部分通过', '未通过', '权限受限'}, 'record an observed outcome'
            if case_id in PLAN_STARTER_FILES and 'candidate_commit' in run:
                commit = run['candidate_commit']
                assert isinstance(commit, str) and re.fullmatch(r'[0-9a-f]{40}', commit), 'plan evidence needs a full commit SHA'
            tested.add(case_id)
    return tested


def check_s0(run):
    assert run.get('platform') in {'iOS', 'iPadOS', 'Android'}, 'S0 requires the device platform'
    os_version = run.get('os_version')
    assert isinstance(os_version, str) and os_version.strip(), 'S0 requires the observed OS version'
    commit = run.get('candidate_commit')
    assert isinstance(commit, str) and re.fullmatch(r'[0-9a-f]{40}', commit), 'S0 requires a pinned candidate commit'
    checks = run.get('checks')
    assert isinstance(checks, dict) and S0_REQUIRED_CHECKS <= checks.keys() <= S0_CHECKS.keys(), 'record required S0 checks and use known keys'
    assert all(isinstance(status, str) and status in S0_STATUSES for status in checks.values()), 'unknown S0 check status'
    assert any(status != '未测' for status in checks.values()), 'S0 requires at least one observed result'
    assert checks['reminder_triggered'] != '通过' or checks['reminder_created'] == '通过', 'check the trigger against a confirmed task'
    trigger_evidence = [checks[name] for name in REMINDER_TRIGGER_EVIDENCE if name in checks]
    if '通过' in trigger_evidence:
        assert checks['reminder_triggered'] == '通过', 'record confirmed trigger evidence in the trigger result'
    else:
        assert checks['reminder_triggered'] != '通过', 'a passing trigger needs a confirmed execution record or delivery channel'
    if checks['reminder_triggered'] == '通过' or 'reminder_observation' in run:
        check_reminder_observation(run.get('reminder_observation'), checks)


def reminder_time(value):
    assert isinstance(value, str), 'reminder times need an ISO datetime and timezone'
    assert re.fullmatch(r'\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(?::\d{2})?(?:Z|[+-]\d{2}:\d{2})', value), (
        'reminder times need an ISO datetime and timezone'
    )
    try:
        return datetime.fromisoformat(value)
    except ValueError as exc:
        raise AssertionError('invalid reminder datetime') from exc


def reminder_channel_times(channel, marker):
    required = {'marker', 'observed_at'}
    assert isinstance(channel, dict) and required <= channel.keys() <= required | {'event_at'}, (
        'reminder channel needs a marker and observation time, with an optional event time'
    )
    assert channel['marker'] == marker, 'reminder channel must match the confirmed task marker'
    observed = reminder_time(channel['observed_at'])
    event = reminder_time(channel['event_at']) if 'event_at' in channel else None
    return observed, event


def check_reminder_observation(observation, checks):
    required = {'preview', 'task', 'trigger'}
    assert isinstance(observation, dict) and required <= observation.keys() <= required | {
        'notification_context', 'not_seen_through', 'early',
    }, (
        'reminder observation needs preview, task, and trigger evidence'
    )
    assert checks['reminder_preview'] == '通过' and checks['reminder_created'] == '通过', (
        'reminder observation needs a confirmed preview and task'
    )
    preview, task, trigger = (observation[key] for key in ('preview', 'task', 'trigger'))
    for item in (preview, task):
        assert isinstance(item, dict) and item.keys() == {'marker', 'scheduled_at'}, (
            'reminder preview and task need a marker and scheduled time'
        )
    marker = preview['marker']
    assert isinstance(marker, str) and re.fullmatch(r'S0-[A-Z0-9-]{1,24}', marker), 'use an anonymous S0 reminder marker'
    scheduled = reminder_time(preview['scheduled_at'])
    assert task['marker'] == marker and reminder_time(task['scheduled_at']) == scheduled, (
        'reminder task must match the preview marker and scheduled time'
    )
    if 'notification_context' in observation:
        context = observation['notification_context']
        assert isinstance(context, dict) and context and context.keys() <= {'app_state', 'notifications_allowed'}, (
            'invalid reminder notification context'
        )
        if 'app_state' in context:
            state = context['app_state']
            assert isinstance(state, str) and state in REMINDER_APP_STATES, 'invalid reminder app state'
        if 'notifications_allowed' in context:
            assert type(context['notifications_allowed']) is bool, 'reminder notification permission must be boolean'
    passed_channels = {key for key in REMINDER_TRIGGER_EVIDENCE if checks.get(key) == '通过'}
    assert isinstance(trigger, dict) and trigger.keys() == passed_channels, 'record each passing reminder channel once'
    for channel in trigger.values():
        observed, event = reminder_channel_times(channel, marker)
        assert observed >= scheduled, 'reminder observation precedes the scheduled time'
        if event is not None:
            assert scheduled <= event <= observed, 'reminder event time must be between the scheduled and observed times'
    early = observation.get('early', {})
    assert isinstance(early, dict) and early.keys() <= set(REMINDER_TRIGGER_EVIDENCE), 'unknown early reminder channel'
    for key, channel in early.items():
        assert checks.get(key) in {'通过', '未通过'}, 'record the observed status of an early reminder channel'
        observed, event = reminder_channel_times(channel, marker)
        assert event is None or event <= observed, 'early event time follows its observation'
        assert (event or observed) < scheduled, 'early evidence must precede the scheduled time'
        if key in trigger:
            assert 'event_at' in trigger[key], 'later evidence in the same channel needs a source event time'
    if early and trigger:
        assert any('event_at' in channel for channel in trigger.values()), 'a pass after early evidence needs a separate source event time'
    missed = observation.get('not_seen_through', {})
    assert isinstance(missed, dict) and missed.keys() <= set(REMINDER_TRIGGER_EVIDENCE), 'unknown reminder observation channel'
    for key, channel in missed.items():
        assert checks.get(key) in {'通过', '未通过'}, 'record an observed reminder channel before its no-notice cutoff'
        assert isinstance(channel, dict) and channel.keys() == {'marker', 'until_at'}, (
            'a no-notice cutoff needs a marker and observation time'
        )
        assert channel['marker'] == marker, 'no-notice cutoff must match the task marker'
        until = reminder_time(channel['until_at'])
        assert until >= scheduled, 'no-notice cutoff precedes the scheduled time'
        if key in trigger:
            assert until < reminder_time(trigger[key]['observed_at']), 'no-notice cutoff must precede the eventual observation'


def reminder_timing(observation):
    scheduled = reminder_time(observation['preview']['scheduled_at'])
    context = observation.get('notification_context', {})
    if context:
        state = REMINDER_APP_STATES.get(context.get('app_state'), 'App 状态待核')
        permission = {True: '系统通知权限已允许', False: '系统通知权限未允许'}.get(
            context.get('notifications_allowed'), '系统通知权限待核'
        )
        yield f'约定时刻：{state}，{permission}'
    for key in REMINDER_TRIGGER_EVIDENCE:
        if early := observation.get('early', {}).get(key):
            observed = reminder_time(early['observed_at'])
            event = reminder_time(early['event_at']) if 'event_at' in early else None
            seconds = int((scheduled - (event or observed)).total_seconds())
            evidence = '来源显示' if event is not None else '首次核对到'
            timing = f'{S0_CHECKS[key]}，提前 {seconds} 秒（{evidence}）'
            if event is not None:
                checked = int((observed - scheduled).total_seconds())
                relative = f'约定前 {-checked} 秒' if checked < 0 else f'约定后 {checked} 秒'
                timing += f'，{relative}核对到'
            yield timing
        if missed := observation.get('not_seen_through', {}).get(key):
            seconds = int((reminder_time(missed['until_at']) - scheduled).total_seconds())
            yield f'{S0_CHECKS[key]}，截至约定后 {seconds} 秒未核对到'
        channel = observation['trigger'].get(key)
        if channel is None:
            continue
        checked_seconds = int((reminder_time(channel['observed_at']) - scheduled).total_seconds())
        event_text = '来源时刻待核'
        if 'event_at' in channel:
            event_seconds = int((reminder_time(channel['event_at']) - scheduled).total_seconds())
            event_text = f'来源显示为约定后 {event_seconds} 秒'
        yield f'{S0_CHECKS[key]}，{event_text}，约定后 {checked_seconds} 秒核对到'

def build():
    cases = read('playbooks.json')
    sources = read('sources.json')
    external = read('external-tests.json')['tests']
    source_ids = {s['id'] for s in sources}
    case_ids = {c['id'] for c in cases}
    runs = read('self-tests.json')['runs']
    tested = self_tested_ids(runs, case_ids | {'G01', 'H01'} | PLAN_STARTER_FILES.keys())
    assert len(source_ids) == len(sources), 'duplicate source ID'
    assert len({c['id'] for c in cases}) == len(cases), 'duplicate case ID'
    assert len({c['path'] for c in cases}) == len(cases), 'duplicate case file'
    assert len({t['id'] for t in external}) == len(external), 'duplicate external ID'
    for c in cases:
        assert c['sources'] and set(c['sources']) <= source_ids, c['id']
        assert (ROOT / c['path']).is_file(), c['path']
        assert c['self_tested'] == (c['id'] in tested), 'self_tested must match the evidence register'
    assert {c['path'] for c in cases} == {str(p.relative_to(ROOT)).replace('\\', '/') for p in (ROOT / 'playbooks').glob('*.md')}
    counts = Counter(c['category'] for c in cases)
    lines = ['# 小豆玩法目录', '', f'**{len(cases)} 个小豆玩法**', '',
             '[回到首页](../README.md) · [最新线索](radar.md) · [下载 CSV](../data/playbooks.csv) · [来源登记](source-ledger.md)', '']
    latest = sorted(cases, key=lambda case: int(case['id']), reverse=True)[:3]
    if latest:
        lines += ['## 最近收录', '']
        lines += [f"- [{case['title']}](../{case['path']})" for case in latest]
        lines += ['']
    if counts:
        lines += [' · '.join(f'[{category}](#{category})' for category in counts), '']
    lines += [f'已登记真机试用：{len(tested & case_ids)} 个目录场景。 [查看结果](field-tests/README.md)', '']
    for category in counts:
        lines += [f'## {category}', '', '| 编号 | 玩法 | 证据状态 | 来源 |', '| --- | --- | --- | --- |']
        for c in cases:
            if c['category'] == category:
                evidence = c['evidence'] + ('，另有[真机记录](field-tests/README.md)' if c['self_tested'] else '')
                lines.append(f"| {c['id']} | [{c['title']}](../{c['path']}) | {evidence} | {', '.join(c['sources'])} |")
        lines.append('')
    (ROOT / 'docs/catalog.md').write_text('\n'.join(lines), encoding='utf-8')
    with (ROOT / 'data/playbooks.csv').open('w', encoding='utf-8-sig', newline='') as f:
        w = csv.writer(f, lineterminator='\n')
        w.writerow(['id', 'title', 'category', 'evidence', 'sources', 'self_tested', 'path'])
        for c in cases:
            w.writerow([c['id'], c['title'], c['category'], c['evidence'], ';'.join(c['sources']), c['self_tested'], c['path']])
    checked = max(s['checked'] for s in sources)
    lines = ['# 来源登记表', '', f'最近来源核对：{checked}。访问方式见下表。', '', '| ID | 作者或项目 | 访问方式 | 支持范围与限制 |', '| --- | --- | --- | --- |']
    for s in sources:
        mirror = f" [读取页面]({s['mirror']})" if s.get('mirror') else ''
        lines.append(f"| {s['id']} | [{s['author']}]({s['url']}) | {s['access']}{mirror} | {s['note']} |")
    (ROOT / 'docs/source-ledger.md').write_text('\n'.join(lines) + '\n', encoding='utf-8')
    lines = ['# 外部项目的 100 项待实测用例索引', '', '作者：[wowowuyun-boop/awesome-xiaodou contributors](https://github.com/wowowuyun-boop/awesome-xiaodou)。', '',
             '来源：[原始案例目录](https://github.com/wowowuyun-boop/awesome-xiaodou/blob/main/cases/README.md)。许可：[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)。材料按现状提供，不作保证。', '',
             '修改说明：提取原编号、分类、标题，添加统一状态和跳转链接；未复制验收正文。所有条目均为待实测假设，与本库玩法有交集，不能直接加总。详细测法请访问原库。', '']
    for category in dict.fromkeys(t['category'] for t in external):
        lines += [f'## {category}', '', '| 编号 | 测试主题 | 状态 |', '| --- | --- | --- |']
        for t in external:
            if t['category'] == category:
                lines.append(f"| [{t['id']}]({t['source']}) | {t['title']} | 待实测 |")
        lines.append('')
    (ROOT / 'docs/external-tests.md').write_text('\n'.join(lines), encoding='utf-8')
    lines = ['# 小豆 App 真机结果', '', f'已登记 **{len(runs)} 次**真机试用。', '',
             '[已核对的下载入口](../install.md#下载和开通) · '
             '[真机演练](https://github.com/Fangx-AI/awesome-xiaodou/blob/codex/s0-pilot/docs/field-tests/pilot-s0.md) · '
             '[提交真机结果](https://github.com/Fangx-AI/awesome-xiaodou/issues/new?template=s0-pilot.yml) · '
             '[本地回放](../prompt-quality.md#30-个计划开局回归)', '',
             '[用同一套任务对比两种模式](replan-comparison.md)。公开自助对照先用于排查问题；'
             '核对试用版本和两组材料后，再纳入正式对照汇总。', '']
    pilot = [run for run in runs if run['case_id'] == 'S0']
    other = [run for run in runs if run['case_id'] != 'S0']
    tested_plans = tested & PLAN_STARTER_FILES.keys()
    core_results = [all(run['checks'][name] == '通过' for name in S0_CORE_FLOW) for run in pilot]
    core_summary = (f'S0 核心流程在 **{sum(core_results)}/{len(pilot)} 轮**中同轮通过。'
                    if pilot else 'S0 核心流程暂无真机记录。')
    lines += [
        core_summary + '每轮核对开局、门下改案、报进度，以及提醒预览、确认后创建和实际到点。',
        '',
        '撤回、预览过期、任务执行记录和两种通知渠道各列实际观察。S0 还需要首次读者测试及发布回归。 '
        '[验收条件](https://github.com/Fangx-AI/awesome-xiaodou/blob/codex/s0-pilot/docs/Outcome-Roadmap-2026.md#阶段目标与放行条件)',
        '',
        f'已有 **{len(tested_plans)}/{len(PLAN_STARTER_FILES)} 个**生活计划登记真机结果。 '
        '[查看计划目录](../../skills/xiaodou-skill/references/life-plans/README.md#选一个你想做的计划)',
        '',
    ]
    if pilot:
        lines += ['## S0 真机演练', '', '| 日期 | 系统与 App 版本 | 候选 | 核心流程 | 对话结果 | 提醒结果 | 证据 |',
                  '| --- | --- | --- | --- | --- | --- | --- |']
        for run, core_passed in zip(pilot, core_results, strict=True):
            evidence = Path(run['evidence_path']).relative_to('docs/field-tests').as_posix()
            commit = run['candidate_commit']
            candidate = f'[{commit[:7]}](https://github.com/Fangx-AI/awesome-xiaodou/tree/{commit})'
            checks = run['checks']
            conversation = '、'.join(f'{S0_CHECKS[name]}{checks[name]}' for name in ('opening', 'replan', 'progress'))
            reminder = '、'.join(f"{S0_CHECKS[name]}{checks.get(name, '未测')}" for name in
                                 ('reminder_preview', 'withdrawal', 'expired_preview', 'reminder_created',
                                  'reminder_triggered', *REMINDER_TRIGGER_EVIDENCE))
            environment = f"{run['platform']} {run['os_version']} / 小豆 {run['version']}"
            core = '同轮通过' if core_passed else '尚未全通过'
            lines.append(f"| {run['date']} | {environment} | {candidate} | {core} | {conversation} | {reminder} | [查看记录]({evidence}) |")
        lines.append('')
        for run in pilot:
            if 'reminder_observation' in run:
                timing = list(reminder_timing(run['reminder_observation']))
                if timing:
                    evidence = Path(run['evidence_path']).relative_to('docs/field-tests').as_posix()
                    lines.extend([f"[查看脱敏时间记录]({evidence}) · {' · '.join(timing)}", ''])
    if other:
        if pilot:
            lines += ['## 玩法试用', '']
        lines += ['| 日期 | 场景 | App 版本 | 结果 | 脱敏证据 |', '| --- | --- | --- | --- | --- |']
        for run in other:
            evidence = Path(run['evidence_path']).relative_to('docs/field-tests').as_posix()
            case = run['case_id']
            if case in PLAN_STARTER_FILES and run.get('candidate_commit'):
                path = PLAN_STARTER_FILES[case].name
                case = f"[{case} 开局](https://github.com/Fangx-AI/awesome-xiaodou/blob/{run['candidate_commit']}/prompts/life-plans/{path})"
            lines.append(f"| {run['date']} | {case} | {run['version']} | {run['outcome']} | [查看记录]({evidence}) |")
        lines.append('')
    lines.extend([
        '<a name="report-an-issue"></a>', '', '## 按遇到的问题回报', '',
        '- **找不到、打不开、进不了对话或发不出消息**。告诉我们最后走到了哪一步、看到哪个提示。 '
        '[回报下载和开通卡点](https://github.com/Fangx-AI/awesome-xiaodou/issues/new?template=app-access.yml)',
        '- **发出开局却没回复、小豆答偏、改期漏了进度、确认后操作失败**。写一句原来要办什么、预期和实际结果。'
        '提醒没响时，可以补小豆对话、任务卡或手机通知里分别看到了什么。 '
        '[回报小豆的回复或操作](https://github.com/Fangx-AI/awesome-xiaodou/issues/new?template=prompt-feedback.yml)',
        '- **想记录做到了哪一步**，或者想补一次新的计划变动。第一次可以登记，后来回原帖更新。 '
        '[回报实际进展](seven-day.md#向项目回报试用)', '',
        'GitHub 表单需要登录，帖子会公开显示账号。用概括后的内容就够了。有人带你试用时，也可以直接告诉观察者。',
    ])
    (ROOT / 'docs/field-tests').mkdir(exist_ok=True)
    (ROOT / 'docs/field-tests/README.md').write_text('\n'.join(lines) + '\n', encoding='utf-8')
    print(json.dumps({'playbooks':len(cases), 'source_records':len(sources), 'external_tests':len(external), 'categories':dict(counts)}, ensure_ascii=True))

if __name__ == '__main__':
    build()
