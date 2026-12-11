"""摸鱼警长 · FishCop

Windows 久坐提醒小工具：
  · 定时喊你起来活动，打游戏时自动避开对局，局末立刻补发；
  · 提醒后不用按任何键，离开键盘就自动算「起来了」；
  · 只看公开的用户态 API，不注入、不读内存、不挂钩子，不碰游戏反作弊红线。
"""

from .config import APP_TAGLINE, APP_TITLE, APP_VERSION

__all__ = ["APP_TITLE", "APP_TAGLINE", "APP_VERSION"]
