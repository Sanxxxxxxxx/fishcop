# 摸鱼警长 · FishCop

一个只在 Windows 上跑的久坐提醒小工具，专治「坐着打游戏不想被打断，但一坐三小时」：

- **打游戏时绝不弹窗**：识别开局 / 单局结束，对局中一次都不打扰，**局末立刻补发**；
- **不用按任何键**：提醒之后只要你离开键盘 15 秒，就自动判定「起来了」，久坐归零；还在打字就 5 分钟后再喊；
- **看得懂你在干嘛**：前台进程 + 窗口标题归到 12 类活动，今日报告一目了然；
- **分不清大厅和对局的游戏**（无畏契约、三角洲这类）：用「屏幕特征」两张截图教会它；
- 白色、圆角、有点欠揍的界面，浮在右下角敲你屏幕的大肥鱼。

![主界面](assets/preview_game.png)

---

## 1. 三个核心机制

### 1.1 对局中不打扰，局末补发

```
到点了 ──► 正在对局？ ──是──► 压住（面板显示「记小本本」）
                │                     │
                否                   单局结束 +4 秒
                │                     ▼
                └──────────────► 弹窗：「这局打完了，起来！」
```

- 判定「开局」要信号持续 5 秒，判定「局末」要持续 8 秒（防切屏误判）；
- 对局中 Alt-Tab 出去看网页**不算打完**，切回来继续不打扰；离开超过 3 分钟才恢复允许提醒；
- 单局结束后先等 4 秒（结算动画、退出全屏），如果这 4 秒里又开了下一局，就继续压住；
- 单场最多延后 180 分钟（可改，0 = 不限）。

### 1.2 起身判定：不按任何键

提醒弹出后进入「观察窗口」（默认 75 秒）：

| 你做了什么 | 警长的判断 |
| --- | --- |
| 键盘鼠标停下来了 ≥ 15 秒 | **你起来了** → 久坐归零，弹窗自动收起 |
| 一直在打字 / 滑鼠标 | **还坐着** → 5 分钟后再敲你一次 |
| 直接走开（离开 ≥ 3 分钟） | 算休息过了 → 归零 |

实现上只用 `GetLastInputInfo`（系统全局的最后输入时间），**不装键盘钩子**，所以不会插进游戏的输入链路。

### 1.3 屏幕特征：教它认「对局中」

无畏契约、三角洲这类游戏，**大厅也是全屏**，靠全屏/CPU/光标根本分不清。所以加了「看屏幕」：

1. 进一局游戏，打开设置 → 屏幕特征 → 「记为『对局中』」；
2. 回大厅 → 「记为『大厅』」；
3. 之后它每隔 2.5 秒把屏幕缩成 10×10 的缩略图，跟两张参考图比距离，就知道你在不在局里。

只用 GDI 的 `StretchBlt` 缩略图（截图工具的原理），不碰游戏进程、不做覆盖层；抓不到画面（独占全屏/被拦截）就自动退回窗口特征判断。

### 全屏游戏里的提醒

独占全屏的游戏会盖住一切普通窗口。所以当提醒到点、而前台正好是全屏游戏时，程序会**先把那个游戏窗口最小化**，让提醒完整露出来（面板上会提示「看完再切回去」）。这个行为可以在设置里关掉（「全屏游戏时把游戏最小化后再提醒」）。

对局中永远不会触发这件事——对局的提醒本来就被压着不发。

### 屏幕特征热键

| 热键 | 作用 |
| --- | --- |
| `Ctrl+Alt+1` | 把当前画面记成「对局中」 |
| `Ctrl+Alt+2` | 把当前画面记成「大厅」 |
| `Ctrl+Alt+3` | 写一份诊断快照 `debug-world.json` |

> **关于 WeGame**：WeGame 没有公开的对局状态本地接口，窗口标题也不可靠。想逆向它的进程/协议既有风险也违背本项目的安全红线，所以没做。屏幕特征 + 进程/全屏/CPU 已经是更稳的组合，且对任意游戏通用。

---

## 2. 为什么它不碰反作弊

| 用到的东西 | 用途 |
| --- | --- |
| `GetForegroundWindow` / `EnumWindows` / `GetWindowTextW` | 看前台是哪个窗口、标题是什么 |
| `QueryFullProcessImageNameW` | PID → exe 名，只申请 `PROCESS_QUERY_LIMITED_INFORMATION` |
| `GetLastInputInfo` | 有没有人动键鼠（系统计数器，**不是钩子**） |
| `GetCursorInfo` | 光标有没有被游戏藏起来 |
| `GetProcessTimes` | 前台/游戏进程的 CPU 时间差（可关） |
| `SHQueryUserNotificationState` | 问系统「现在有全屏 D3D 程序吗」 |
| `StretchBlt`（10×10 缩略图） | 屏幕特征比对（可关） |
| `https://127.0.0.1:2999` | 英雄联盟官方本地只读接口 |

