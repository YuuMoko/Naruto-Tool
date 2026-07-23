import ctypes
import csv
import os
import sys
import time
import traceback
from collections import deque
from dataclasses import dataclass
from typing import Optional, Dict

import mss
import numpy as np
import win32gui
from PyQt6.QtCore import pyqtSignal, Qt, QThread, QTimer
from PyQt6.QtGui import QColor, QFont, QPainter, QPen, QPixmap
from PyQt6.QtWidgets import QApplication, QGraphicsOpacityEffect, QLabel, QMainWindow, QPushButton, QWidget
from pynput import keyboard

customConfig = {
    "countdown_time": 14.5,    # 倒计时时间,单位秒
    "detect_interval": 33,     # 检测间隔,单位毫秒
    "rgb_tolerance": 3,        # 色值容差
    "rgb_sum_threshold": 250,  # RGB总和判断亮暗的阈值
    "beans_rgb_log_enabled": True,          # 是否记录豆位采样点的RGB变化
    "beans_rgb_log_interval_ms": 100,       # RGB日志检查间隔
    "beans_rgb_log_change_threshold": 3,    # 任一颜色通道变化达到该值时写日志
    "beans_rgb_log_heartbeat_ms": 1000,     # 色彩稳定时的心跳记录间隔
    "clear_left_countdowns": "key.left",       # 清除左侧倒计时按键
    "clear_right_countdowns": "key.right",     # 清除右侧倒计时按键
    "clear_all_countdowns": "c",               # 清除全部倒计时按键
    "switch_left_detect_preset": "key.up",     # 切换左侧奥义点检测预设按键
    "switch_right_detect_preset": "key.down",  # 切换右侧奥义点检测预设按键

    # 主窗口
    "main_window_pos": (810, 200),   # 未找到游戏画面时的主窗口后备位置
    "main_window_y_offset": 200,     # 主窗口相对游戏画面顶部的逻辑像素偏移
    "main_window_size": (300, 150),  # 主窗口大小
    # 文本,几何参数,背景色,文本边框色,字体,字体大小,粗细设置,边框大小,边框圆角半径,不透明度
    "settings_button_config": ("设置", (15, 120, 50, 30), "#00FFFF", "#000000", "楷体", "20", "bold", "0", "10", 1.0),
    "close_button_config": ("关闭", (235, 120, 50, 30), "#FF0000", "#000000", "楷体", "20", "bold", "0", "10", 1.0),
    "left_detect_preset_switch_button_config": ("常规四豆", (75, 120, 70, 30), "#00FFFF", "#000000", "楷体", "14", "bold", "0", "10", 1.0),
    "right_detect_preset_switch_button_config": ("常规四豆", (155, 120, 70, 30), "#FF0000", "#000000", "楷体", "14", "bold", "0", "10", 1.0),

    "my_side_default": "left",       # 默认己方为左方
    "my_side_selected_border": "2px solid #FFD700",  # 己方选中时按钮边框样式

    # 设置窗口
    "show_scope_button_config": ("显示豆位", (200, 100, 100, 30), "#FFFFFF", "#885093", "楷体", "20", "bold", "2", "0", 1.0),
    "settings_ui_geometry": (810, 400, 300, 130),    # 设置窗口位置和大小
    "scope_label_geometry": (200, 0, 100, 100),      # 显示范围标签位置和大小
    "scope_pic_size": (100, 100)                     # 显示范围图片大小
}

emulator_window_profiles = [
    {
        "name": "MuMu",
        "main_title_keywords": ("MuMu安卓设备", "MuMu"),
        "main_classes": (),
        "render_titles": (),
        "render_classes": ("nemuwin",)
    },
    {
        "name": "雷电模拟器",
        "main_title_keywords": ("雷电模拟器", "LDPlayer"),
        "main_classes": ("LDPlayerMainFrame",),
        "render_titles": ("RenderWindow",),
        "render_classes": ("TheRender",)
    }
]

mode_config = {
    "label_geometry": (0, 0, 100, 100),
    "pic_size": (100, 100),
    "button_config": ("决斗场", (0, 100, 100, 30), "#FFFFFF", "#82CA6B", "楷体", "20", "bold", "2", "0", 1.0),
    "battle": {
        "text": "决斗场",
        "color": "#82CA6B",
        "switch": "exercise"
    },
    "exercise": {
        "text": "训练营",
        "color": "#F3A428",
        "switch": "battle"
    }
}

beans_detect_config = {
    "pos": {
        "battle": {
            "left": {
                1: (0.1079, 0.1155), 2: (0.1237, 0.1155), 3: (0.1395, 0.1155),
                4: (0.1554, 0.1155), 5: (0.1712, 0.1155), 6: (0.1870, 0.1155)
            },
            "right": {
                1: (0.8904, 0.1155), 2: (0.8746, 0.1155), 3: (0.8588, 0.1155),
                4: (0.8429, 0.1155), 5: (0.8271, 0.1155), 6: (0.8113, 0.1155)
            }
        },
        "exercise": {
            "left": {
                1: (0.0977, 0.1124), 2: (0.1136, 0.1124), 3: (0.1294, 0.1124),
                4: (0.1452, 0.1124), 5: (0.1610, 0.1124), 6: (0.1768, 0.1124)
            },
            "right": {
                1: (0.8695, 0.1124), 2: (0.8537, 0.1124), 3: (0.8379, 0.1124),
                4: (0.8220, 0.1124), 5: (0.8062, 0.1124), 6: (0.7904, 0.1124)
            }
        }
    },
    "presets": [
        {"text": "常规四豆", "total": 4, "y_offset": 0},
        {"text": "能量条四豆", "total": 4, "y_offset": 0.02},
        {"text": "六豆", "total": 6, "y_offset": 0},
    ]
}

fullscreen_fixed_beans_config = {
    "enabled": True,
    "screen_size": (3840, 2160),
    "rgb_sum_threshold": 220,
    "bean_spacing": 57,             # 相邻豆位的 X 差值：左侧递增 57px，右侧递减 57px
    "energy_bar_preset_index": 1,   # “能量条四豆”在 beans_detect_config["presets"] 中的索引
    "energy_bar_y_offset": 35,      # 能量条四豆相对同模式常规四豆的 Y 值偏差：向下 35px
    # 3840x2160 雷电全屏布局的屏幕绝对物理像素。
    # 每侧只记录第一颗豆的锚点：左侧为最左边 L1，右侧为最右边 R1。
    # L2-L6 向右按 bean_spacing 推导，R2-R6 向左按 bean_spacing 推导。
    "first_bean_pos": {
        "battle": {
            "left": (472, 281),   # 决斗场左侧最左边第一颗豆 L1
            "right": (3321, 281)  # 决斗场右侧最右边第一颗豆 R1
        },
        "exercise": {
            "left": (428, 258),   # 训练营左侧最左边第一颗豆 L1
            "right": (3239, 258)  # 训练营右侧最右边第一颗豆 R1
        }
    }
}

