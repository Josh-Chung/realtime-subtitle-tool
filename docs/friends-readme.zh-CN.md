# Realtime Subtitles 朋友使用指南

English: [friends-readme.md](friends-readme.md)

Realtime Subtitles 为电脑播放的所有声音和麦克风听到的声音显示实时字幕：每一行按说话时的语言显示（英文或中文，一句话里两种都有也可以），译文显示在它下面一行。

你需要 Windows 10（22H2）或 Windows 11 64 位，并且能联网：翻译需要联网，第一次启动时还要下载一次模型。软件免费；翻译使用你自己的密钥（见第 5 节）。

软件界面是英文的。本指南里，软件中的按钮和菜单保留英文原名并加粗，括号里附中文说明。

下面每项任务都能在一屏内读完：

1. [安装](#1-安装)
2. [首次启动与语音模型](#2-首次启动与语音模型)
3. [选择麦克风](#3-选择麦克风)
4. [开始和停止字幕](#4-开始和停止字幕)
5. [免费翻译与微软密钥](#5-免费翻译与微软密钥)
6. [付费 AI 翻译与所在地区](#6-付费-ai-翻译与所在地区)
7. [Test my PC](#7-test-my-pc)
8. [保存文字稿和音频](#8-保存文字稿和音频)
9. [更新与卸载](#9-更新与卸载)

---

## 1. 安装

1. 从项目的
   [Releases 页面](https://github.com/Josh-Chung/realtime-subtitle-tool/releases)
   下载 `RealtimeSubtitles-Setup-<版本号>.exe`，或者使用分享这个软件的人发给你的安装文件。如果浏览器提示这个文件不常被下载，选择保留它。
2. 双击这个文件。Windows 会显示"Windows 已保护你的电脑"（英文系统显示 "Windows protected your PC"），因为安装程序没有数字签名（第 1 版不做代码签名）。点击 **更多信息**（More info），再点击 **仍要运行**（Run anyway）。只对来源可信的文件这样做。
3. 安装不需要管理员权限：它只为你一个人安装，装在你自己的文件夹（`%LOCALAPPDATA%\Programs\Realtime Subtitles`）里，并在开始菜单里添加 **Realtime Subtitles**。
4. 最后一步，保持勾选 **Launch Realtime Subtitles**（启动软件），然后点击 **Finish**（完成）。

**如果 Windows 直接阻止，而且没有"仍要运行"：** 这是智能应用控制（Smart App Control），出现在一些新安装的 Windows 11 电脑上。它会阻止未签名的应用，除非微软的服务已经信任这个应用，而且没有办法单独放行某一个应用（微软的[智能应用控制常见问题](https://support.microsoft.com/en-us/windows/smart-app-control-frequently-asked-questions-285ea03d-fa88-4d56-882e-6698afdb7003)和[应用和浏览器控制](https://support.microsoft.com/zh-cn/windows/security/windows-security/app-browser-control-in-the-windows-security-app)页面，2026-12-13 查阅）。查看它是否开启：打开 **Windows 安全中心**，进入 **应用和浏览器控制**，再点击 **智能应用控制设置**。状态会显示为 **开**、**评估模式**（评估期间不阻止任何应用）或 **关**。它开启时，这台电脑无法安装本软件。是否关闭它由你决定，关闭会降低电脑的防护。关闭之后能否不重置 Windows 就重新开启，微软的两个页面说法不一，所以请做好它可能一直保持关闭的准备。

---

## 2. 首次启动与语音模型

语音在你的电脑上识别，所以你听到的和你说的内容都不会离开这台电脑。为此需要一个语音模型，只下载一次（约 615 MB）。

1. 第一次启动时，会弹出一个窗口，写明模型的名称、大小、下载来源和保存位置。点击 **Download**（下载）之前，不会下载任何东西。
2. 进度条显示下载进度。**Cancel**（取消）会停止下载；已下载的部分会保留，下次点击 **Download** 会接着下载。
3. 每个文件都会用校验和核对。不匹配的文件会被删除，并显示它的文件名；点击 **Retry**（重试）即可。

模型保存在 `%LOCALAPPDATA%\RealtimeSubtitles\models`。卸载软件时会一起删除。

**软件在哪里：** 它的图标在任务栏右侧、时钟旁边的通知区域（可能藏在 **^** 箭头里）。右键点击图标，可以找到所有控制项；单击图标，字幕窗口会重新出现。

---

## 3. 选择麦克风

右键点击托盘图标，选择 **Settings...**（设置），打开 **Sources**（音源）页。

- **Device**（设备）：按名称选择你的麦克风，或者选 **Windows default**（跟随 Windows 默认设备）。刚插上麦克风？点击 **Refresh**（刷新）。已选的麦克风被拔掉后仍然保持选中，并显示 "(not connected)"（未连接）；软件不会自己换成别的麦克风。
- **Input**（输入）：只有多输入的声卡（例如 Focusrite Scarlett 2i2）才会显示这一项。选择你的麦克风插着的那一路：**Input 1** 或 **Input 2**。**Both, mixed**（两路混合）会让人声减半，还会混入另一路的噪声。
- **Level**（电平）：说话就能看到音量。太小或太大？请调声卡上的增益旋钮，或者使用 Windows 的声音设置。软件只负责听：它从不改动音量、采样率或你的默认设备。

尽量使用耳机：用音箱时，麦克风会再次收到电脑播放的声音，同一句话可能显示两次。软件会去掉大部分这类回声。

字幕运行期间所做的更改，从下一次会话开始生效。

---

## 4. 开始和停止字幕

从开始到停止，称为一次会话（session）。

- **开始：** 右键点击托盘图标，选择 **Start session**（开始会话），或者按 **Ctrl+Alt+S**。字幕窗口显示每一句的原文，译文在它下面一行，逐行向上滚动。
- **停止：** 选择 **Stop session**（停止会话），或者再按一次 **Ctrl+Alt+S**。
- **显示或隐藏窗口：** **Ctrl+Alt+H**。
- **打开或关闭麦克风：** **Ctrl+Alt+M**。窗口锁定或隐藏时也能用。
- **移动和调整大小：** 拖动窗口，或者拖动窗口边缘。托盘菜单里的 **Lock window**（锁定窗口）会让鼠标点击穿过窗口；**Reset position**（重置位置）让窗口回到初始位置。
- **两个音源：** **PC audio**（电脑音频，即电脑播放的所有声音）和 **Microphone**（麦克风）在托盘菜单里各有一个开关；窗口未锁定时，字幕窗口上 Start 和 Stop 旁边也有 **PC** 和 **Mic** 两个按钮。会话进行中可以单独关闭或打开其中一个，另一个照常运行。关闭的音源会在窗口右上角显示 "PC audio off" 或 "Mic off"。

**Settings...** 里还有更多选项：快捷键和 "Start a session when the app opens"（打开软件时自动开始会话）在 **General**（常规）页；字幕窗口的外观在 **Subtitles**（字幕）页。

---

## 5. 免费翻译与微软密钥

翻译需要你自己的密钥。微软翻译（Microsoft Translator）的免费层每月提供 200 万字符（微软的
[价格页面](https://azure.microsoft.com/en-us/pricing/details/translator/)，2026-12-10 查阅）。没有密钥时，原文照常显示，只是没有译文行。

**获取免费密钥**（微软页面
[为 Translator 创建和配置 Azure 资源](https://learn.microsoft.com/zh-cn/azure/ai-services/translator/create-translator-resource)，2026-11-30 更新，2026-12-13 查阅）：

1. 你需要一个 Azure 帐户；登录 Azure 门户。
2. 创建一个 **Translator** 资源。填写 **订阅**、**资源组**（新建一个，名字随意）、**资源区域** 选 **全球**、**名称**（自己起一个，Azure 要求不能与别人的重复）、**定价层** 选免费层 **F0**。每个订阅只能有一个免费资源。如果门户显示英文，这几项依次是 Subscription、Resource group、Region（选 Global）、Name、Pricing tier（选 Free F0）。
3. 打开这个资源，在左侧 **资源管理**（Resource Management）下选择 **密钥和终结点**（Keys and Endpoint），复制一个密钥。

**填入软件：** 打开 **Settings...**，进入 **Translation**（翻译）页。

1. **Provider**（服务商）：选择 Microsoft Translator。
2. **New key**（新密钥）：粘贴密钥，然后点击 **Keep key**（保存密钥）。密钥保存在 Windows 凭据管理器里，界面上只显示遮挡后的样子，从不写入任何文件。
3. **Region**（区域）：资源区域选的是"全球"时，这里留空。
4. 点击 **Test**（测试）：它会发送两句固定的测试文字（绝不是你的语音），并显示返回的译文。

**Usage this month**（本月用量）一行统计已发送的字符数。用到 90% 时，软件会提醒你。到达上限后，翻译会暂停并显示通知，直到下个月；原文照常显示。软件绝不会自己换成付费服务商：托盘菜单会出现 **Switch translator...**（切换翻译服务），里面显示预计费用，只有你亲自点击才会切换。

---

## 6. 付费 AI 翻译与所在地区

除了微软，你也可以在 **Settings...** 的 **Translation** 页选择 **Claude**、**OpenAI (GPT)**、**xAI (Grok)**、**DeepSeek** 或 **Custom (OpenAI-compatible)**（自定义，兼容 OpenAI 接口的服务）。

- **自己的密钥，自己付费。** 在服务商自己的网站上创建密钥，粘贴到 **New key**，再点击 **Keep key**。费用由服务商直接向你收取。这个页面会显示每个服务商每小时的预计费用（按本版本制作时服务商公布的价格计算，请以服务商当前价格为准），以及本月用量。
- **Claude 不填密钥：** 只有在你用 Anthropic 的命令行工具 `ant` 登录（`ant auth login`）之后才能使用，这需要一个 Claude Console 帐户，和 claude.ai 的订阅是两回事。用密钥更简单。
- **发送了什么：** 只发送每一句说完后的文字。音频从不离开你的电脑。

**所在地区很重要。** 各服务商支持的国家和地区不同。填入密钥之前，请先查看你的服务商当前的支持列表。以下是 2026-12-12 各服务商自己页面上的内容：

- **Claude（Anthropic）和 OpenAI：** 它们支持的国家和地区列表包括台湾，不包括中国大陆、香港和澳门（[Anthropic](https://www.anthropic.com/supported-countries)、[OpenAI](https://developers.openai.com/api/docs/supported-countries)）。
- **微软：** 中国的 Azure 是一个独立的云，即由世纪互联运营的 Microsoft Azure，申请它的帐户需要在中国注册的公司（[微软](https://learn.microsoft.com/en-us/azure/ai-services/translator/sovereign-clouds)）。本软件只使用微软的全球服务。这项服务在中国大陆能否使用，尚未核实。
- **DeepSeek 和 xAI：** 尚未核实，请查看它们自己的页面。

---

## 7. Test my PC

Test my PC（测试我的电脑）用来检查你的电脑能否跟上实时字幕。

1. 先停止正在进行的会话，然后右键点击托盘图标，选择 **Test my PC**。点击 **Start**（开始）。
2. 它会把一段公开的测试片段（六分钟的英文和中文对话；12 MB，第一次使用时下载）同时当作两个音源送进语音模型，持续 10 分钟。如果太慢，它会改用 1 个线程再试，然后只用一个音源再试，总共最多 30 分钟。测试不会打开麦克风或扬声器。请像平时一样使用电脑，并接上电源。
3. 最后它会给出建议，并提供一个一键应用的按钮，例如 **Use 1 thread**（使用 1 个线程）或 **Turn off PC audio**（关闭电脑音频）。**Cancel**（取消）会停止测试，不改变任何设置。

测试结果只有数字（速度、延迟、处理器、内存和准确率），保存在 `%LOCALAPPDATA%\RealtimeSubtitles\pc-test`。这些结果只反映你这台电脑的情况。

---

## 8. 保存文字稿和音频

除非你打开保存功能，否则语音产生的任何内容都不会被保存。两个开关都在托盘菜单里，也在 **Settings...** 的 **Saving**（保存）页：

- **Save transcript**（保存文字稿）：把会话的字幕保存为纯文本（.txt）、字幕文件（.srt），或者两种都保存。
- **Save audio (MP3)**（保存音频）：保存会话的音频，两个音源混在一起。会话录音期间，字幕窗口会显示红色的 **REC** 圆点。

**先征得同意。** 在你所在的地方，录下别人的声音可能需要对方同意。

**文件存在哪里：** 保存文件夹默认是 **文档**（Documents）文件夹里的 `Realtime Subtitles`，你也可以另选一个（**Settings...** 的 **Saving** 页，点击 **Browse...**（浏览））。托盘菜单的 **Open save folder**（打开保存文件夹）可以直接打开它。每次会话的文件以开始时间命名，例如 `2026-12-13_20-15.txt`，旁边是同名的 `.srt` 和 `.mp3`；文件永远不会被覆盖。如果这个文件夹在 OneDrive 里，软件会提醒你，因为 OneDrive 会上传保存在里面的内容；想让文件只留在这台电脑上，请选择一个本地文件夹。

会话进行中打开的开关，从下一次会话开始生效；会话进行中关闭的开关，会立刻停止保存。

---

## 9. 更新与卸载

**更新：** 软件不会自动更新。有新版本时，先退出软件（托盘菜单里的 **Quit**（退出）），然后下载新的安装程序并运行，同样点击 **更多信息**、**仍要运行**。新版本会替换旧版本；你的设置、密钥和保存文件夹都会保留。

**卸载：** 打开 Windows **设置**，进入 **应用**，找到 **Realtime Subtitles**，点击 **卸载**。卸载会删除程序、语音模型和测试片段；你的保存文件夹、设置和 Test my PC 的结果会保留：它们属于你，由你决定是否删除。密钥也会留在 Windows 凭据管理器里；如果要删除密钥，请在卸载之前到 **Settings...** 的 **Translation** 页点击 **Forget key**（删除密钥）。
