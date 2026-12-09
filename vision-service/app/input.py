from __future__ import annotations

import random
import time

_mouse = None; _keyboard = None; _Button = None; _Key = None


def _controllers():
    global _mouse, _keyboard, _Button, _Key
    if _mouse is None:
        from pynput.keyboard import Controller as Keyboard, Key
        from pynput.mouse import Button, Controller
        _mouse = Controller(); _keyboard = Keyboard(); _Button = Button; _Key = Key
    return _mouse, _keyboard, _Button, _Key


def _move(x: int, y: int, curve: bool = True, duration: float | None = None, steps: int | None = None):
    mouse, _, _, _ = _controllers(); sx, sy = mouse.position
    if not curve: mouse.position = (x, y); return
    steps = steps or random.randint(12, 24); duration = duration if duration is not None else random.uniform(0.08, 0.28)
    bx = (sx + x) / 2 + random.randint(-40, 40); by = (sy + y) / 2 + random.randint(-30, 30)
    for index in range(1, steps + 1):
        t = index / steps; u = 1 - t; mouse.position = (round(u*u*sx + 2*u*t*bx + t*t*x), round(u*u*sy + 2*u*t*by + t*t*y)); time.sleep(duration / steps)


def click(x, y, button="left", curve=True, random_delay=True, press_min=35, press_max=130, count=1):
    """鼠标点击，支持 count 次点击（单击/双击/三击...）"""
    mouse, _, Button, _ = _controllers(); _move(x, y, curve)
    key = {"left": Button.left, "right": Button.right, "middle": Button.middle}[button]
    for i in range(max(1, int(count))):
        if random_delay: time.sleep(random.uniform(0.03, 0.18))
        mouse.press(key); time.sleep(random.randint(min(press_min, press_max), max(press_min, press_max)) / 1000); mouse.release(key)
        if i < count - 1: time.sleep(random.uniform(0.05, 0.12))  # 多击之间的间隔


def hover(x, y, curve=True, duration_ms=500): _move(x, y, curve); time.sleep(max(0, duration_ms) / 1000)


def press(x, y, button="left", curve=True, hold_ms=0):
    """按下鼠标不松开（长按）。hold_ms > 0 表示按住指定毫秒后自动松开。"""
    mouse, _, Button, _ = _controllers(); _move(x, y, curve)
    key = {"left": Button.left, "right": Button.right, "middle": Button.middle}[button]
    mouse.press(key)
    if hold_ms and hold_ms > 0:
        time.sleep(hold_ms / 1000)
        mouse.release(key)


def release(x=None, y=None, button="left", curve=True, move_cursor=False):
    """松开已按下的鼠标键。如果 move_cursor=True 则先移动到 x/y 再松开。"""
    mouse, _, Button, _ = _controllers()
    if move_cursor and x is not None and y is not None:
        _move(x, y, curve)
    key = {"left": Button.left, "right": Button.right, "middle": Button.middle}[button]
    mouse.release(key)


def drag(x, y, end_x, end_y, curve=True, duration_ms=800, steps=30, button="left"):
    mouse, _, Button, _ = _controllers(); _move(x, y, curve)
    key = {"left": Button.left, "right": Button.right, "middle": Button.middle}[button]
    mouse.press(key)
    try: _move(end_x, end_y, curve, max(0.05, duration_ms / 1000), max(2, steps))
    finally: mouse.release(key)


def key_input(key, text=None, interval_min=20, interval_max=80):
    _, keyboard, _, Key = _controllers()
    if text is not None:
        for char in text: keyboard.type(char); time.sleep(random.randint(min(interval_min, interval_max), max(interval_min, interval_max)) / 1000)
        return
    special = {"enter": Key.enter, "tab": Key.tab, "esc": Key.esc, "escape": Key.esc, "space": Key.space, "backspace": Key.backspace, "delete": Key.delete}; value = special.get(key.lower(), key); keyboard.press(value); keyboard.release(value)


def scroll(delta_x=0, delta_y=3, x=None, y=None, curve=True):
    mouse, _, _, _ = _controllers()
    if x is not None and y is not None: _move(x, y, curve)
    mouse.scroll(delta_x, delta_y)