beans_label_config = {
    "content": {
        "left": {
            -1: ("", "#00000000", "#000000"),
            0: ("◇◇◇◇", "#00000000", "#1e3561"),
            1: ("◆◇◇◇", "#00000000", "#37d7eb"),
            2: ("◆◆◇◇", "#00000000", "#37d7eb"),
            3: ("◆◆◆◇", "#00000000", "#37d7eb"),
            4: ("◆◆◆◆", "#00000000", "#fe990c"),
            5: ("◆◆◆◆◆◇", "#00000000", "#D8200D"),
            6: ("◆◆◆◆◆◆", "#00000000", "#D8200D")
        },
        "right": {
            -1: ("", "#00000000", "#000000"),
            0: ("◇◇◇◇", "#00000000", "#1e3561"),
            1: ("◇◇◇◆", "#00000000", "#37d7eb"),
            2: ("◇◇◆◆", "#00000000", "#37d7eb"),
            3: ("◇◆◆◆", "#00000000", "#37d7eb"),
            4: ("◆◆◆◆", "#00000000", "#fe990c"),
            5: ("◇◆◆◆◆◆", "#00000000", "#D8200D"),
            6: ("◆◆◆◆◆◆", "#00000000", "#D8200D")
        }
    },
    "pos": {
        "left": (0, 0),
        "right": (150, 0)
    },
    "size": (150, 30),
    "label_config": ("#00000000", "#00000000", "楷体", "25", "bold", "0", "0", 1.0)
}

countdown_config = {
    "time_label_geometry": (100, 35, 100, 60),
    "time_label_config": ("#FFFFFF", "#000000", "楷体", "20", "bold", "2", "0", 1.0),
    "plus_button_config": ("增加延迟", (100, 0, 100, 35), "#FFFFFF", "#FF0000", "楷体", "20", "bold", "2", "0", 1.0),
    "dec_button_config": ("减少延迟", (100, 95, 100, 35), "#FFFFFF", "#0080FF", "楷体", "20", "bold", "2", "0", 1.0),
    "init_pos": {
        "left": (0, 30),
        "right": (250, 30)
    },
    "size": (50, 30),
    "label_config": ("#FFFFFF", "#FF0000", "楷体", "25", "bold", "0", "0", 1.0),
    "time_diff_label_geometry": (75, 90, 150, 30),
    "time_diff_label_config": ("#00000000", "#FFD700", "楷体", "20", "bold", "0", "0", 1.0),
}

special_scene = {
    "in_battle": {
        "pos": [(0.4763, 0.0331), (0.4842, 0.0321), (0.4814, 0.0402), (0.5249, 0.0402), (0.5299, 0.0341)],
        "min_rgb": (212, 13, 2),
        "max_rgb": (253, 37, 20)
    },
    "next_round": {
        "pos": [(0.4576, 0.6697), (0.5243, 0.6375), (0.4927, 0.7952), (0.5514, 0.7078), (0.5209, 0.7781), (0.5610, 0.8122), (0.5000, 0.8835)],
        "min_rgb": (250, 23, 2),
        "max_rgb": (253, 233, 5)
    },
    "end_battle": {
        "pos": [(0.0831, 0.0321), (0.1492, 0.0321), (0.6379, 0.0392), (0.7136, 0.0241)],
        "min_rgb": (250, 200, 2),
        "max_rgb": (253, 203, 5)
    },
    "in_exercise": {
        "pos": [(0.2932, 0.1024), (0.4565, 0.0873), (0.5186, 0.0833), (0.6757, 0.1084)],
        "min_rgb": (243, 243, 243),
        "max_rgb": (252, 252, 252)
    },
    "next_ninja": {
        "pos": [(0.5802, 0.8665), (0.6175, 0.8665), (0.6599, 0.8665), (0.6927, 0.8665)],
        "min_rgb": (243, 202, 2),
        "max_rgb": (251, 213, 5)
    }
}


def resource_path(relative_path):
    """
    使得打包后的环境和原始的开发环境，都能正确地定位到项目的资源文件
    """
    base_path = getattr(sys, '_MEIPASS', None)
    if not base_path:
        base_path = os.path.abspath(os.path.dirname(__file__))
    abs_path = os.path.join(base_path, relative_path)
    return os.path.normpath(abs_path)


def get_scaled_pic(pic_path, pic_size):
    """
    获取调整大小后的图片
    """
    pic = QPixmap(resource_path(pic_path))
    return pic.scaled(pic_size[0], pic_size[1],
                      Qt.AspectRatioMode.KeepAspectRatio,  # 宽高比保持策略
                      Qt.TransformationMode.SmoothTransformation)  # 平滑缩放算法


@dataclass
class Countdown:
    remaining_time: float
    end_time: float
    label: QLabel
    timer: QTimer


class KeyListener(QThread):
    key_pressed: pyqtSignal = pyqtSignal(str)

    def __init__(self):
        super().__init__()
        self.running = True
        self.listener = None

    def run(self):
        def on_press(key):
            if not self.running:
                return
            try:
                key_name = key.char if key.char is not None else str(key)
            except AttributeError:
                key_name = str(key)
            self.key_pressed.emit(key_name)

        self.listener = keyboard.Listener(on_press=on_press)
        self.listener.start()
        while self.running and self.listener.is_alive():
            self.msleep(100)
        if self.listener.is_alive():
            self.listener.stop()
        self.listener.join()

    def stop(self):
        self.running = False
        self.wait()


