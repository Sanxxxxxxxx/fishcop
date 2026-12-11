"""活动分类：从「前台进程 + 窗口标题」推断人在做什么。

只用公开 API 拿到的进程名和标题，不读任何进程内容。
"""

from __future__ import annotations

CATEGORY_LABELS = {
    "game": "游戏",
    "coding": "编程/开发",
    "design": "设计",
    "office": "文档办公",
    "browser": "浏览网页",
    "meeting": "会议/通话",
    "media": "影音娱乐",
    "chat": "聊天",
    "remote": "远程桌面",
    "other": "其他",
    "away": "离开",
    "paused": "已暂停",
}

CATEGORY_COLORS = {
    "game": "#f472b6",
    "coding": "#38bdf8",
    "design": "#a78bfa",
    "office": "#22c55e",
    "browser": "#facc15",
    "meeting": "#fb923c",
    "media": "#e879f9",
    "chat": "#34d399",
    "remote": "#94a3b8",
    "other": "#64748b",
    "away": "#475569",
    "paused": "#64748b",
}

# exe -> 分类。全小写。
_EXE_RULES: dict[str, str] = {}


def _add(cat: str, exes: list[str]) -> None:
    for exe in exes:
        _EXE_RULES[exe.lower()] = cat


_add("coding", [
    "code.exe", "code - insiders.exe", "cursor.exe", "zed.exe", "windsurf.exe",
    "devenv.exe", "pycharm64.exe", "idea64.exe", "goland64.exe", "webstorm64.exe",
    "rider64.exe", "clion64.exe", "phpstorm64.exe", "datagrip64.exe",
    "android studio64.exe", "sublime_text.exe", "notepad++.exe", "vim.exe",
    "emacs.exe", "windowsterminal.exe", "wt.exe", "conhost.exe", "powershell.exe",
    "pwsh.exe", "cmd.exe", "bash.exe", "mintty.exe", "git-bash.exe", "nu.exe",
    "wezterm-gui.exe", "alacritty.exe", "kitty.exe", "tabby.exe", "hyper.exe",
    "xshell.exe", "xftp.exe", "putty.exe", "mobaxterm.exe", "navicat.exe",
    "dbeaver.exe", "ssms.exe", "redis-cli.exe", "postman.exe", "apifox.exe",
    "insomnia.exe", "fiddler.exe", "charles.exe", "wireshark.exe", "jupyter.exe",
    "spyder.exe", "rstudio.exe", "matlab.exe", "unity.exe", "unrealeditor.exe",
    "godot.exe", "blender.exe", "docker desktop.exe", "github desktop.exe",
])
_add("design", [
    "acad.exe", "acadlt.exe", "acadlti.exe", "acadltu.exe", "revit.exe",
    "sketchup.exe", "solidworks.exe", "3dsmax.exe", "3dsmaxdesign.exe",
    "inventor.exe", "catia.exe", "ugraf.exe", "creo.exe", "proe.exe",
    "fushion360.exe", "fusion360.exe", "rhino.exe", "keyshot.exe", "lumion.exe",
    "photoshop.exe", "illustrator.exe", "indesign.exe", "acrobat.exe",
    "aftereffects.exe", "premiere pro.exe", "xd.exe", "figma.exe", "sketch.exe",
    "coreldrw.exe", "caxa.exe", "axurerp.exe", "mspaint.exe", "snippingtool.exe",
])
_add("office", [
    "winword.exe", "excel.exe", "powerpnt.exe", "outlook.exe", "onenote.exe",
    "msaccess.exe", "visio.exe", "project.exe", "wps.exe", "wpsoffice.exe",
    "et.exe", "wpp.exe", "acrobatreader.exe", "foxitreader.exe", "sumatrapdf.exe",
    "obsidian.exe", "notion.exe", "typora.exe", "logseq.exe",
])
_add("browser", [
    "chrome.exe", "msedge.exe", "firefox.exe", "brave.exe", "opera.exe",
    "opera gx.exe", "vivaldi.exe", "arc.exe", "360se.exe", "360chrome.exe",
    "qqbrowser.exe", "sogouexplorer.exe", "liebao.exe", "chromium.exe",
])
_add("meeting", [
    "zoom.exe", "teams.exe", "ms-teams.exe", "wemeetapp.exe", "wemeet.exe",
    "dingtalk.exe", "feishu.exe", "lark.exe", "voov.exe", "skype.exe",
    "webexmta.exe", "gotomeeting.exe", "discord.exe", "kook.exe",
])
_add("media", [
    "vlc.exe", "potplayermini64.exe", "potplayermini.exe", "mpc-hc64.exe",
    "mpc-be64.exe", "kmplayer.exe", "mpv.exe", "iina.exe", "spotify.exe",
    "cloudmusic.exe", "qqmusic.exe", "kugou.exe", "foobar2000.exe",
    "bilibili.exe", "哔哩哔哩.exe", "iqiyi.exe", "youku.exe", "tencentvideo.exe",
    "wmplayer.exe", "movies & tv.exe", "photos.exe",
])
_add("chat", [
    "wechat.exe", "weixin.exe", "qq.exe", "tim.exe", "telegram.exe",
    "whatsapp.exe", "slack.exe", "line.exe", "signal.exe", "messenger.exe",
])
_add("remote", [
    "mstsc.exe", "teamviewer.exe", "anydesk.exe", "rustdesk.exe",
    "todesk.exe", "sunloginclient.exe", "parsec.exe", "vncviewer.exe",
])
_add("chat", [
    "wechat.exe", "weixin.exe", "qq.exe", "tim.exe", "telegram.exe",
    "whatsapp.exe", "slack.exe", "line.exe", "signal.exe", "messenger.exe",
    "feishu.exe", "dingtalk.exe",
])
_add("other", [
    "explorer.exe", "taskmgr.exe", "control.exe", "systemsettings.exe",
    "regedit.exe", "calc.exe", "notepad.exe",
])

