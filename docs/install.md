# 使用小豆 Skill

[查看下载、回放和真机使用状态](compatibility.md)

## 小豆独立 App

### 下载和开通

认准开发者**北京春田知韵科技有限公司**。同一款独立 App 在两个商店的显示名称不同。

- **iPhone / iPad**　打开中国区 App Store 的「小豆 - 豆包旗下 AI 个人助理」条目。商店标注 iOS 或 iPadOS 15.0 起，年龄分级 18+。链接打开失败时，在手机的 App Store 搜完整名称或「小豆」，核对开发者。 [App Store 中国区](https://apps.apple.com/cn/app/id6815582077)
- **Android**　打开手机自带的应用商店搜「小豆」，核对上面的开发者。小米公开条目列出的包名是 `com.larus.doubaom`。网页提示维护时，用小米手机上的应用商店再查一次。其他品牌从自己手机的应用商店查找。 [小米应用商店](https://app.mi.com/details?id=com.larus.doubaom)

装好后，打开小豆，按 App 提示登录。页面要求邀请码或还在等候时，见下一节。已经能发消息时，可以直接[在新对话开局](#发一条消息开局)。

官网只看到功能介绍时，回到上面对应的手机应用商店。2026 年 11 月 29 日核对官网的桌面和两种手机浏览器视口，均未看到下载入口。 [小豆官网](https://www.doubao.com/xiaodou/) · [两家商店的版本和网页状态](app-stores.md)

### 没有邀请码怎么办

小豆在 11 月 24 日启动邀请制公测。收到朋友分享的邀请码后，回小豆独立 App 按页面提示开通。App 提供等候登记时，可以先登记。 [豆包官方公测公告](https://sina.cn/news/detail/5368723595591761.html) · [小豆产品介绍](https://www.doubao.com/xiaodou/)

豆包在公测公告中说明，受邀用户可获得一定免费额度。开通后可以先用对话制定计划；如果 App 提示某个任务会扣额度或需要购买，按当时显示的额度和确认页判断。 [豆包公测公告](https://sina.cn/news/detail/5368723595591761.html) · [App Store 套餐与购买项](https://apps.apple.com/cn/app/id6815582077)

等候期间可以先[选一份场景开局](share-cards.md)、看[减肥计划示例](weight-first-week.md)，或[反馈首页是否好懂](field-tests/cold-read.md)。

### 开通或发送卡住了

- **搜不到或装不上**　先核对应用名称和开发者。只在小米商店网页看到「维护中」时，回小米手机的应用商店搜索。iPhone 或 iPad 已找到条目但无法下载时，按 App Store 的提示排查。 [商店入口](#下载和开通) · [Apple 下载排查](https://support.apple.com/zh-cn/102632)
- **装好了但打不开**　点开就闪退、卡在启动页，反馈时选「已安装，小豆打不开」，记下手机型号、系统及小豆版本。已经出现登录页但登不进去，选「打开了，无法登录」。
- 登录后看见邀请或等待提示，查看[邀请码与等候说明](#没有邀请码怎么办)。
- 已开通但发不出第一条消息，先在小豆新对话试发一句普通消息。如果普通消息也发不出，记下 App 显示的提示。
- 普通消息能发，但粘贴的开局缺了最后一行「我的目标」，可从对应场景点「打开纯文本」重新复制。手机窄屏找不到复制按钮时，打开文件工具栏的「…」菜单（`Edit and raw actions`），选 `Raw file content` 下的 `Copy`。如果整段还是发不出，或已发出却只剩半段，可以在同一对话[用短消息继续](#short-start)。
- 开局已发出，小豆却只说「已启用」或没开始办你的事，见下方[小豆回复了，怎么继续](#小豆回复了怎么继续)。

[回报卡住的步骤][access-feedback]。填设备、系统、应用商店和日期即可。留言会公开显示你的 GitHub 账号，请省略邀请码和手机号。有人邀请你试用时，也可以把卡住的步骤直接告诉对方。

<a name="short-start"></a>

### 开局太长，在同一对话继续

把最后一句换成自己的目标，整段发到当前对话。这条短消息适合先做第一个计划。需要完整的场景手册和后续用法时，再选[对应的完整开局](#发一条消息开局)。

```text
称我皇上，用白话。中书先集中问缺的关键情况，门下查时间和限制，尚书交首周一两件事、第一步和回报方式。条件变了保留已做的，只改受影响的安排。发消息、设提醒先给我确认。朕想用一个月改善饮食和运动习惯。
```

已经做过一部分？把实际进度也补在同一条消息里，例如「这周二已散步十分钟，下周只有周六有空」。

### 发一条消息开局

用手机浏览器点一个目标，在对应代码块右上角复制，然后打开小豆独立 App，新建对话并发送。

[减肥](../prompts/life-plans/scenes.md#减肥) · [健身](../prompts/life-plans/scenes.md#健身) · [自律阅读](../prompts/life-plans/scenes.md#自律阅读) · [学英语](../prompts/life-plans/scenes.md#学英语) · [留学](../prompts/life-plans/scenes.md#留学)

上面五份开局已填好示例目标。想办别的事，可以[选其他计划](../skills/xiaodou-skill/references/life-plans/README.md#选一个你想做的计划)，或把自己的目标填在[通用开局](../README.md#一句话在小豆里开始)的最后一行。之后在同一对话报进度或说出新的约束。

第一次做计划，可以只说这次的目标、可用时间和会影响安排的条件。需要读日历、飞书或健康记录时，再按 App 的提示核对连接权限。想先了解短期称呼和长期偏好怎么分别处理，可以看[小豆记忆设置和核对方法](../playbooks/23-memory-correction.md#想关记忆或只改其中一条)。

- **一条消息开局**：内含三省六部分工、冲突退回和进展续接的基本规则。
- **[完整版皇帝模式](../prompts/emperor-simulator.md)**：补充五个常见计划的处理方法、外部操作确认和御前问签。
- **[30 个生活计划](../skills/xiaodou-skill/references/life-plans/README.md)**　在线选一个计划即可复制。想保存到手机或电脑，可以[下载小豆 App 开局包](https://github.com/Fangx-AI/awesome-xiaodou/releases/latest/download/xiaodou-app-starters.zip)。解压后打开「先读这里.txt」，按文件名选目标。
- **整包提示词**：用于一段对话里选择多种场景，按下面的步骤使用。

1. 打开[9 条常用指令](../prompts/xiaodou-quick-pack.txt)或[完整指令包](../prompts/xiaodou-paste-pack.txt)，点 GitHub 文件工具栏中的复制按钮，或打开 Raw 后全选复制。
2. 在小豆中新开一个对话，粘贴发送选好的提示词包。
3. 在同一个对话里说「开启皇帝模拟器」「帮我做个减肥计划」或「看菜单」。

也可以复制[单条提示词](../skills/xiaodou-skill/references/prompts.md)。一句话和提示词包都通过当前对话使用，小豆独立 App 的原生技能安装入口仍待核实。

这版正准备真机试用。[三步真机演练](field-tests/pilot-s0.md)可以直接复制；[实测登记](field-tests/README.md)记录已观察到的设备、版本和结果。

### 小豆回复了，怎么继续

- **小豆问你的现状或限制**　把你知道的情况回在同一对话。它有了排计划所需的信息，就能给你首周安排和第一步。比如做减肥计划时，先说明目标、现在怎么吃和活动、每周空档，以及会影响安排的健康限制。
- **忘了填目标，或小豆只说「已启用」**　在同一对话补一句自己的目标即可。例如「朕想做一个月的减肥计划，先问我哪些情况会影响安排。」
- **发出了另一个场景的示例目标**　直接说「刚才的减肥开局是示例，朕要练三分钟英语会议开场，只用文字」。还没办的示例就停在原处，先接你现在说的事。
- **小豆还没问情况就给了一套通用方案**　在同一对话说「先按我的实际情况立案。用我已经说过的内容，只问还缺什么，再给首周计划和第一步。」仍然卡住时，可以[回报所选的开局和收到的回复][access-feedback]，用一句话概括即可。
- **晚朝漏了一项，或把日期记错了**　说清哪一件、实际哪天做到哪一步。例如「更正，刚才说的是同一段，我昨晚读完，今天只补报」。仍在做的部分照实留着。

### 换一个对话继续

在原对话说「把英语这件事做成续聊摘要，接着从上次卡住的地方练」。想带走几件事，也可以说「把英语和读书一起带过去，先接英语」。

1. 看摘要有没有写清你已经做了什么、现在的限制、还卡在哪一步。
2. 把摘要整段发到小豆的新对话。有新的条件就写在最后，例如「现在只有三分钟，只用文字」。
3. 小豆从这一步接着办。旧对话里有没有发出消息、设好提醒，以原记录为准。想再操作时，先核对状态，再在新对话确认。

### 换回旧版开局

1. 在原对话说「给我一份续聊摘要」，核对其中的实际进度、当前条件和待确认的操作。
2. 在[历史版本](https://github.com/Fangx-AI/awesome-xiaodou/releases)选曾经用过的版本，下载 `xiaodou-app-starters.zip`。解压后打开该版本的「先读这里.txt」，按计划选开局。
3. 在小豆新建对话，把旧版开局末尾「我的目标」后的示例换成摘要，再一起发出。有新的时间或限制就写在摘要最后。旧对话里若有提醒或发送结果待核，先查原记录，按新对话确认后再处理。

## 豆包工作 / 支持 Agent Skills 的客户端

1. 下载 [最新技能 ZIP](https://github.com/Fangx-AI/awesome-xiaodou/releases/latest/download/xiaodou-skill.zip)。 [版本与校验值](https://github.com/Fangx-AI/awesome-xiaodou/releases/latest)
2. 解压，保留 `xiaodou-skill` 文件夹及其 `references`。在支持技能导入的客户端选择该技能文件夹，或按客户端要求上传技能。豆包工作的入口在「技能」中的本地导入。
3. 在已启用技能的对话中说「用小豆 Skill 帮我做个减肥计划」，或在技能选择器中选择它。

技能 ZIP 内含五类重点计划手册、关帝百签，以及有脚本权限时可用的紫微斗数与八字排盘工具。 [问签与排盘说明](../skills/xiaodou-skill/references/divination.md)

不同客户端的导入格式和权限以实际界面为准。本版已检查 ZIP 结构，豆包工作及小豆客户端导入尚未实测。

固定版本的七天试用，可以从[候选构建摘要](https://github.com/Fangx-AI/awesome-xiaodou/actions/workflows/check-skill.yml?query=branch%3Acodex%2Fs0-pilot)的「手机可复制的固定开局」直接选目标。有观察者提供固定链接时，打开对方给的链接即可。

观察者下载候选工件核对材料时需要登录 GitHub。`STARTERS.md` 列出可复制的网页，`STARTERS.tsv` 列出纯文本，`CANDIDATE.txt` 的 `pilot` 和 `public_readme` 分别指向真机演练和首页冷读。

在仓库根目录，用 Python 3.11 或更新版本运行 `python scripts/verify_candidate.py <解开的候选工件目录> --commit <Actions 上显示的完整提交号>`。它核对新候选包的文件校验值、版本和固定链接。历史候选包可在解压目录运行 `sha256sum -c SHA256SUMS` 查看当时登记的校验值。

[豆包工作官方技能说明](https://www.feishu.cn/content/article/7677519271848610746) · [Agent Skills 规范](https://agentskills.io/specification)

[access-feedback]: https://github.com/Fangx-AI/awesome-xiaodou/issues/new?template=app-access.yml