class GameLogicWorker(QThread):
    update_beans: pyqtSignal = pyqtSignal(str, int)
    launch_countdown: pyqtSignal = pyqtSignal(str)
    change_visible_state: pyqtSignal = pyqtSignal(str)
    clear_countdowns: pyqtSignal = pyqtSignal()

    def __init__(self):
        super().__init__()
        self.running = True
        self.hwnd = None
        self.game_area = None
        self.cur_mode = "battle"
        self.beans_detection = {}
        self.beans_detect_preset = {"left": 0, "right": 0}
        self.record_total = int(1000 / customConfig["detect_interval"])
        self.record_history = {
            "left": deque(maxlen=self.record_total),
            "right": deque(maxlen=self.record_total)
        }
        self.record_num = round(self.record_total / 3) + 1
        self.beans_rgb_log_file = None
        self.beans_rgb_log_writer = None
        self.beans_rgb_log_path = None
        self.beans_rgb_log_started_at = None
        self.beans_rgb_last_check_at = 0.0
        self.beans_rgb_last_flush_at = 0.0
        self.beans_rgb_last_samples = {}

    def _open_beans_rgb_log(self):
        """
        创建本次运行的豆位 RGB 变化日志。

        日志写到程序目录下的 logs 文件夹；源码运行时位于 Main.py 同级目录，
        打包运行时位于可执行文件同级目录。创建失败只禁用日志，不中断识别。
        """
        if not customConfig["beans_rgb_log_enabled"]:
            return

        if getattr(sys, "frozen", False):
            output_root = os.path.dirname(sys.executable)
        else:
            output_root = os.path.abspath(os.path.dirname(__file__))
        logs_dir = os.path.join(output_root, "logs")

        try:
            os.makedirs(logs_dir, exist_ok=True)
            file_name = f"beans_rgb_{time.strftime('%Y%m%d_%H%M%S')}_{os.getpid()}.csv"
            self.beans_rgb_log_path = os.path.join(logs_dir, file_name)
            self.beans_rgb_log_file = open(
                self.beans_rgb_log_path,
                "w",
                encoding="utf-8-sig",
                newline="",
                buffering=1
            )
            self.beans_rgb_log_writer = csv.writer(self.beans_rgb_log_file)
            self.beans_rgb_log_writer.writerow([
                "wall_time",
                "elapsed_seconds",
                "reason",
                "mode",
                "side",
                "bean_index",
                "screen_x",
                "screen_y",
                "red",
                "green",
                "blue",
                "rgb_sum",
                "threshold",
                "detected_bright",
                "detected_count",
                "preset",
                "position_source"
            ])
            self.beans_rgb_log_started_at = time.perf_counter()
            self.beans_rgb_last_check_at = 0.0
            self.beans_rgb_last_flush_at = self.beans_rgb_log_started_at
            self.beans_rgb_last_samples.clear()
            print(f"豆位RGB日志: {self.beans_rgb_log_path}")
        except OSError as error:
            print(f"无法创建豆位RGB日志: {error}")
            self.beans_rgb_log_file = None
            self.beans_rgb_log_writer = None

    def _close_beans_rgb_log(self):
        """
        刷新并关闭 RGB 日志文件，确保正常退出时不丢失末尾样本。
        """
        if self.beans_rgb_log_file is None:
            return
        try:
            self.beans_rgb_log_file.flush()
            self.beans_rgb_log_file.close()
        except OSError as error:
            print(f"关闭豆位RGB日志失败: {error}")
        finally:
            self.beans_rgb_log_file = None
            self.beans_rgb_log_writer = None

    def _log_beans_rgb(self, side, beans, pixels_rgb, is_bright, detected_count, now):
        """
        按颜色变化、亮暗状态变化或心跳间隔记录每颗豆的原始 RGB。

        使用最后一次实际写入的样本作为比较基准，小幅抖动会累积到阈值后记录，
        既保留色彩变化轨迹，也避免 33ms 检测循环产生过量重复日志。
        """
        if self.beans_rgb_log_writer is None:
            return

        preset_index = self.beans_detect_preset[side]
        preset_text = beans_detect_config["presets"][preset_index]["text"]
        change_threshold = customConfig["beans_rgb_log_change_threshold"]
        heartbeat_seconds = customConfig["beans_rgb_log_heartbeat_ms"] / 1000.0

        for offset, (pixel, bright) in enumerate(zip(pixels_rgb, is_bright), start=1):
            rgb = tuple(int(channel) for channel in pixel)
            bright = bool(bright)
            sample_key = (side, offset)
            previous = self.beans_rgb_last_samples.get(sample_key)

            if previous is None:
                reason = "init"
            else:
                previous_rgb, previous_bright, previous_written_at = previous
                max_channel_change = max(
                    abs(current - old)
                    for current, old in zip(rgb, previous_rgb)
                )
                if bright != previous_bright:
                    reason = "state_change"
                elif max_channel_change >= change_threshold:
                    reason = "color_change"
                elif now - previous_written_at >= heartbeat_seconds:
                    reason = "heartbeat"
                else:
                    continue

            screen_x = self.game_area["left"] + int(beans["x"][offset - 1])
            screen_y = self.game_area["top"] + int(beans["y"][offset - 1])
            self.beans_rgb_log_writer.writerow([
                time.strftime("%Y-%m-%d %H:%M:%S"),
                f"{now - self.beans_rgb_log_started_at:.3f}",
                reason,
                self.cur_mode,
                side,
                offset,
                screen_x,
                screen_y,
                rgb[0],
                rgb[1],
                rgb[2],
                sum(rgb),
                beans["rgb_sum_threshold"],
                int(bright),
                detected_count,
                preset_text,
                beans["position_source"]
            ])
            self.beans_rgb_last_samples[sample_key] = (rgb, bright, now)

        if now - self.beans_rgb_last_flush_at >= 1.0:
            try:
                self.beans_rgb_log_file.flush()
                self.beans_rgb_last_flush_at = now
            except OSError as error:
                print(f"刷新豆位RGB日志失败: {error}")

    @staticmethod
    def _get_window_identity(hwnd):
        """
        安全读取窗口标题和类名。

        某些模拟器子窗口会在枚举期间销毁或重建，因此读取失败时返回空字符串，
        避免一次窗口切换导致整个检测线程退出。
        """
        try:
            title = win32gui.GetWindowText(hwnd)
        except win32gui.error:
            title = ""
        try:
            class_name = win32gui.GetClassName(hwnd)
        except win32gui.error:
            class_name = ""
        return title, class_name

    @staticmethod
    def _get_client_size(hwnd):
        """
        返回指定窗口客户区尺寸；窗口无效或尺寸异常时返回 (0, 0)。
        """
        try:
            left, top, right, bottom = win32gui.GetClientRect(hwnd)
            return max(0, right - left), max(0, bottom - top)
        except win32gui.error:
            return 0, 0

    @staticmethod
    def _matches_main_window(title, class_name, profile):
        """
        根据窗口标题关键字或类名判断是否属于某个模拟器主窗口。
        """
        normalized_title = title.casefold()
        normalized_class = class_name.casefold()
        title_matched = any(
            keyword.casefold() in normalized_title
            for keyword in profile["main_title_keywords"]
        )
        class_matched = any(
            candidate.casefold() == normalized_class
            for candidate in profile["main_classes"]
        )
        return title_matched or class_matched

    def _find_render_candidate(self, main_hwnd, profile, allow_size_fallback):
        """
        在模拟器主窗口中选择真正的游戏渲染子窗口。

        优先使用已知渲染类名/标题；雷电版本更新导致类名变化时，仅对已经确认
        为模拟器的主窗口启用尺寸回退，选择面积最大的横屏子窗口。
        """
        known_classes = {name.casefold() for name in profile["render_classes"]}
        known_titles = {name.casefold() for name in profile["render_titles"]}
        candidates = []

        def collect(hwnd, _):
            try:
                if not win32gui.IsWindowVisible(hwnd):
                    return True
            except win32gui.error:
                return True

            width, height = self._get_client_size(hwnd)
            if width < 640 or height < 360:
                return True

            title, class_name = self._get_window_identity(hwnd)
            class_matched = class_name.casefold() in known_classes
            title_matched = title.casefold() in known_titles
            aspect_ratio = width / height
            looks_like_game_view = 1.2 <= aspect_ratio <= 2.4

            if class_matched or title_matched or (allow_size_fallback and looks_like_game_view):
                # 已知类名权重最高，其次为已知标题，最后才按画面面积回退。
                signature_score = (2 if class_matched else 0) + (1 if title_matched else 0)
                candidates.append((signature_score, width * height, hwnd, width, height))
            return True

        try:
            win32gui.EnumChildWindows(main_hwnd, collect, None)
        except win32gui.error:
            pass

        if not candidates:
            return None
        return max(candidates, key=lambda item: (item[0], item[1]))

    def detect_game_area(self):
        """
        自动定位 MuMu 或雷电模拟器的游戏渲染区域。

        雷电 14 仍可能沿用旧版窗口类名，也可能在更新后调整内部结构，因此先按
        已知特征匹配，再在确认过的主窗口内按横屏尺寸回退。多开时选择面积最大
        的可见游戏画面。
        """
        top_windows = []
        try:
            win32gui.EnumWindows(
                lambda hwnd, _: top_windows.append(hwnd) or True,
                None
            )
        except win32gui.error:
            print("无法枚举桌面窗口")
            return False

        render_candidates = []
        for main_hwnd in top_windows:
            try:
                if not win32gui.IsWindowVisible(main_hwnd):
                    continue
            except win32gui.error:
                continue

            title, class_name = self._get_window_identity(main_hwnd)
            for profile in emulator_window_profiles:
                main_matched = self._matches_main_window(title, class_name, profile)
                candidate = self._find_render_candidate(main_hwnd, profile, main_matched)
                if candidate is None:
                    continue

                signature_score, area, render_hwnd, width, height = candidate
                # 主窗口与渲染窗口特征同时命中时最可信；否则保留面积最大的候选。
                confidence = (2 if main_matched else 0) + signature_score
                render_candidates.append(
                    (confidence, area, profile["name"], render_hwnd, width, height)
                )

        if not render_candidates:
            print("未找到 MuMu 或雷电模拟器的游戏渲染窗口，请检查模拟器是否已打开")
            return False

        _, _, emulator_name, self.hwnd, w, h = max(
            render_candidates,
            key=lambda item: (item[0], item[1])
        )

        if w <= 1280 or h <= 720:
            print(f"{emulator_name} 游戏画面过小，当前为 {w}x{h}，请放大模拟器窗口")
            return False

        try:
            x, y = win32gui.ClientToScreen(self.hwnd, (0, 0))
        except win32gui.error:
            print(f"无法读取 {emulator_name} 游戏画面的屏幕位置")
            return False

        self.game_area = {"left": x, "top": y, "width": w, "height": h}
        render_title, render_class = self._get_window_identity(self.hwnd)
        print(
            f"已连接{emulator_name}: {w}x{h}, "
            f"窗口类={render_class or '<未知>'}, 标题={render_title or '<无标题>'}"
        )
        return True

    def _init_scene_detection_arrays(self):
        self.scene_detection = {}
        for name, data in special_scene.items():
            coords = np.array(data["pos"])
            self.scene_detection[name] = {
                "x": np.rint(coords[:, 0] * self.game_area["width"]).astype(int),
                "y": np.rint(coords[:, 1] * self.game_area["height"]).astype(int),
                "min_rgb": np.array(data["min_rgb"]),
                "max_rgb": np.array(data["max_rgb"])
            }

    def _build_beans_detection_arrays_by_side(self, mode, side):
        """
        构建指定模式、指定侧的豆位采样数组。

        3840x2160 雷电全屏布局下，所有预设都以当前模式的常规四豆为基准：
        六豆按相同横向间距向外补齐，能量条四豆仅向下偏移。
        其他布局或固定点越界时回退到原有比例坐标。
        """
        preset = beans_detect_config["presets"][self.beans_detect_preset[side]]
        beans_detect_pos = beans_detect_config["pos"][mode][side]
        total = preset["total"]
        y_offset = preset["y_offset"]

        if fullscreen_fixed_beans_config["enabled"]:
            preset_index = self.beans_detect_preset[side]
            first_bean_pos = fullscreen_fixed_beans_config["first_bean_pos"][mode][side]
            spacing = fullscreen_fixed_beans_config["bean_spacing"]
            direction = 1 if side == "left" else -1
            fixed_y_offset = (
                fullscreen_fixed_beans_config["energy_bar_y_offset"]
                if preset_index == fullscreen_fixed_beans_config["energy_bar_preset_index"]
                else 0
            )

            # 所有豆位均由第一颗锚点生成，四豆与六豆因此始终保持相同间距。
            fixed_screen_pos = {
                index: (
                    first_bean_pos[0] + direction * spacing * (index - 1),
                    first_bean_pos[1] + fixed_y_offset
                )
                for index in range(1, total + 1)
            }
            local_coords = [
                (
                    fixed_screen_pos[index][0] - self.game_area["left"],
                    fixed_screen_pos[index][1] - self.game_area["top"]
                )
                for index in range(1, total + 1)
            ]
            fixed_x = np.array([coord[0] for coord in local_coords], dtype=int)
            fixed_y = np.array([coord[1] for coord in local_coords], dtype=int)
            points_inside_game = (
                np.all((fixed_x >= 0) & (fixed_x < self.game_area["width"])) and
                np.all((fixed_y >= 0) & (fixed_y < self.game_area["height"]))
            )
            if points_inside_game:
                return {
                    "x": fixed_x,
                    "y": fixed_y,
                    "total": total,
                    "rgb_sum_threshold": fullscreen_fixed_beans_config["rgb_sum_threshold"],
                    "position_source": "fullscreen_fixed"
                }
            print(
                "全屏固定豆位超出游戏画面，已回退到比例坐标；"
                f"当前游戏区域={self.game_area}"
            )

        coords = [beans_detect_pos[i] for i in range(1, total + 1)]
        coords_np = np.array(coords)

        return {
            "x": np.rint(coords_np[:, 0] * self.game_area["width"]).astype(int),
            "y": np.rint((coords_np[:, 1] + y_offset) * self.game_area["height"]).astype(int),
            "total": total,
            "rgb_sum_threshold": customConfig["rgb_sum_threshold"],
            "position_source": "relative"
        }

    def _init_beans_detection_arrays(self):
        for mode in ["battle", "exercise"]:
            self.beans_detection[mode] = {}
            for side in ["left", "right"]:
                self.beans_detection[mode][side] = self._build_beans_detection_arrays_by_side(mode, side)

    def set_beans_detect_preset(self, side, preset_index):
        self.beans_detect_preset[side] = preset_index
        for mode in ["battle", "exercise"]:
            self.beans_detection[mode][side] = self._build_beans_detection_arrays_by_side(mode, side)

    def run(self):
        if not self.detect_game_area():
            return
        self._init_scene_detection_arrays()
        self._init_beans_detection_arrays()
        self._open_beans_rgb_log()

        try:
            with mss.mss() as sct:
                while self.running:
                    try:
                        start_time = time.perf_counter()
                        sct_img = sct.grab(self.game_area)
                        img = np.array(sct_img)

                        if self.cur_mode == "battle":
                            if self.detect_scene(img, "in_battle"):
                                self.change_visible_state.emit("H2S")
                                self.detect_beans(img)
                            elif (self.detect_scene(img, "next_round") or
                                  self.detect_scene(img, "end_battle")):
                                self.clear_countdowns.emit()
                                self.change_visible_state.emit("V2H")
                        elif self.cur_mode == "exercise":
                            if self.detect_scene(img, "in_exercise"):
                                self.change_visible_state.emit("H2S")
                                self.detect_beans(img)
                            elif self.detect_scene(img, "next_ninja"):
                                self.clear_countdowns.emit()
                                self.change_visible_state.emit("V2H")

                        elapsed_time = (time.perf_counter() - start_time) * 1000
                        sleep_time = max(1, customConfig["detect_interval"] - elapsed_time)
                        self.msleep(int(sleep_time))

                    except Exception as e:
                        print(f"Logic Error: {e}")
                        traceback.print_exc()
                        self.msleep(100)
        finally:
            self._close_beans_rgb_log()

    def detect_scene(self, img, scene_name):
        scene = self.scene_detection[scene_name]
        pixels_bgra = img[scene["y"], scene["x"]]
        pixels_rgb = pixels_bgra[:, [2, 1, 0]]

        tol = customConfig["rgb_tolerance"]
        mask = (pixels_rgb >= (scene["min_rgb"] - tol)) & \
               (pixels_rgb <= (scene["max_rgb"] + tol))
        return np.all(mask)

    def detect_beans(self, img):
        now = time.perf_counter()
        log_interval_seconds = customConfig["beans_rgb_log_interval_ms"] / 1000.0
        should_log_rgb = (
            self.beans_rgb_log_writer is not None and
            now - self.beans_rgb_last_check_at >= log_interval_seconds
        )

        for side in ["left", "right"]:
            beans = self.beans_detection[self.cur_mode][side]
            total = beans["total"]
            pixels_bgra = img[beans["y"], beans["x"]]
            pixels_rgb = pixels_bgra[:, [2, 1, 0]]
            rgb_sum = np.sum(pixels_rgb, axis=1)
            is_bright = rgb_sum > beans["rgb_sum_threshold"]  # 判断有无豆的核心逻辑

            if np.all(is_bright[:total]):
                count = total
            else:
                count = int(np.argmax(~is_bright[:total]))

            if should_log_rgb:
                self._log_beans_rgb(side, beans, pixels_rgb, is_bright, count, now)

            self.update_beans.emit(side, count)
            self.record_history[side].append(count)
            self.detect_substitution(side)

        if should_log_rgb:
            self.beans_rgb_last_check_at = now

    def detect_substitution(self, side):
        history = self.record_history[side]

        if len(history) < 2 * self.record_num:
            return

        history_list = list(history)
        before = history_list[:self.record_num]
        after = history_list[-self.record_num:]
        before_val = before[0]
        after_val = after[0]

        if all(x == before_val for x in before) and all(x == after_val for x in after):
            if (before_val - after_val) == 1:
                self.launch_countdown.emit(side)
                self.record_history[side].clear()

    def stop(self):
        self.running = False
        self.wait()


