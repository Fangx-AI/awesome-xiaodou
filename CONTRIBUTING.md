# 贡献指南

谢谢你分享小豆的真实使用经验！失败、限制和失效记录同样有用。

## 提交方式

- **有玩法想分享**　用一句话说你让小豆做了什么、后来怎么样。看到别人分享时可以附上原帖。 [分享一个玩法](https://github.com/Fangx-AI/awesome-xiaodou/issues/new?template=submit-playbook.yml)
- **下载、登录或邀请码卡住**　先看[下载和开通](docs/install.md#下载和开通)，还需要帮助时[回报卡住的步骤](https://github.com/Fangx-AI/awesome-xiaodou/issues/new?template=app-access.yml)。
- **小豆已经回话，但没按预期接着做**　[反馈小豆回复或操作](https://github.com/Fangx-AI/awesome-xiaodou/issues/new?template=prompt-feedback.yml)，一句话说明你想办什么、实际发生了什么。
- **想回报一件事做到了哪**　发过开局就能[登记第一步](docs/field-tests/seven-day.md#向项目回报试用)，以后有进展回原帖补一句。
- **仓库里有过期或错误内容**　附上对应页面和核对依据。 [报告过期或错误](https://github.com/Fangx-AI/awesome-xiaodou/issues/new?template=correction.yml)

### 想直接整理成仓库条目

1. 搜索现有玩法和 Issue，避免重复。
2. 复制 `templates/playbook.md` 到 `playbooks/`。
3. 同步更新 `data/playbooks.json` 和 README 的玩法数量。新增来源登记到 `data/sources.json`。优先提供原帖，只有聚合或镜像时说明访问方式及缺失证据。
4. 运行 `python scripts/build_catalog.py`，提交生成的目录、来源表和 CSV。外部待测用例保留在独立表中，不与玩法数相加。
5. 更新提示词后，运行 `python scripts/build_skill.py <输出目录>`，提交更新后的提示词库和整包文本。每个玩法的可复制指令使用一个 `text` 代码块。
6. 发布时从对应主分支提交的成功构建下载 `xiaodou-release-<完整提交号>`。包里有两份 ZIP、通用短开局和其余纯文本附件。按 `SHA256SUMS` 核对附件，再用同一提交打标签。本地可用 `python scripts/stage_release.py <空输出目录>` 生成同一组文件。

使用相同的源文件字节、Python 和压缩库时，两次构建的 ZIP 校验值一致。复建发布包时，向构建脚本传入该版本的完整提交号，供小豆开局包标记来源。

## 收录要求

- 明确是“小豆”中的体验，不把豆包主应用能力直接推定为小豆能力。
- 标明依据类型和验证状态；转载的体验标记“第三方实测报道”或“作者体验分享”；只有亲自操作并提供环境与结果证据，才能提交为“本项目真机实测”。
- 记录测试日期、系统、应用版本、所需连接和套餐条件；未知项写“未知”。
- 提供可以复制的完整指令和实际结果；如果失败，请写明失败在哪一步。
- 截图或录屏隐去私人号码、地址、账号信息和他人消息。
- 原创说明优先，引用外部案例保留作者和来源，不整篇搬运。
- 仅有想法的条目先进入 Issue，标记“创意待验证”。

维护者会核对资料及证据后更新状态。旧玩法失效时保留记录，注明失效日期及版本。

## 登记小豆 App 真机结果

只想回报一次结果，可以用[公开反馈表](https://github.com/Fangx-AI/awesome-xiaodou/issues/new?template=prompt-feedback.yml)。请写明复现需要的开局和实际回复。若涉及外部操作，分别记录是否看到本次操作的回执，以及后来有没有收到提醒、日历有没有出现对应事件、或收件箱有没有收到邮件。只观察到创建回执时，把实际触发或送达标为未核对。

在 `docs/field-tests/` 中添加脱敏 Markdown，写下实际输入、输出、回执或观察结果。然后在 `data/self-tests.json` 添加 `case_id`、`date`（YYYY-MM-DD）、`client`（小豆 App）、`version`、`outcome`（通过、部分通过、未通过、权限受限之一）和 `evidence_path`（相对仓库路径）。目录内的玩法同步将 `self_tested` 设为 true，再运行目录生成器。G01 和 H01 直接登记，不用改目录数据。

[30 个生活计划](skills/xiaodou-skill/references/life-plans/README.md#选一个你想做的计划)按 P01–P30 登记，无须改社区玩法目录。能定位试用开局的提交时，填完整的 `candidate_commit`，登记页会附上该版本的纯文本开局。没有完整提交号时，仍可在证据里保留当时的链接或发行版本。

跑完「今晚只剩五分钟」后，用 `case_id: S0` 登记，沿用日期、客户端、App 版本和脱敏证据路径。再填写 `platform`、`os_version`、候选工件的完整 `candidate_commit` 和下表的 `checks`，逐项填「通过」「未通过」「权限受限」或「未测」。过期确认一项可选。S0 以逐项结果展示，省略汇总 `outcome`。每次演练单独留一份证据，实际触发需与已确认创建的同一条提醒对应。

| 字段 | 核对的结果 |
| --- | --- |
| `opening` | 一条开局消息收到可做的首步 |
| `replan` | 说明原计划为何退回，保留第一句并按五分钟重排 |
| `progress` | 保留已完成和卡点，给出下次从哪里继续 |
| `withdrawal` | 预览后撤回，任务列表没有新建该条提醒 |
| `expired_preview` | 预览过期后再确认，任务列表没有新建该条提醒（可选） |
| `reminder_preview` | 先预览内容和时间，再等用户确认 |
| `reminder_created` | 确认后可在任务列表核对创建结果 |
| `reminder_triggered` | 已确认创建的同一条提醒实际触发。有可对应本次约定时刻的执行记录，或在任一渠道收到同一条提醒，都可作为依据 |
| `reminder_execution` | 任务详情里是否能看到同一条提醒在本次约定时刻执行的记录（可选） |
| `reminder_app_notice` | 小豆内的到点消息是否出现（可选） |
| `reminder_system_notice` | 手机系统通知是否出现（可选） |

确认创建后，如果任务详情有可核对的执行记录，就可以登记触发。App 内消息和系统通知各自按观察登记。只看到任务卡或通用提示时，先把触发留待核对。

登记触发通过时，在 `reminder_observation` 记预览、任务卡及通过的执行或通知渠道。所有地方使用本轮同一个测试编号，其他演练用新编号。时间用带时区的 ISO 格式。仅看到执行记录时，`trigger` 里只填执行这一项。以下是格式示例。

```json
{
  "preview": {"marker": "S0-EXAMPLE-03", "scheduled_at": "2026-12-01T19:00+08:00"},
  "task": {"marker": "S0-EXAMPLE-03", "scheduled_at": "2026-12-01T19:00+08:00"},
  "trigger": {
    "reminder_execution": {"marker": "S0-EXAMPLE-03", "event_at": "2026-12-01T19:00:03+08:00", "observed_at": "2026-12-01T19:00:12+08:00"}
  }
}
```

`observed_at` 填首次核对到同一条记录的时间。来源显示执行、消息或通知时刻时，另填 `event_at`。只知道看到的时间时，把 `event_at` 留空，公开表会写明来源时刻待核。预览和任务卡的预约时刻对应同一时点即可。来源时刻晚于首次核对或编号无法对应时，先在脱敏证据里记录差异，再按可核对的结果填写。

同一编号提前出现时，在 `reminder_observation.early` 按渠道记下实际时间。例如 `"early": {"reminder_system_notice": {"marker": "S0-EXAMPLE-03", "observed_at": "2026-12-01T18:59:30+08:00"}}`。事后才查到提前发生的记录时，同时填早于约定时刻的 `event_at`。仅有提前证据时，将对应渠道和约定后的触发记为「未通过」，保留空的 `trigger`。后来有约定时刻起的独立事件时，可再填 `trigger`，至少一项记录来源显示的 `event_at`。同一渠道前后都出现时，后一次也要填自己的来源时刻。公开结果会保留提前证据，并分别显示随后核对到的事件。

实际查了某个渠道、到指定时刻仍没看到时，可在 `reminder_observation` 加 `not_seen_through`。例如 `"not_seen_through": {"reminder_system_notice": {"marker": "S0-EXAMPLE-03", "until_at": "2026-12-01T19:05:00+08:00"}}`。它记录截至几点还没看到。权限受限或未检查时留空。后来看到同一条时，在原记录把该渠道更新为「通过」，写首次看到的时间，保留早先的检查截止时刻。

知道约定时刻的设备情况时，可在 `reminder_observation` 里加 `notification_context`。`app_state` 填 `foreground`（小豆在前台）、`background`（小豆在后台）或 `locked`（手机锁屏）。`notifications_allowed` 填当时手机系统是否允许小豆通知，写 `true` 或 `false`。两项可各自留空。核对记录时看到的设备状态和约定时刻不同时，按约定时刻的观察填写，实在不清楚就留空。

[真机演练](https://github.com/Fangx-AI/awesome-xiaodou/blob/codex/s0-pilot/docs/field-tests/pilot-s0.md) · [提交脱敏结果](https://github.com/Fangx-AI/awesome-xiaodou/issues/new?template=s0-pilot.yml)
