# 小豆皇帝模拟器 · 使用状态

要开始，请先[下载和开通小豆独立 App](install.md#下载和开通)。能在新对话里发消息后，再从 GitHub 复制开局。商店能打开、能登录、Skill 能跑通和外部动作能执行，各有自己的验证记录。

## 小豆独立 App

| 环节 | 验证状态 | 对应证据 |
| --- | --- | --- |
| 下载入口 | 已核对中国区 App Store 和小米应用商店的公开条目，手机下载安装待实测 | [商店版本和网页状态](app-stores.md) · [下载步骤](install.md#下载和开通) |
| HarmonyOS 5 及以上 | 媒体提及卓易通路径。小豆的原生鸿蒙详情页、设备下载安装和打开结果待核对 | [鸿蒙设备查找应用](install.md#harmony-store-check) |
| 登录和开通 | 豆包官方宣布 11 月 24 日启动邀请制公测。账号进度以 App 显示为准 | [豆包官方公告](https://sina.cn/news/detail/5368723595591761.html) · [等候与开通](install.md#没有邀请码怎么办) |
| 一条消息开局、报进度、门下改案 | 已有本地对话回放，小豆独立 App 仍待实测 | [本地回放](https://github.com/Fangx-AI/awesome-xiaodou/blob/codex/s0-pilot/docs/prompt-quality.md#本地候选回放) |
| 原生提醒 | 小豆官网介绍可跟进任务、到点提醒，以及按需改停。本项目待核对创建、任务卡、实际到点消息与系统通知 | [小豆官网](https://www.doubao.com/xiaodou/) · [提醒没响怎么查](failures.md#reminder-notification-check) · [真机结果](field-tests/README.md) |
| 猫粮补货 | 作者公开记录了余量提醒和盯价任务的创建。项目已做用量变化后的重算回放，原生改提醒和实际送达仍待实测 | [猫粮补货玩法](../playbooks/05-restock.md) |
| 飞书会签 | 离线回放用虚构回执核对个人完成、会签归档和邀请接受。飞书权限、实际操作与回执仍待实测 | [会签玩法](../playbooks/47-feishu-shared-tasks.md) |
| 截图记日历、飞书周报 | 文字回放覆盖日程预览和周报草稿。图片识别、日历写入和飞书连接器仍待实测 | [截图日历](../playbooks/11-screenshot-calendar.md) · [飞书周报](../playbooks/36-weekly-report.md) |
| App 内原生技能导入 | 小豆官网和商店说明中尚未核对到导入第三方技能包的步骤。当前公开用法是把开局发到新对话。豆包工作另有本地导入说明 | [小豆官网](https://www.doubao.com/xiaodou/) · [复制开局](../README.md#一句话在小豆里开始) · [豆包工作官方技能说明](https://www.feishu.cn/content/article/7677519271848610746) |

外部作者公开了两份记录。REDMI K80 真机完成普通文字收发和当次改称呼，未注明小豆版本。安卓模拟器的小豆 15.7.0 完成一次提醒创建及对话内送达，锁屏通知待另测。 [原始测试说明](https://xiaodouji.com/check.html)

2026 年 11 月 29 日核对：豆包开放平台的技能与插件文档面向豆包开放平台的客户端，豆包工作的本地导入用工作端的「技能」入口。小豆独立 App 里的导入步骤仍待核实。遇到「无法安装」时，可以照公开开局复制整段指令和目标，用聊天方式开始。 [豆包技能接入指南](https://open.doubao.com/document/doubao-developer-guide/skill-integration-guide) · [小豆开局排查](install.md#小豆回复了怎么继续)

## GitHub 入口验证

2026 年 11 月 29 日，从公开 GitHub 首页逐个打开并复制五个短开局。在 320px 深色触摸视口核对健身和自律阅读，在 390px 浅色触摸视口核对英语和留学，在 1440px 浅色桌面视口核对减肥。统一换行和全角空格后，五份剪贴板文本均与对应源码一致。三个视口的五个入口均在插画上方，页面无整体横向溢出。 [本次核对的首页](https://github.com/Fangx-AI/awesome-xiaodou/tree/b46a200b5ef26e8723a05c3ec2bfbf701c1f400a#readme)

2026 年 11 月 29 日，复查首次发送说明和全部计划入口。在公开 GitHub 仓库的 320px 深色触摸视口，从首页复制通用短开局全文，并跳到下载指南。在 390px 浅色触摸视口，从「全部 30 个计划」进入目录，再复制久坐活动开局，邀请码链接也定位到对应说明。在 1440px 浅色视口，从「带着进度接着办」复制同一段对话的改期消息。三份剪贴板内容与源码一致，核对时统一了换行和全角空格。三个视口的开局链接均在插画上方，页面无整体横向溢出。 [对应的仓库首页](https://github.com/Fangx-AI/awesome-xiaodou/tree/cee86978e03597ed7d2c9dff71aceb7874e4c42c#readme)

2026 年 11 月 29 日复查首页。320、390 和 1440 像素视口里，通用开局、减肥开局、下载和邀请码四个入口都在插画上方。390 像素视口里，下载链接距 README 顶部由约 860 像素移至约 324 像素。浏览器点到对应地址后，重新加载核对了下载、邀请码和通用短开局三个目标，通用开局的剪贴板全文与对应源码一致。首次读者的实际操作另由冷读记录。 [本次核对的首页](https://github.com/Fangx-AI/awesome-xiaodou/tree/e74418ee866c2756af0ddc2fcca15a64bb28cedc#readme)

新版首屏明确了用户扮演皇上、小豆负责三省六部。在实际 GitHub README 的 320px 深色触摸、390px 浅色触摸和 1440px 浅色桌面视口，均核对到角色与计划入口，两个新链接能跳到减肥改案和三省六部分工。三种视口都从展开的通用开局复制全文，剪贴板与对应提交的开局原文一致。首次读者能否独立理解仍按冷读记录核对。 [核对过的首页](https://github.com/Fangx-AI/awesome-xiaodou/blob/e73839c8f6c78e454622c084389675e0e32ba9ab/README.md)

本轮在实际 GitHub 仓库首页验证了新版计划导航。320px 深色触摸视口从首页直接打开跑步计划，390px 浅色触摸视口从「查看全部 30 个计划」进入财务与生活，再打开旅行计划，1440px 浅色视口复制职业与工作的自填目标开局。三条都通过代码块复制按钮，剪贴板包含末行「我的目标」。与对应提交的源文件对照时统一了换行和全角空格。 [核对过的首页版本](https://github.com/Fangx-AI/awesome-xiaodou/blob/8abc8dfa0551eb43acca9741a00fa789e50a68e8/README.md)

在 Chrome 打开 GitHub 仓库的公开首页，检查了 1440px 浅色、390px 浅色和 320px 深色三个视口。都能点到开局、展开并复制，剪贴板内容与对应提交的文本一致，下载入口也能跳到公开指南。320px 下长行在代码框内横向滚动。 [核对过的 README 版本](https://github.com/Fangx-AI/awesome-xiaodou/blob/43bf9023069a46222df6e133fab1da20f5a9b8de/README.md)

新版首页在 Chrome 的 1440px 浅色、390px 浅色和 320px 深色视口下，均能从首屏跳到开局、复制完整指令，并从开局区跳到 30 个生活计划。窄屏以触摸模式核对复制。 [本轮验证的首页版本](https://github.com/Fangx-AI/awesome-xiaodou/blob/837421e8135fcb96501a1cf8cf99821e32dc787e/README.md)

2026 年 11 月 29 日，用 Chromium 模拟窄屏复查 v2.6.3。320px 深色视口能从首页跳到开局，展开后可复制到最后一行「我的目标」。390px 浅色视口能从场景页复制减肥开局。两份剪贴板内容与对应文本对照一致，浏览器会转换换行，GitHub 场景页还会把段首标记后的全角空格转成半角。点击首页下载取得的 ZIP 与 v2.6.3 发布包校验值一致。未登录时，「回报第一步做到哪了」会先跳转到 GitHub 登录页。 [本次核对的首页版本](https://github.com/Fangx-AI/awesome-xiaodou/blob/7d7bc937d70afad77a5c8e26a66244cbb13a49dd/README.md)

2026 年 11 月 29 日，在 Chromium 以 320px 深色视口从 GitHub 首页展开并复制通用开局，以 390px 浅色视口从首页跳到减肥场景并复制。两份文本与 v2.6.9 对应文件一致，比较时统一了换行和全角空格。从 GitHub 首页下载的 App 开局 ZIP，SHA-256 与 v2.6.9 发布包一致。 [对应的开局源码](https://github.com/Fangx-AI/awesome-xiaodou/tree/skill-v2.6.9/prompts)

2026 年 11 月 29 日，复查首屏重排后的首页。在 320px 深色、390px 浅色和 1440px 浅色视口均验证了开局复制、下载指引、邀请码说明和发送排查。390px 视口逐个核对了五个场景的跳转与复制，剪贴板对照时统一了换行和全角空格。 [本轮核对的首页版本](https://github.com/Fangx-AI/awesome-xiaodou/blob/76a670fa6796738b8c943a0094e7822e821cd1dc/README.md)

在 320px 深色与 390px 浅色的 Chromium 触摸视口中，复查了减肥与自律阅读的纯文本入口。两份都打开了与原开局相同提交的文本文件，通过文件工具栏里的 `Edit and raw actions → Raw file content → Copy` 复制。1440px 桌面视口则用文件页的 `Copy raw file` 核对了求职开局。三份剪贴板和对应文件一致，包含末行「我的目标」。 [浏览器核对版本](https://github.com/Fangx-AI/awesome-xiaodou/tree/0cdd01429a6cbee141cafc435233d1191f23da2d/prompts/life-plans)

v2.6.16 的 S0 候选包与公开首页版本已对齐。核对了候选包的 48 项校验值及 42 份对应公开开局，全部一致。通用开局和生活计划整包各完成三轮 Codex 对话回放，确认保留已做、移除明确取消的时段，并等用户确认后才使用备选时间。实际小豆 App 的响应与提醒触发仍待真机核对。 [固定候选构建](https://github.com/Fangx-AI/awesome-xiaodou/actions/runs/46193528243) · [v2.6.16 下载](https://github.com/Fangx-AI/awesome-xiaodou/releases/tag/skill-v2.6.16)

## 下载技能文件

已从 GitHub 下载 v2.6.10、v2.6.11 的四份 ZIP，SHA-256 均与各发布页附件的 `SHA256SUMS` 一致。App 开局 ZIP 可解压按目标选择 30 个单独开局。技能 ZIP 内含 49 条指令、生活计划手册、九张人物图、百签和排盘工具。客户端原生导入与权限仍待真机验证。 [v2.6.10](https://github.com/Fangx-AI/awesome-xiaodou/releases/tag/skill-v2.6.10) · [v2.6.11](https://github.com/Fangx-AI/awesome-xiaodou/releases/tag/skill-v2.6.11) · [导入步骤](install.md#豆包工作--支持-agent-skills-的客户端) · [换回旧版开局](install.md#换回旧版开局)

另从发布页下载了 v2.6.12 的两份 ZIP，校验值均匹配。App 包的「先读这里.txt」和技能包的 30 个计划目录都指向这次发布对应的固定提交。 [v2.6.12 发布页](https://github.com/Fangx-AI/awesome-xiaodou/releases/tag/skill-v2.6.12)

用两个发布包中的求职开局做了双向续聊回放。把原对话生成的摘要填入另一版本开局的「我的目标」，两边都沿用未提交的草稿和新给出的五分钟空档。回旧版时，第一条回复只说旧申请已结案。随后追问，仍能回报原来已投过、已收到拒绝。六轮均使用虚构岗位以及无连接器的 Codex CLI，小豆 App 内换版本的表现待实测。

使用 v2.6.36 和 v2.6.37 正式下载包里的 P05 备餐开局双向续聊。两份 ZIP 均通过各自发布页的校验值。把上一版的实际摘要发到另一版，再报周二增加一人，两边都带回了库存、待退金额和超时提醒。后来 12 元实际到账、用户自购 4 元青菜，净支出更新为 38 元，余量为 12 元。两种方向各三轮使用虚构资料和 Codex CLI。 [查看换版本步骤](install.md#change-starter-version) · [v2.6.36](https://github.com/Fangx-AI/awesome-xiaodou/releases/tag/skill-v2.6.36) · [v2.6.37](https://github.com/Fangx-AI/awesome-xiaodou/releases/tag/skill-v2.6.37)