# 标题关键词 -> 分类（浏览器里在干嘛）
_TITLE_HINTS: list[tuple[str, str]] = [
    ("github", "coding"), ("gitlab", "coding"), ("stack overflow", "coding"),
    ("stackoverflow", "coding"), ("leetcode", "coding"), ("掘金", "coding"),
    ("csdn", "coding"), ("博客园", "coding"), ("docs.", "coding"),
    ("api ", "coding"), ("localhost", "coding"), ("jupyter", "coding"),
    ("chatgpt", "coding"), ("claude", "coding"), ("deepseek", "coding"),
    ("kimi", "coding"), ("copilot", "coding"),
    ("youtube", "media"), ("bilibili", "media"), ("哔哩哔哩", "media"),
    ("netflix", "media"), ("爱奇艺", "media"), ("腾讯视频", "media"),
    ("优酷", "media"), ("抖音", "media"), ("tiktok", "media"),
    ("spotify", "media"), ("网易云音乐", "media"),
    ("腾讯会议", "meeting"), ("zoom", "meeting"), ("google meet", "meeting"),
    ("飞书会议", "meeting"), ("teams", "meeting"),
    ("gmail", "office"), ("outlook", "office"), ("飞书", "office"),
    ("notion", "office"), ("石墨", "office"), ("金山文档", "office"),
    ("淘宝", "other"), ("京东", "other"), ("知乎", "other"),
]


def classify(exe: str, title: str = "") -> str:
    """返回分类 key。exe 为空时按标题猜。"""
    exe = (exe or "").lower()
    cat = _EXE_RULES.get(exe)
    if cat == "browser" or not exe:
        low = (title or "").lower()
        for needle, hint in _TITLE_HINTS:
            if needle in low:
                return hint
        if cat:
            return cat
    if cat:
        return cat
    return "other"


def label(cat: str) -> str:
    return CATEGORY_LABELS.get(cat, CATEGORY_LABELS["other"])


def color(cat: str) -> str:
    return CATEGORY_COLORS.get(cat, CATEGORY_COLORS["other"])


def friendly_exe(exe: str) -> str:
    """把 code.exe 显示成 Code。"""
    if not exe:
        return "—"
    base = exe[:-4] if exe.lower().endswith(".exe") else exe
    return base[:1].upper() + base[1:]