明确不做，代码里一行都没有：DLL 注入、`CreateRemoteThread`、`ReadProcessMemory` 读游戏内存、`SetWindowsHookEx` 全局键鼠钩子、DirectX/Vulkan Hook、画面覆盖层、调试权限、读写游戏目录、驱动。

三道保险：**隐身模式**（对局中只盯那一个游戏窗口，不再枚举全桌面）、**CPU 采样可关**、**`paused_games` 黑名单**（对某个游戏完全视而不见）。

> **关于「读进程内存占用量」**：`GetProcessMemoryInfo` 要求 `PROCESS_VM_READ` 权限，等于向游戏进程要一个「读内存」的句柄 —— 这正是反作弊最敏感的一类，而且内存占用对「是否在对局」几乎没有判别力，所以没做。**关于「键盘输入识别」**：按键级识别必须全局钩子，风险高且对起身判定毫无必要，用系统的最后输入时间就够了。

**一句实话**：内核级反作弊（Vanguard / EAC / BattlEye）的判定标准不公开，没有第三方软件能 100% 保证不被误判。本项目的做法是从原理上避开所有已知高危行为。

---

## 3. 轻量化

实测（150% 缩放、16 核机器、开着托盘 + 2 秒轮询、空闲状态）：

| 指标 | 数值 |
| --- | --- |
| CPU（面板开着） | ≈0.9% 单核（约 0.05% 整机） |
| CPU（缩到托盘） | ≈0%（面板不可见就不重绘） |
| 内存（私有） | ≈26 MB（PIL 只在第一次弹提醒时才加载） |
| 每秒系统调用 | 平时 1 次 `GetForegroundWindow` + 1 次空闲查询；全桌面枚举 10 秒一次；对局中 3 秒一次 |

省在哪儿：

- **只看前台**：每拍只问「前台是哪个窗口」，不再每 1.5 秒枚举整个桌面；
- **全量扫描降到 10 秒一次**，其余时间复用缓存；
- **CPU 只采前台/游戏那一个进程**，不超过每秒一次；游戏里默认还降频到 3 秒；
- **屏幕特征只在前台是有参考图的游戏时才抓**，10×10 缩略图，一次 1~2 毫秒；
- 对局中不再更新无关窗口的标题，只刷新游戏那一个；
- **面板看不见就不重绘**：缩到托盘时连 Tk 的刷新都省了。

---

## 4. 快速开始

**双击桌面「摸鱼警长」**（或 `%LOCALAPPDATA%\Programs\FishCop\FishCop.exe`）。装好即用，不需要 Python。

安装位置（当前用户，免管理员）：

| 位置 | 内容 |
| --- | --- |
| `%LOCALAPPDATA%\Programs\FishCop\` | 程序本体（exe + _internal） |
| 桌面「摸鱼警长.lnk」 | 快捷方式，指向上面那个 exe |
| `%LOCALAPPDATA%\FishCop\` | 配置、数据库、屏幕特征（写不进去时自动改用 exe 旁边的 `data\`） |

> **⚠ 别把程序放在 D 盘**：这台机器把 D: 当作不受信任的位置，Windows 会弹「无法验证发布者」安全警告，并且用**受限令牌**运行它——连数据库都写不进去（之前快捷方式「不行」就是这个原因）。放在 C: 用户目录下就完全没有这个提示。
>
> 重新安装/升级：双击 `build_exe.bat`，它会打包、安装到上面那个位置，并刷新桌面快捷方式。

`run.bat` 也能启动（优先找已安装的 exe，其次本机 Python）。

自检 / 调试：

```bat
python -m sitguard --probe       :: 打印前台窗口、空闲、全屏、游戏识别、屏幕距离
python -m sitguard --selftest    :: 采样一次 + 渲染一次 + 输出 JSON
python -m unittest discover -s tests -v
python tools\preview.py --state game|normal|reminder|settings
```

## 5. 大肥鱼形象（占位中，等你的素材）

现在的鱼是程序用 PIL 现画的**占位角色**，不是最终形象。换成你的素材后会自动生效，不用改代码：

```
assets/fish/
  climb_1.png   往上爬 A
  climb_2.png   往上爬 B
  climb_3.png   往上爬 C（手抬到最高）
  tap.png       敲屏幕（最好带冲击线）
  idle.png      待机