class BeansDebugOverlay(QWidget):
    """
    在游戏渲染区域上标出当前实际使用的奥义点采样坐标。

    叠加层透明、置顶并穿透鼠标输入，只承担调试显示，不参与截图识别。
    """

    def __init__(self, game_area, points_provider, status_provider):
        super().__init__()
        self.points_provider = points_provider
        self.status_provider = status_provider
        self.game_area = dict(game_area)
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint |
            Qt.WindowType.Tool |
            Qt.WindowType.WindowStaysOnTopHint |
            Qt.WindowType.WindowTransparentForInput
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.sync_game_area(game_area)

    def sync_game_area(self, game_area):
        """
        使用 Win32 物理像素让叠加层与模拟器游戏客户区完全重合。

        mss 和 ClientToScreen 返回物理像素，而 Qt6 的 QWidget.setGeometry 使用
        DPI 缩放后的逻辑坐标。直接混用会在 125%/150% 缩放下产生偏移，因此
        优先通过原生 SetWindowPos 定位；失败时才按当前窗口 DPI 换算给 Qt。
        """
        self.game_area = dict(game_area)
        hwnd = int(self.winId())
        native_hwnd = ctypes.c_void_p(hwnd)
        swp_no_activate = 0x0010
        swp_no_owner_z_order = 0x0200
        hwnd_topmost = ctypes.c_void_p(-1)

        try:
            positioned = bool(
                ctypes.windll.user32.SetWindowPos(
                    native_hwnd,
                    hwnd_topmost,
                    game_area["left"],
                    game_area["top"],
                    game_area["width"],
                    game_area["height"],
                    swp_no_activate | swp_no_owner_z_order
                )
            )
        except (AttributeError, OSError):
            positioned = False

        if not positioned:
            try:
                dpi = ctypes.windll.user32.GetDpiForWindow(native_hwnd)
            except (AttributeError, OSError):
                dpi = 96
            dpi_scale = max(1.0, dpi / 96.0)
            self.setGeometry(
                round(game_area["left"] / dpi_scale),
                round(game_area["top"] / dpi_scale),
                round(game_area["width"] / dpi_scale),
                round(game_area["height"] / dpi_scale)
            )

        self.update()

    @staticmethod
    def physical_point_to_painter(point_x, point_y, physical_size, painter_size):
        """
        把 mss 截图内的物理像素转换为 QPainter 使用的逻辑坐标。

        以实际窗口尺寸计算比例，不假设固定 DPI；因此 100%、125%、150% 缩放
        以及不同 DPI 的多显示器都使用同一条换算路径。
        """
        physical_width = max(1, physical_size[0])
        physical_height = max(1, physical_size[1])
        scale_x = painter_size[0] / physical_width
        scale_y = painter_size[1] / physical_height
        return round(point_x * scale_x), round(point_y * scale_y)

    def paintEvent(self, event):
        """
        绘制左右豆位的圆圈、中心十字和序号标签。

        十字中心空隙就是真正读取 RGB 的单像素位置；圆圈仅用于增强可见性。
        """
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setFont(QFont("Arial", 12, QFont.Weight.Bold))

        status_text = self.status_provider()
        painter.setPen(QPen(QColor("#000000"), 5))
        painter.drawText(20, 30, status_text)
        painter.setPen(QPen(QColor("#FFD700"), 2))
        painter.drawText(20, 30, status_text)

        radius = 13
        crosshair_size = 18
        center_gap = 5
        side_colors = {
            "left": QColor("#00FFFF"),
            "right": QColor("#FF4040")
        }
        physical_size = (self.game_area["width"], self.game_area["height"])
        painter_size = (self.width(), self.height())

        for point in self.points_provider():
            # 识别点是 mss 截图内的物理像素；QPainter 使用 Qt 逻辑坐标。
            x, y = self.physical_point_to_painter(
                point["x"],
                point["y"],
                physical_size,
                painter_size
            )
            text = point["label"]
            color = side_colors[point["side"]]

            # 先画黑色粗线作为描边，确保亮色豆和白色特效上仍然清晰可见。
            painter.setPen(QPen(QColor("#000000"), 5))
            painter.drawEllipse(x - radius, y - radius, radius * 2, radius * 2)
            painter.drawLine(x - crosshair_size, y, x - center_gap, y)
            painter.drawLine(x + center_gap, y, x + crosshair_size, y)
            painter.drawLine(x, y - crosshair_size, x, y - center_gap)
            painter.drawLine(x, y + center_gap, x, y + crosshair_size)
            painter.drawText(x + radius + 4, y - radius, text)

            painter.setPen(QPen(color, 2))
            painter.drawEllipse(x - radius, y - radius, radius * 2, radius * 2)
            painter.drawLine(x - crosshair_size, y, x - center_gap, y)
            painter.drawLine(x + center_gap, y, x + crosshair_size, y)
            painter.drawLine(x, y - crosshair_size, x, y - center_gap)
            painter.drawLine(x, y + center_gap, x, y + crosshair_size)
            painter.drawText(x + radius + 4, y - radius, text)

        painter.end()


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()

        self.setGeometry(customConfig["main_window_pos"][0], customConfig["main_window_pos"][1],
                         customConfig["main_window_size"][0], customConfig["main_window_size"][1])
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint |  # 移除窗口的所有边框和标题栏
            Qt.WindowType.WindowStaysOnTopHint  # 将窗口设置为总在最顶层
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)  # 将窗口的背景设置为完全透明

        self.startup_failed = False

        self.drag_pos = None
        self.settings_ui = None
        self.mode_pic_label = None
        self.switch_mode_button = None
        self.countdown_time_label = None
        self.beans_debug_overlay = None
        self.beans_debug_button = None

        self.time_diff_label = None
        self.settings_button = self.create_button(customConfig["settings_button_config"], self.show_settings_ui)
        self.close_button = self.create_button(customConfig["close_button_config"], self.close)
        self.preset_buttons = {
            "left": self.create_button(customConfig["left_detect_preset_switch_button_config"],
                                       lambda: self.switch_beans_detect_preset("left")),
            "right": self.create_button(customConfig["right_detect_preset_switch_button_config"],
                                        lambda: self.switch_beans_detect_preset("right")),
        }
        for side in ["left", "right"]:
            self.preset_buttons[side].setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
            self.preset_buttons[side].customContextMenuRequested.connect(
                lambda pos, s=side: self.select_my_side(s)
            )

        self.cur_mode = "battle"
        self.my_side = customConfig["my_side_default"]
        self.beans: Dict[str, Optional[QLabel]] = {
            "left": None,
            "right": None
        }
        self.countdowns = {
            "left": [],
            "right": []
        }

        self.update_my_side_indicator()
        self.init_beans()

        self.logic_worker = GameLogicWorker()
        self.logic_worker.update_beans.connect(self.update_beans)
        self.logic_worker.launch_countdown.connect(self.create_countdown)
        self.logic_worker.change_visible_state.connect(self.change_beans_visible_state)
        self.logic_worker.clear_countdowns.connect(self.clear_countdowns)
        self.logic_worker.start()

        self.key_listener = KeyListener()
        self.key_listener.key_pressed.connect(self.pressed_key_event)
        self.key_listener.start()

        self.time_diff_timer = QTimer(self)
        self.time_diff_timer.setInterval(100)
        self.time_diff_timer.timeout.connect(self.update_time_diff)
        self.time_diff_timer.start()

        time.sleep(1)
        if not self.logic_worker.game_area:
            print("请先运行模拟器启动游戏")
            self.startup_failed = True
            self.close()
        else:
            # 主窗口真正 show() 后再读取原生尺寸，确保 DPI 缩放下仍能准确居中。
            QTimer.singleShot(0, self.position_main_window)

    def position_main_window(self):
        """
        将悬浮窗放在游戏画面水平中央，并保持配置的纵向位置。

        game_area 是 Win32 物理像素，而 main_window_y_offset 沿用 Qt 逻辑像素；
        使用窗口实际 DPI 换算纵向偏移，再通过 SetWindowPos 原生定位。
        """
        game_area = self.logic_worker.game_area
        if not game_area:
            return

        hwnd = int(self.winId())
        try:
            left, top, right, bottom = win32gui.GetWindowRect(hwnd)
            window_width = right - left
            dpi = ctypes.windll.user32.GetDpiForWindow(hwnd) or 96
            y_offset = round(customConfig["main_window_y_offset"] * dpi / 96)
            target_x = game_area["left"] + (game_area["width"] - window_width) // 2
            target_y = game_area["top"] + y_offset

            swp_no_size = 0x0001
            swp_no_z_order = 0x0004
            swp_no_activate = 0x0010
            ctypes.windll.user32.SetWindowPos(
                hwnd,
                0,
                target_x,
                target_y,
                0,
                0,
                swp_no_size | swp_no_z_order | swp_no_activate
            )
        except (OSError, win32gui.error):
            print("无法自动居中悬浮窗，已保留后备位置")

    def reset(self):
        for side in ["left", "right"]:
            self.update_beans(side, -1)
            self.logic_worker.record_history[side].clear()
            self.clear_countdown(side)
            self.clear_time_diff()

    def pressed_key_event(self, event):
        """
        按键事件
        """
        if event.lower() == customConfig["clear_left_countdowns"]:
            self.clear_countdown("left")
        elif event.lower() == customConfig["clear_right_countdowns"]:
            self.clear_countdown("right")
        elif event.lower() == customConfig["clear_all_countdowns"]:
            self.clear_countdown("left")
            self.clear_countdown("right")
        elif event.lower() == customConfig["switch_left_detect_preset"]:
            self.switch_beans_detect_preset("left")
        elif event.lower() == customConfig["switch_right_detect_preset"]:
            self.switch_beans_detect_preset("right")

    def mousePressEvent(self, event):
        """
        鼠标按下事件，记录拖拽起始位置
        """
        if event.button() == Qt.MouseButton.LeftButton:
            self.drag_pos = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            event.accept()

    def mouseMoveEvent(self, event):
        """
        鼠标移动事件，实现窗口拖拽
        """
        if event.buttons() == Qt.MouseButton.LeftButton and self.drag_pos is not None:
            self.move(event.globalPosition().toPoint() - self.drag_pos)
            event.accept()

    def closeEvent(self, event):
        """
        窗口关闭事件，确保线程被正确停止
        """
        self.key_listener.stop()
        self.logic_worker.stop()
        self.time_diff_timer.stop()
        if self.beans_debug_overlay is not None:
            self.beans_debug_overlay.close()
        super().closeEvent(event)

    def create_button(self, button_config, click_callback, parent=None):
        """
        创建按钮
        """
        text, geometry, bg_color, color, font_family, font_size, font_weight, border_size, border_radius, opacity = button_config
        button: QPushButton = QPushButton(text, parent if parent is not None else self)
        button.setGeometry(*geometry)
        button.setStyleSheet(f"""
            background-color: {bg_color};
            color: {color};
            font-family: "{font_family}";
            font-size: {font_size}px;
            font-weight: {font_weight};
            border: {border_size} solid {color};
            border-radius: {border_radius}px;
        """)
        opacity_effect = QGraphicsOpacityEffect(button)
        opacity_effect.setOpacity(opacity)
        button.setGraphicsEffect(opacity_effect)
        button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        button.clicked.connect(click_callback)
        return button

    def create_label(self, content, geometry, label_config=None, parent=None):
        """
        创建标签
        """
        if isinstance(content, QPixmap):
            label = QLabel(parent if parent is not None else self)
            label.setGeometry(*geometry)
            label.setPixmap(content)
        else:
            bg_color, color, font_family, font_size, font_weight, border_size, border_radius, opacity = label_config
            label = QLabel(content, parent if parent is not None else self)
            label.setGeometry(*geometry)
            label.setStyleSheet(f"""
                background-color: {bg_color};
                color: {color};
                font-family: "{font_family}";
                font-size: {font_size}px;
                font-weight: {font_weight};
                border: {border_size} solid {color};
                border-radius: {border_radius}px;
            """)
            label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            opacity_effect = QGraphicsOpacityEffect(label)
            opacity_effect.setOpacity(opacity)
            label.setGraphicsEffect(opacity_effect)
        return label

