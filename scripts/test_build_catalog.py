import json
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from zipfile import ZipFile

import build_catalog
from build_life_plans import ONLINE_PROMPTS, PLAN_INDEX, app_pack_files, copy_packs, packaged_plan_index
from build_skill import write_zip


class FieldTestCatalogTest(unittest.TestCase):
    def setUp(self):
        self.record = {
            'case_id': 'S0',
            'date': '2000-01-01',
            'client': '小豆 App',
            'version': 'test-app',
            'platform': 'iOS',
            'os_version': 'test-os',
            'candidate_commit': 'a' * 40,
            'checks': dict.fromkeys(build_catalog.S0_REQUIRED_CHECKS, '未测'),
        }
        self.record['checks']['opening'] = '通过'

    def add_reminder_observation(self, record, marker='S0-T03'):
        record['checks']['reminder_preview'] = '通过'
        schedule = {'marker': marker, 'scheduled_at': '2000-01-01T09:00+08:00'}
        record['reminder_observation'] = {
            'preview': schedule.copy(),
            'task': {**schedule, 'scheduled_at': '2000-01-01T01:00Z'},
            'trigger': {
                key: {'marker': marker, 'observed_at': '2000-01-01T09:00:10+08:00'}
                for key in build_catalog.REMINDER_TRIGGER_EVIDENCE if record['checks'].get(key) == '通过'
            },
        }

    def test_trigger_requires_confirmed_creation(self):
        self.record['checks']['reminder_triggered'] = '通过'
        with self.assertRaisesRegex(AssertionError, 'confirmed task'):
            build_catalog.check_s0(self.record)
        self.record['checks']['reminder_created'] = '通过'
        with self.assertRaisesRegex(AssertionError, 'confirmed execution record or delivery channel'):
            build_catalog.check_s0(self.record)
        self.record['checks']['reminder_execution'] = '通过'
        with self.assertRaisesRegex(AssertionError, 'reminder observation needs'):
            build_catalog.check_s0(self.record)
        self.add_reminder_observation(self.record)
        build_catalog.check_s0(self.record)

    def test_unknown_check_is_rejected(self):
        self.record['checks']['unexpected'] = '通过'
        with self.assertRaisesRegex(AssertionError, 'known keys'):
            build_catalog.check_s0(self.record)

    def test_confirmed_notice_requires_matching_trigger_result(self):
        self.record['checks'].update(reminder_created='通过', reminder_app_notice='通过',
                                     reminder_system_notice='权限受限')
        with self.assertRaisesRegex(AssertionError, 'record confirmed trigger evidence'):
            build_catalog.check_s0(self.record)
        self.record['checks']['reminder_triggered'] = '通过'
        self.add_reminder_observation(self.record)
        build_catalog.check_s0(self.record)

    def test_trigger_cannot_pass_when_explicit_notification_checks_do_not_confirm_delivery(self):
        self.record['checks'].update(reminder_created='通过', reminder_triggered='通过')
        for app_status, system_status in (('未通过', '权限受限'), ('未测', '未测'), ('未通过', '未通过')):
            with self.subTest(app_status=app_status, system_status=system_status):
                self.record['checks'].update(reminder_app_notice=app_status, reminder_system_notice=system_status)
                with self.assertRaisesRegex(AssertionError, 'confirmed execution record or delivery channel'):
                    build_catalog.check_s0(self.record)
        self.record['checks']['reminder_system_notice'] = '通过'
        self.add_reminder_observation(self.record)
        build_catalog.check_s0(self.record)

    def test_execution_can_confirm_trigger_without_claiming_notification_delivery(self):
        checks = self.record['checks']
        checks.update(reminder_execution='通过', reminder_app_notice='未通过', reminder_system_notice='权限受限')
        with self.assertRaisesRegex(AssertionError, 'record confirmed trigger evidence'):
            build_catalog.check_s0(self.record)
        checks['reminder_triggered'] = '通过'
        with self.assertRaisesRegex(AssertionError, 'confirmed task'):
            build_catalog.check_s0(self.record)
        checks['reminder_created'] = '通过'
        self.add_reminder_observation(self.record)
        build_catalog.check_s0(self.record)
        checks['reminder_execution'] = '未测'
        with self.assertRaisesRegex(AssertionError, 'confirmed execution record'):
            build_catalog.check_s0(self.record)

    def test_trigger_evidence_needs_the_same_task_at_the_expected_time(self):
        self.record['checks'].update(reminder_created='通过', reminder_triggered='通过', reminder_app_notice='通过')
        for section, key, value, reason in (
            ('task', 'marker', 'S0-OLD-03', 'task must match'),
            ('task', 'scheduled_at', '2000-01-01T09:01+08:00', 'task must match'),
            ('trigger', 'marker', 'S0-OLD-03', 'channel must match'),
            ('trigger', 'observed_at', '2000-01-01T08:58+08:00', 'precedes the scheduled time'),
            ('trigger', 'event_at', '2000-01-01T00:59:59Z', 'between the scheduled and observed times'),
            ('trigger', 'event_at', '2000-01-01T01:00:11Z', 'between the scheduled and observed times'),
            ('trigger', 'observed_at', '2000-01-01T09:00', 'and timezone'),
        ):
            with self.subTest(section=section, key=key, value=value):
                self.add_reminder_observation(self.record)
                entry = self.record['reminder_observation'][section]
                if section == 'trigger':
                    entry = entry['reminder_app_notice']
                entry[key] = value
                with self.assertRaisesRegex(AssertionError, reason):
                    build_catalog.check_s0(self.record)

    def test_reminder_cutoff_preserves_an_earlier_no_notice_and_later_delivery(self):
        self.record['checks'].update(reminder_created='通过', reminder_triggered='通过', reminder_app_notice='通过',
                                     reminder_system_notice='未通过')
        self.add_reminder_observation(self.record)
        observation = self.record['reminder_observation']
        missed = {'marker': 'S0-T03', 'until_at': '2000-01-01T01:00:05Z'}
        observation['not_seen_through'] = {
            'reminder_app_notice': missed.copy(),
            'reminder_system_notice': {**missed, 'until_at': '2000-01-01T01:05Z'},
        }
        build_catalog.check_s0(self.record)
        timing = list(build_catalog.reminder_timing(observation))
        self.assertIn('小豆内提醒消息，截至约定后 5 秒未核对到', timing)
        self.assertIn('小豆内提醒消息，来源时刻待核，约定后 10 秒核对到', timing)
        self.assertIn('手机系统通知，截至约定后 300 秒未核对到', timing)
        for key, value, error in (
            ('marker', 'S0-OLD', 'cutoff must match'),
            ('until_at', '2000-01-01T00:59:59Z', 'precedes the scheduled time'),
            ('until_at', '2000-01-01T01:00:10Z', 'must precede the eventual observation'),
        ):
            with self.subTest(key=key, value=value), self.assertRaisesRegex(AssertionError, error):
                observation['not_seen_through']['reminder_app_notice'] = {**missed, key: value}
                build_catalog.check_s0(self.record)
        observation['not_seen_through'] = {'reminder_system_notice': missed}
        self.record['checks']['reminder_system_notice'] = '权限受限'
        with self.assertRaisesRegex(AssertionError, 'observed reminder channel'):
            build_catalog.check_s0(self.record)

    def test_s0_cannot_count_one_reminder_for_two_runs(self):
        self.record['checks'].update(reminder_created='通过', reminder_triggered='通过', reminder_app_notice='通过')
        self.add_reminder_observation(self.record)
        with tempfile.TemporaryDirectory() as temp:
            register = Path(temp) / 'docs/field-tests'
            register.mkdir(parents=True)
            records = []
            for name in ('first', 'second'):
                evidence = register / f'{name}.md'
                evidence.write_text('Synthetic duplicate reminder test', encoding='utf-8')
                records.append({**self.record, 'evidence_path': evidence.relative_to(temp).as_posix()})
            with patch.object(build_catalog, 'ROOT', Path(temp)):
                with self.assertRaisesRegex(AssertionError, 'distinct reminder markers'):
                    build_catalog.self_tested_ids(records, set())

    def test_early_notice_can_be_reported_without_counting_as_an_on_time_trigger(self):
        checks = self.record['checks']
        checks.update(reminder_created='通过', reminder_triggered='未通过', reminder_system_notice='未通过')
        self.add_reminder_observation(self.record)
        observation = self.record['reminder_observation']
        observation['early'] = {
            'reminder_system_notice': {'marker': 'S0-T03', 'observed_at': '2000-01-01T08:58:30+08:00'},
        }
        build_catalog.check_s0(self.record)
        self.assertEqual(list(build_catalog.reminder_timing(observation)), ['手机系统通知，提前 90 秒（首次核对到）'])
        checks['reminder_triggered'] = '通过'
        with self.assertRaisesRegex(AssertionError, 'passing trigger needs'):
            build_catalog.check_s0(self.record)

    def test_later_notice_needs_distinct_source_time_when_the_same_channel_was_early(self):
        checks = self.record['checks']
        checks.update(reminder_created='通过', reminder_triggered='通过', reminder_app_notice='通过')
        self.add_reminder_observation(self.record)
        observation = self.record['reminder_observation']
        early = {'marker': 'S0-T03', 'observed_at': '2000-01-01T01:00:02Z', 'event_at': '2000-01-01T00:59:30Z'}
        observation['early'] = {'reminder_app_notice': early}
        with self.assertRaisesRegex(AssertionError, 'same channel needs'):
            build_catalog.check_s0(self.record)
        observation['trigger']['reminder_app_notice']['event_at'] = '2000-01-01T01:00:06Z'
        build_catalog.check_s0(self.record)
        self.assertEqual(list(build_catalog.reminder_timing(observation)), [
            '小豆内提醒消息，提前 30 秒（来源显示），约定后 2 秒核对到',
            '小豆内提醒消息，来源显示为约定后 6 秒，约定后 10 秒核对到',
        ])
        for key, value, error in (
            ('event_at', '2000-01-01T01:00:00Z', 'early evidence must precede'),
            ('event_at', '2000-01-01T01:00:03Z', 'follows its observation'),
            ('marker', 'S0-OTHER', 'channel must match'),
        ):
            with self.subTest(key=key, value=value):
                observation['early']['reminder_app_notice'] = {**early, key: value}
                with self.assertRaisesRegex(AssertionError, error):
                    build_catalog.check_s0(self.record)

    def test_later_seen_in_another_channel_does_not_resolve_early_evidence_without_a_source_time(self):
        checks = self.record['checks']
        checks.update(reminder_created='通过', reminder_triggered='通过', reminder_app_notice='通过',
                      reminder_system_notice='未通过')
        self.add_reminder_observation(self.record)
        observation = self.record['reminder_observation']
        observation['early'] = {
            'reminder_system_notice': {'marker': 'S0-T03', 'observed_at': '2000-01-01T00:59:59Z'},
        }
        with self.assertRaisesRegex(AssertionError, 'pass after early evidence needs'):
            build_catalog.check_s0(self.record)
        observation['trigger']['reminder_app_notice']['event_at'] = '2000-01-01T01:00:00Z'
        build_catalog.check_s0(self.record)

    def test_public_page_accepts_legacy_and_expiry_reports(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            for name in ('data', 'playbooks'):
                shutil.copytree(build_catalog.ROOT / name, root / name)
            register = root / 'docs/field-tests'
            register.mkdir(parents=True)
            runs = []
            for name, checks in (
                ('legacy', {**self.record['checks'], 'replan': '通过', 'progress': '通过'}),
                ('expiry', {**self.record['checks'], 'expired_preview': '通过', 'reminder_preview': '通过'}),
                ('app-only', {**self.record['checks'], 'reminder_created': '通过', 'reminder_triggered': '通过',
                              'reminder_app_notice': '通过', 'reminder_system_notice': '权限受限'}),
                ('execution-only', {**self.record['checks'], 'reminder_created': '通过', 'reminder_triggered': '通过',
                                    'reminder_execution': '通过', 'reminder_app_notice': '未通过',
                                    'reminder_system_notice': '权限受限'}),
            ):
                evidence = register / f'{name}.md'
                evidence.write_text('Synthetic regression fixture', encoding='utf-8')
                run = {**self.record, 'checks': checks,
                       'evidence_path': evidence.relative_to(root).as_posix()}
                if checks['reminder_triggered'] == '通过':
                    self.add_reminder_observation(run, f'S0-{name.upper()}')
                if name == 'app-only':
                    run['reminder_observation']['notification_context'] = {
                        'app_state': 'locked', 'notifications_allowed': False,
                    }
                if name == 'execution-only':
                    run['reminder_observation']['trigger']['reminder_execution']['event_at'] = '2000-01-01T01:00:04Z'
                runs.append(run)
            (root / 'data/self-tests.json').write_text(
                json.dumps({'runs': runs}), encoding='utf-8')
            with patch.object(build_catalog, 'ROOT', root), patch('builtins.print'):
                build_catalog.build()
            page = (register / 'README.md').read_text(encoding='utf-8')
            self.assertIn('已登记 **4 次**', page)
            self.assertIn('过期确认未创建未测', page)
            self.assertIn('过期确认未创建通过', page)
            self.assertIn('小豆内提醒消息通过、手机系统通知权限受限', page)
            self.assertIn('任务执行记录通过、小豆内提醒消息未通过、手机系统通知权限受限', page)
            self.assertIn('小豆内提醒消息，来源时刻待核，约定后 10 秒核对到', page)
            self.assertIn('约定时刻：手机锁屏，系统通知权限未允许', page)
            self.assertIn('任务执行记录，来源显示为约定后 4 秒，约定后 10 秒核对到', page)
            self.assertIn('?template=s0-pilot.yml', page)
            self.assertIn('**0/4 轮**', page)
            self.assertEqual(page.count('| 尚未全通过 |'), 4)

            runs[2]['checks'].update(dict.fromkeys(build_catalog.S0_CORE_FLOW, '通过'))
            (root / 'data/self-tests.json').write_text(json.dumps({'runs': runs}), encoding='utf-8')
            with patch.object(build_catalog, 'ROOT', root), patch('builtins.print'):
                build_catalog.build()
            page = (register / 'README.md').read_text(encoding='utf-8')
            self.assertIn('**1/4 轮**', page)
            self.assertEqual(page.count('| 同轮通过 |'), 1)

    def test_notification_context_rejects_invalid_values(self):
        self.record['checks'].update({'reminder_preview': '通过', 'reminder_created': '通过',
                                      'reminder_triggered': '通过', 'reminder_app_notice': '通过'})
        self.add_reminder_observation(self.record)
        observation = self.record['reminder_observation']
        for context, error in (({'app_state': 'somewhere'}, 'invalid reminder app state'),
                               ({'notifications_allowed': 0}, 'permission must be boolean'),
                               ({'private_detail': 'example'}, 'invalid reminder notification context')):
            with self.subTest(context=context), self.assertRaisesRegex(AssertionError, error):
                build_catalog.check_reminder_observation({**observation, 'notification_context': context}, self.record['checks'])


    def test_plan_evidence_uses_pinned_links_and_keeps_community_counts_separate(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            for name in ('data', 'playbooks'):
                shutil.copytree(build_catalog.ROOT / name, root / name)
            register = root / 'docs/field-tests'
            register.mkdir(parents=True)
            evidence = register / 'example-plan.md'
            evidence.write_text('Synthetic regression fixture', encoding='utf-8')
            record = {
                'case_id': 'P01', 'client': '小豆 App', 'version': 'test-app', 'date': '2000-01-01',
                'outcome': '部分通过', 'candidate_commit': 'a' * 40,
                'evidence_path': evidence.relative_to(root).as_posix(),
            }
            (root / 'data/self-tests.json').write_text(json.dumps({'runs': [record]}), encoding='utf-8')
            with patch.object(build_catalog, 'ROOT', root), patch('builtins.print'):
                build_catalog.build()
                with self.assertRaisesRegex(AssertionError, 'full commit SHA'):
                    build_catalog.self_tested_ids([{**record, 'candidate_commit': 'main'}], {'P01'})
                with self.assertRaisesRegex(AssertionError, 'unknown case ID'):
                    build_catalog.self_tested_ids([{**record, 'case_id': 'P31'}], {'P01'})
            page = (register / 'README.md').read_text(encoding='utf-8')
            self.assertIn('**1/30 个**', page)
            self.assertIn(f"[P01 开局](https://github.com/Fangx-AI/awesome-xiaodou/blob/{'a' * 40}/prompts/life-plans/p01.txt)", page)
            self.assertIn('部分通过', page)
            catalog = (root / 'docs/catalog.md').read_text(encoding='utf-8')
            self.assertIn('已登记真机试用：0 个目录场景', catalog)


class ArchiveBuildTest(unittest.TestCase):
    def test_plan_links_follow_the_source_commit_in_both_archives(self):
        commit = "a" * 40
        prefix = f"https://github.com/Fangx-AI/awesome-xiaodou/blob/{commit}/prompts/"
        index = packaged_plan_index(commit)
        public_index = PLAN_INDEX.read_text(encoding='utf-8')
        self.assertEqual(index.count(prefix), public_index.count(ONLINE_PROMPTS))
        self.assertNotIn(ONLINE_PROMPTS, index)
        self.assertIn(prefix + 'xiaodou-general-short-start.md#通用短开局', index)
        self.assertIn(f"[纯文本]({prefix}life-plans/p15.txt)", index)
        self.assertIn("[流程与依据](career.md#p15--求职投递与跟进)", index)
        self.assertIn(prefix + "life-plans/career.md#p15--求职投递与跟进", index)
        guide = app_pack_files(copy_packs(), commit)["先读这里.txt"]
        self.assertIn(prefix + "life-plans/scenes.md", guide)
        self.assertNotIn("/blob/main/prompts/", guide)

    def test_archive_is_stable_and_preserves_utf8(self):
        with tempfile.TemporaryDirectory() as temp:
            first = Path(temp) / 'first.zip'
            second = Path(temp) / 'second.zip'
            files = {'先读这里.txt': '小豆\n', 'SKILL.md': b'# Skill\n'}

            write_zip(first, files)
            write_zip(second, dict(reversed(list(files.items()))))

            self.assertEqual(first.read_bytes(), second.read_bytes())
            with ZipFile(first) as bundle:
                self.assertEqual(bundle.namelist(), sorted(files))
                self.assertEqual(bundle.read('先读这里.txt'), '小豆\n'.encode('utf-8'))
                for entry in bundle.infolist():
                    self.assertEqual(entry.date_time, (1980, 1, 1, 0, 0, 0))
                    self.assertEqual(entry.external_attr >> 16, 0o100644)


if __name__ == '__main__':
    unittest.main()