```

要求：

- **透明背景 PNG**，正方形，建议 **512×512**（程序按 DPI 缩放，大图更清晰）；
- 角色**朝右**（面向屏幕右边缘 / 向上爬），画布留 5% 边距；
- 每帧角色位置对齐（别一帧大一圈），程序只移动画布，不做逐帧对齐；
- 边缘不要半透明羽化：弹窗用「透明色抠图」，半透明像素会和透明色混出彩边。程序会自动做硬边化（alpha<128 视为透明），有羽化也能用，只是边缘会硬；
- 也可以直接给一张**横向序列图**（8 帧），告诉我每帧宽高，我来切。

另外想要的话，再给一张 **1024×1024 的图标**（托盘 + 任务栏 + 窗口左上角），现在用的是鱼头占位。

---

## 6. 配置项

`config.json`（括号内为默认）：

| 字段 | 含义 |
| --- | --- |
| `reminder_interval_min` (45) | 连续久坐多久喊一次 |
| `snooze_min` (10) | 「再等一会儿」 |
| `renag_min` (5) | 没起身的话多久再喊 |
| `popup_seconds` (25) | 弹窗停留 |
| `stand_up_idle` (15) | 提醒后多久没输入 = 你起来了 |
| `stand_up_window` (75) | 起身观察窗口 |
| `idle_away_seconds` (180) | 多久没输入算离开 |
| `break_reset_seconds` (120) | 离开多久算休息过 |
| `match_enter_confirm` / `match_exit_confirm` (5 / 8) | 开局/局末判定持续时间 |
| `min_match_seconds` (60) | 短于此不算一局 |
| `bg_match_grace` (180) | 对局中切出去多久后允许喊 |
| `post_game_delay` (4) | 局末延迟几秒补发 |
| `max_defer_min` (180) | 单场最多延后，0=不限 |
| `defer_during_lobby` (false) | 大厅里是否也延后 |
| `screen_check` (true) | 屏幕特征比对总开关 |
| `screen_interval` (2.5) | 比对间隔（秒） |
| `poll_seconds` / `game_poll_seconds` (2 / 3) | 平时/对局采样间隔 |
| `full_scan_seconds` (10) | 全桌面枚举间隔 |
| `stealth_mode` (true) | 对局中只盯游戏窗口 |
| `cpu_sampling` (true) | 采样 CPU |
| `lol_api` (true) | 英雄联盟官方本地接口 |
| `paused_games` ([]) | 完全不做识别的 exe |
| `store_titles` (false) | 是否把窗口标题写进数据库 |
| `fish_anim` (true) | 大肥鱼爬屏动画 |
| `auto_start` / `start_minimized` (false) | 开机自启 / 启动只留托盘 |

---

## 7. 目录

```
%LOCALAPPDATA%\Programs\FishCop\   ← 装好的程序（双击 FishCop.exe）
sitguard/
├── engine.py        久坐计时 + 延后 + 局末补发 + 起身判定（纯逻辑，21 个单测）
├── games.py         游戏库 + 对局状态机 + 打分
├── screen.py        10×10 屏幕特征（GDI 缩略图）
├── monitor.py       轻量采样：只看前台 + 10 秒一次全扫
├── win32.py         全部公开 Win32 调用
├── lol.py           英雄联盟官方本地接口
├── store.py         SQLite 统计
├── ui/
│   ├── panel.py     主面板
│   ├── notifier.py  鱼爬屏 + 气泡
│   ├── fish.py      占位鱼（可用 assets/fish 覆盖）
│   ├── settings.py  可滚动的设置页
│   └── widgets.py   圆角卡片 / 胶囊按钮
└── tests/test_engine.py
```

`engine.py` 不 import 任何 Win32、不 import tkinter，世界快照是纯 dataclass —— 所以「对局中不弹、局末补发、起身免按键」这些规则全部可以确定性测试。

---

## 8. 已知局限

- 大厅和对局都全屏的游戏（无畏契约 / 三角洲）：主要靠「光标有没有被游戏藏起来」区分，一般能分开；如果某个游戏在大厅也藏光标，就用屏幕特征。
- 看视频 3 分钟没键鼠会被当成离开（`idle_away_seconds` 可调大）。
- 只支持 Windows；只认主显示器上的全屏游戏。
- 屏幕特征建议换分辨率/画质后重录一次。

MIT License.

---

## 7. 打包成安装包 / 压缩包

```bat
python -m PyInstaller --noconfirm --clean --onedir --windowed --name FishCop ^
  --icon "assets\icon.ico" --add-data "games.json;." --add-data "assets;assets" ^
  --hidden-import "PIL._tkinter_finder" --exclude-module numpy --exclude-module pandas run.py

python tools\package.py
```

产出两个文件（都在 `dist\`）：

| 文件 | 大小 | 说明 |
| --- | --- | --- |
| `FishCop-2.0.0-portable.zip` | 21 MB | 绿色版：解压 → 双击 `install.bat`（装到 `%LOCALAPPDATA%\Programs\FishCop` 并建桌面快捷方式）；也可以直接双击 `FishCop.exe` 就地运行 |
| `FishCop-Setup.exe` | 30 MB | 单文件安装包：双击即装、建快捷方式、自动启动，只有一句「装好了」提示 |

安装包内部就是一个 zip 载荷 + `tools/installer.py`：解到当前用户的 Programs 目录、调用 `make_shortcut.ps1` 建快捷方式、再启动程序。卸载用程序目录里的 `uninstall.bat`。

`tools/package.py` 会把上面这些步骤串起来，改完代码重跑一次就行。