########################################################设置-相关########################################################
    def show_settings_ui(self):
        """
        显示设置界面
        """
        if self.settings_ui is None:
            self.settings_ui = QWidget()
            self.settings_ui.setWindowTitle("设置")
            self.settings_ui.setGeometry(*customConfig["settings_ui_geometry"])

            self.mode_pic_label = self.create_label(get_scaled_pic("resource/battle.png", mode_config["pic_size"]),
                                                    mode_config["label_geometry"], parent=self.settings_ui)
            self.switch_mode_button = self.create_button(mode_config["button_config"], self.switch_mode, self.settings_ui)

            self.countdown_time_label = self.create_label(f"{customConfig['countdown_time']} 秒",
                                                          countdown_config["time_label_geometry"],
                                                          countdown_config["time_label_config"], self.settings_ui)
            self.create_button(countdown_config["plus_button_config"], lambda: self.adjust_countdown(0.1), self.settings_ui)
            self.create_button(countdown_config["dec_button_config"], lambda: self.adjust_countdown(-0.1), self.settings_ui)

            self.create_label(get_scaled_pic("resource/show_scope.png", customConfig["scope_pic_size"]),
                              customConfig["scope_label_geometry"], parent=self.settings_ui)
            self.beans_debug_button = self.create_button(
                customConfig["show_scope_button_config"],
                self.toggle_beans_debug_overlay,
                self.settings_ui
            )

        if self.settings_ui.isVisible():
            self.settings_ui.hide()
        else:
            self.settings_ui.show()

    def switch_mode(self):
        """
        切换模式
        """
        switched_mode = mode_config[self.cur_mode]["switch"]
        self.logic_worker.cur_mode = switched_mode
        self.cur_mode = switched_mode

        mode_pic = get_scaled_pic(f"resource/{switched_mode}.png", mode_config["pic_size"])
        self.mode_pic_label.setPixmap(mode_pic)
        switched_color = mode_config[switched_mode]['color']
        btn_cfg = mode_config["button_config"]
        self.switch_mode_button.setText(f"{mode_config[switched_mode]['text']}")
        self.switch_mode_button.setStyleSheet(f"""
            background-color: {btn_cfg[2]};
            color: {switched_color};
            font-family: "{btn_cfg[4]}";
            font-size: {btn_cfg[5]}px;
            font-weight: {btn_cfg[6]};
            border: {btn_cfg[7]} solid {switched_color};
            border-radius: {btn_cfg[8]}px;
        """)

        self.reset()
        self.refresh_beans_debug_overlay()

    def adjust_countdown(self, adjust_time):
        """
        调整倒计时时间
        """
        customConfig["countdown_time"] += adjust_time
        self.countdown_time_label.setText(f"{customConfig['countdown_time']:.1f} 秒")

    def get_beans_debug_points(self):
        """
        返回当前模式和预设真正使用的豆位局部坐标。

        坐标直接读取识别线程初始化后的 NumPy 数组，确保调试标记与 RGB 采样点
        共用同一份数据，避免参考图和真实识别位置不一致。
        """
        mode_detection = self.logic_worker.beans_detection.get(self.cur_mode, {})
        points = []
        for side in ["left", "right"]:
            detection = mode_detection.get(side)
            if not detection:
                continue
            for index, (x, y) in enumerate(zip(detection["x"], detection["y"]), start=1):
                points.append({
                    "side": side,
                    "label": f"{'L' if side == 'left' else 'R'}{index}",
                    "x": int(x),
                    "y": int(y)
                })
        return points

    def get_beans_debug_status(self):
        """
        返回调试层状态文字，明确当前模式和左右豆位预设。

        训练营与决斗场使用不同坐标；把状态直接显示在游戏画面上，可以快速发现
        “画面是训练营、程序仍在决斗场模式”这类配置错配。
        """
        mode_text = mode_config[self.cur_mode]["text"]
        presets = beans_detect_config["presets"]
        left_preset = presets[self.logic_worker.beans_detect_preset["left"]]["text"]
        right_preset = presets[self.logic_worker.beans_detect_preset["right"]]["text"]
        mode_detection = self.logic_worker.beans_detection.get(self.cur_mode, {})
        sources = {
            detection.get("position_source")
            for detection in mode_detection.values()
            if detection
        }
        source_text = "全屏固定豆尖" if "fullscreen_fixed" in sources else "比例豆位"
        return (
            f"豆位调试：{mode_text} | 左：{left_preset} | "
            f"右：{right_preset} | {source_text}"
        )

    def toggle_beans_debug_overlay(self):
        """
        显示或隐藏豆位调试叠加层。

        模拟器尚未定位时不创建窗口，防止调试层错误覆盖整个桌面。
        """
        game_area = self.logic_worker.game_area
        if not game_area:
            print("游戏画面尚未定位，无法显示豆位")
            return

        if self.beans_debug_overlay is None:
            self.beans_debug_overlay = BeansDebugOverlay(
                game_area,
                self.get_beans_debug_points,
                self.get_beans_debug_status
            )

        if self.beans_debug_overlay.isVisible():
            self.beans_debug_overlay.hide()
            if self.beans_debug_button is not None:
                self.beans_debug_button.setText("显示豆位")
            return

        self.beans_debug_overlay.show()
        # show() 后再次走原生定位，避免 Qt 在创建原生窗口时恢复旧的逻辑几何。
        self.beans_debug_overlay.sync_game_area(game_area)
        self.beans_debug_overlay.raise_()
        print(
            "[豆位调试] "
            f"游戏物理区域={game_area['left']},{game_area['top']} "
            f"{game_area['width']}x{game_area['height']}; "
            f"叠加层逻辑尺寸={self.beans_debug_overlay.width()}x"
            f"{self.beans_debug_overlay.height()}; "
            f"DPR={self.beans_debug_overlay.devicePixelRatioF():.2f}; "
            f"{self.get_beans_debug_status()}"
        )
        if self.beans_debug_button is not None:
            self.beans_debug_button.setText("隐藏豆位")

    def refresh_beans_debug_overlay(self):
        """
        模式或豆位预设变化后刷新当前可见的调试标记。
        """
        if self.beans_debug_overlay is not None and self.beans_debug_overlay.isVisible():
            self.beans_debug_overlay.sync_game_area(self.logic_worker.game_area)
            self.beans_debug_overlay.update()

#######################################################奥义点相关########################################################
    def init_beans(self):
        """
        初始化奥义点
        """
        for side in self.beans:
            pos = beans_label_config["pos"][side]
            size = beans_label_config["size"]
            geometry = (pos[0], pos[1], size[0], size[1])
            self.beans[side] = self.create_label("", geometry, beans_label_config["label_config"])
            self.beans[side].show()

    def update_beans(self, side, count):
        """
        更新奥义点
        """
        if count < -1:
            return
        content = beans_label_config["content"][side][count]
        text = content[0]
        bg_color = content[1]
        text_color = content[2]
        label_cfg = beans_label_config["label_config"]
        self.beans[side].setText(text)
        self.beans[side].setStyleSheet(f"""
            background-color: {bg_color};
            color: {text_color};
            font-family: "{label_cfg[2]}";
            font-size: {label_cfg[3]}px;
            font-weight: {label_cfg[4]};
            border: {label_cfg[5]} solid {text_color};
            border-radius: {label_cfg[6]}px;
        """)

    def switch_beans_detect_preset(self, side):
        """
        切换指定侧的奥义点检测预设
        """
        presets = beans_detect_config["presets"]
        cur = (self.logic_worker.beans_detect_preset[side] + 1) % len(presets)
        self.logic_worker.set_beans_detect_preset(side, cur)

        preset = presets[cur]
        button = self.preset_buttons[side]
        button.setText(f"{preset['text']}")

        self.reset()
        self.refresh_beans_debug_overlay()

    def change_beans_visible_state(self, change):
        for side in self.beans:
            if change == "H2S":
                if self.beans[side].isHidden():
                    self.beans[side].show()
            elif change == "V2H":
                if self.beans[side].isVisible():
                    self.beans[side].hide()

#######################################################倒计时相关########################################################
    def cal_new_countdown_pos(self, side):
        """
        计算新倒计时位置
        """
        visible_countdowns = [countdown for countdown in self.countdowns[side] if countdown.label.isVisible()]
        x, init_y = countdown_config["init_pos"][side]
        offset_y = len(visible_countdowns) * countdown_config["size"][1]
        return x, init_y + offset_y

    def create_countdown(self, side):
        """
        创建倒计时
        """
        remaining_time = customConfig["countdown_time"]
        pos = self.cal_new_countdown_pos(side)
        size = countdown_config["size"]
        geometry = (pos[0], pos[1], size[0], size[1])

        label = self.create_label(f"{remaining_time:.1f}", geometry, countdown_config["label_config"])
        label.show()

        timer: QTimer = QTimer(self)
        timer.setInterval(100)
        countdown = Countdown(
            remaining_time=remaining_time,
            end_time=time.perf_counter() + remaining_time,
            label=label,
            timer=timer
        )
        self.countdowns[side].append(countdown)
        timer.timeout.connect(lambda: self.update_countdown(side, countdown))
        timer.start()

    def update_countdown(self, side, countdown):
        """
        更新倒计时
        """
        countdown.remaining_time = max(0, countdown.end_time - time.perf_counter())
        countdown.label.setText(f"{countdown.remaining_time:.1f}")
        if countdown.remaining_time < 0.01:
            self.delete_countdown(side, countdown)

    def clear_countdowns(self):
        self.clear_countdown("left")
        self.clear_countdown("right")

    def clear_countdown(self, side):
        """
        清空指定侧所有倒计时
        """
        countdowns = self.countdowns[side]
        for countdown in list(reversed(countdowns)):
            self.delete_countdown(side, countdown)

    def delete_countdown(self, side, countdown):
        """
        删除指定倒计时
        """
        countdowns = self.countdowns[side]
        timer = countdown.timer
        label = countdown.label
        timer.stop()
        label.hide()
        label.deleteLater()
        if countdown in countdowns:
            countdowns.remove(countdown)

######################################################替身时差相关########################################################
    def select_my_side(self, side):
        """
        右键选择己方
        """
        self.my_side = side
        self.update_my_side_indicator()

    def update_my_side_indicator(self):
        """
        更新己方选中的视觉指示（为选中方的按钮添加边框）
        """
        for s in ["left", "right"]:
            button = self.preset_buttons[s]
            btn_cfg = customConfig[f"{s}_detect_preset_switch_button_config"]
            if s == self.my_side:
                border = customConfig["my_side_selected_border"]
            else:
                border = f"{btn_cfg[7]} solid {btn_cfg[3]}"
            button.setStyleSheet(f"""
                background-color: {btn_cfg[2]};
                color: {btn_cfg[3]};
                font-family: "{btn_cfg[4]}";
                font-size: {btn_cfg[5]}px;
                font-weight: {btn_cfg[6]};
                border: {border};
                border-radius: {btn_cfg[8]}px;
            """)

    def get_side_countdown_value(self, side):
        """
        获取指定侧的替身倒计时值，无倒计时返回0
        """
        countdowns = self.countdowns[side]
        if not countdowns:
            return 0
        return countdowns[0].remaining_time

    def update_time_diff(self):
        """
        更新替身时间差显示，双方均无倒计时时隐藏标签
        """
        opponent_side = "right" if self.my_side == "left" else "left"
        my_val = self.get_side_countdown_value(self.my_side)
        opp_val = self.get_side_countdown_value(opponent_side)

        if my_val == 0 and opp_val == 0:
            self.clear_time_diff()
            return

        diff = opp_val - my_val
        sign = "+" if diff > 0 else ""
        text = f"替身时差: {sign}{diff:.1f}"
        if diff > 0.05:
            text_color = "#00FF00"
        elif diff < -0.05:
            text_color = "#FF0000"
        else:
            text_color = "#FFD700"

        if self.time_diff_label is None:
            self.time_diff_label = self.create_label(
                text,
                countdown_config["time_diff_label_geometry"],
                countdown_config["time_diff_label_config"]
            )
            self.time_diff_label.show()
        else:
            self.time_diff_label.setText(text)

        diff_cfg = countdown_config["time_diff_label_config"]
        self.time_diff_label.setStyleSheet(f"""
            background-color: {diff_cfg[0]};
            color: {text_color};
            font-family: "{diff_cfg[2]}";
            font-size: {diff_cfg[3]}px;
            font-weight: {diff_cfg[4]};
            border: {diff_cfg[5]} solid {text_color};
            border-radius: {diff_cfg[6]}px;
        """)

    def clear_time_diff(self):
        """
        清除替身时间差显示
        """
        if self.time_diff_label is not None:
            self.time_diff_label.hide()
            self.time_diff_label.deleteLater()
            self.time_diff_label = None


if __name__ == "__main__":
    ctypes.windll.shcore.SetProcessDpiAwareness(2)
    app = QApplication(sys.argv)
    window = MainWindow()
    if window.startup_failed:
        sys.exit(1)
    window.show()
    sys.exit(app.exec())

# pyinstaller --onefile --noconsole --add-data "resource;resource" --icon=resource/icon.ico Main.py
