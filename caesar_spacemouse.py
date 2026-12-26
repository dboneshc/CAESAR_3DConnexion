"""Drive the CAESAR II 3D view with a 3Dconnexion SpaceMouse (Windows).

Setup:  pip install hidapi
Run:    python caesar_spacemouse.py       (Ctrl+C to quit)
Then point at the 3D view and press button 1.
Button 2 = orbit mode (press again for AUTO), button 3 = pan mode.
Zoom works in every mode. The rotation lock key turns rotation off and on
in AUTO mode, leaving pan and zoom. FIT, T, R, F and the roll-view key click CAESAR II's
fit and view toolbar buttons.
Teach each toolbar button once: point at it in CAESAR II and HOLD the matching
puck key for 2 seconds.
"""
import ctypes
import json
import os
import struct
import time
import tkinter as tk
from ctypes import wintypes

import hid

# ---- tuning --------------------------------------------------------------
DEADZONE = 40          # ignore small puck movements (full travel is about 350)
ORBIT_SPEED = 0.04     # pixels per tick per unit of deflection
PAN_SPEED = 0.04
ZOOM_SPEED = 0.0008    # wheel notches per tick per unit of deflection
MAX_DRAG = 150         # re-centre the drag after this many pixels
SELECT_BIT = 12        # SpaceMouse Pro buttons 1-4 are usually bits 12-15
ORBIT_BIT = 13         # button 2
PAN_BIT = 14           # button 3
# other keys, SpaceMouse Pro bit numbers (the console shows each press)
FIT_BIT, TOP_BIT, RIGHT_BIT, FRONT_BIT, ISO_BIT = 1, 2, 4, 5, 8
KEYS = {ORBIT_BIT: ("orbit", "button 2", "Orbit"),
        PAN_BIT: ("pan", "button 3", "Pan"),
        FIT_BIT: ("fit", "FIT", "Zoom Extents"),
        TOP_BIT: ("top", "T", "Top View"),
        RIGHT_BIT: ("right", "R", "Right View"),
        FRONT_BIT: ("front", "F", "Front View"),
        ISO_BIT: ("iso", "roll-view key", "Isometric View")}
LOCK_BIT = 26          # rotation lock key
START = 70             # deflection needed before a motion is locked in
# PUCK AXES (right-hand rule, looking down at the puck):
#   +X to your right, +Y toward the screen, +Z up out of the puck
#
#   Your axis          Puck movement              Setting in SIGN
#   -----------------  -------------------------  ---------------
#   Rotation about X   Tilt forward / back        orbit_y
#   Rotation about Z   Rotate CW / CCW            orbit_x
#   Slide along X      Left / right               pan_x
#   Slide along Z      Lift / press               pan_y
#   Slide along Y      Forward / back (zoom)      zoom
#   Rotation about Y   Tilt left / right          not used (no roll)
#
# SIGN names refer to screen directions, not puck axes.
# To reverse one movement, flip its value between 1 and -1.
SIGN = dict(orbit_x=-1, orbit_y=1, pan_x=1, pan_y=1, zoom=-1)
# --------------------------------------------------------------------------

user32 = ctypes.WinDLL("user32")
kernel32 = ctypes.WinDLL("kernel32")
user32.GetForegroundWindow.restype = wintypes.HWND
user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
kernel32.OpenProcess.restype = wintypes.HANDLE
kernel32.QueryFullProcessImageNameW.argtypes = [
    wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD)]
kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
user32.SetProcessDPIAware()
user32.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
user32.WindowFromPoint.argtypes = [wintypes.POINT]
user32.WindowFromPoint.restype = wintypes.HWND
user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]

MOVE, WHEEL = 0x0001, 0x0800
BUTTONS = {"orbit": (0x0002, 0x0004),   # left down / up
           "pan":   (0x0020, 0x0040)}   # middle down / up


def mouse(flags, dx=0, dy=0, data=0):
    user32.mouse_event(flags, dx, dy, data, 0)


def caesar_is_active():
    pid = wintypes.DWORD()
    user32.GetWindowThreadProcessId(user32.GetForegroundWindow(), ctypes.byref(pid))
    handle = kernel32.OpenProcess(0x1000, False, pid.value)
    if not handle:
        return False
    buf = ctypes.create_unicode_buffer(1024)
    size = wintypes.DWORD(1024)
    kernel32.QueryFullProcessImageNameW(handle, 0, buf, ctypes.byref(size))
    kernel32.CloseHandle(handle)
    return "caesar" in buf.value.lower()


def window_under_pointer():
    pos = wintypes.POINT()
    user32.GetCursorPos(ctypes.byref(pos))
    return user32.WindowFromPoint(pos)


notice = ["", 0.0]     # temporary banner message and when it expires


def say(*words):
    text = " ".join(words)
    print(text)
    notice[:] = [text, time.time() + 3]


class Overlay:
    """Banner at the top of the screen. Clicks pass through it."""
    def __init__(self):
        self.root = tk.Tk()
        self.root.overrideredirect(True)
        self.root.attributes("-topmost", True)
        self.root.attributes("-alpha", 0.85)
        self.label = tk.Label(self.root, font=("Segoe UI", 12), bg="#202020",
                              fg="white", padx=14, pady=6)
        self.label.pack()
        self.root.update()
        user32.GetAncestor.argtypes = [wintypes.HWND, wintypes.UINT]
        user32.GetAncestor.restype = wintypes.HWND
        user32.GetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int]
        user32.SetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int, wintypes.LONG]
        hwnd = user32.GetAncestor(self.root.winfo_id(), 2)
        # layered + click-through + never takes focus + not on the taskbar
        style = user32.GetWindowLongW(hwnd, -20)
        user32.SetWindowLongW(hwnd, -20, style | 0x80000 | 0x20 | 0x08000000 | 0x80)
        self.text = None

    def show(self, text):
        if text != self.text:
            self.text = text
            self.label.config(text=text)
            self.root.update_idletasks()
            x = (self.root.winfo_screenwidth() - self.label.winfo_reqwidth()) // 2
            self.root.geometry(f"+{x}+4")
        self.root.update()


def next_step(view, spots, mode, rot_locked):
    if not view:
        return "Point at the 3D view and press puck button 1"
    for name, key, label in KEYS.values():
        if name not in spots:
            return f"Point at CAESAR II's {label} button, hold {key} for 2 seconds"
    locked = " - ROTATION LOCKED" if mode == "auto" and rot_locked else ""
    return f"Mode: {mode.upper()}{locked}    (2 Orbit/Auto, 3 Pan)"


SPOTS_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                          "toolbar_spots.json")


def load_spots():
    try:
        with open(SPOTS_FILE) as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def pointer_info():
    """Pointer offset inside the active window, and the kind of control there."""
    pos, box = wintypes.POINT(), wintypes.RECT()
    user32.GetCursorPos(ctypes.byref(pos))
    user32.GetWindowRect(user32.GetForegroundWindow(), ctypes.byref(box))
    name = ctypes.create_unicode_buffer(256)
    user32.GetClassNameW(user32.WindowFromPoint(pos), name, 256)
    return [pos.x - box.left, pos.y - box.top, name.value]


def click_spot(spot):
    old, box = wintypes.POINT(), wintypes.RECT()
    user32.GetCursorPos(ctypes.byref(old))
    user32.GetWindowRect(user32.GetForegroundWindow(), ctypes.byref(box))
    user32.SetCursorPos(box.left + spot[0], box.top + spot[1])
    # only click if the same kind of control is still there
    if pointer_info()[2] == spot[2]:
        mouse(0x0002)
        time.sleep(0.05)
        mouse(0x0004)
        time.sleep(0.05)
    else:
        say("Toolbar button not found. Hold the puck button to teach it again.")
    user32.SetCursorPos(old.x, old.y)


class Drag:
    """Holds a mouse button down while the puck is deflected."""
    def __init__(self):
        self.mode = None
        self.origin = wintypes.POINT()
        self.rx = self.ry = 0.0     # sub-pixel remainders
        self.centre = (0, 0)
        self.flip = 0
        self.limit = MAX_DRAG

    def stop(self):
        if self.mode:
            mouse(BUTTONS[self.mode][1])
            user32.SetCursorPos(self.origin.x, self.origin.y)
            self.mode = None

    def move(self, mode, dx, dy, view):
        if mode != self.mode:
            self.stop()
            user32.GetCursorPos(ctypes.byref(self.origin))
            # start in the middle of the view so there is room in every direction
            box = wintypes.RECT()
            user32.GetWindowRect(view, ctypes.byref(box))
            # alternate the start point so two quick presses never make a double-click
            self.flip ^= 1
            self.centre = ((box.left + box.right) // 2 + 24 * self.flip,
                           (box.top + box.bottom) // 2)
            self.limit = max(20, min(MAX_DRAG, (box.right - box.left) // 3,
                                     (box.bottom - box.top) // 3))
            user32.SetCursorPos(*self.centre)
            mouse(BUTTONS[mode][0])
            self.mode = mode
        self.rx += dx
        self.ry += dy
        ix, iy = int(self.rx), int(self.ry)
        self.rx -= ix
        self.ry -= iy
        if ix or iy:
            mouse(MOVE, ix, iy)
        pos = wintypes.POINT()
        user32.GetCursorPos(ctypes.byref(pos))
        if max(abs(pos.x - self.centre[0]), abs(pos.y - self.centre[1])) > self.limit:
            self.stop()             # next tick starts a fresh drag


def open_spacemouse():
    for info in hid.enumerate():
        if (info["vendor_id"] in (0x256F, 0x046D)
                and info["usage_page"] == 1 and info["usage"] == 8):
            dev = hid.device()
            dev.open_path(info["path"])
            dev.set_nonblocking(True)
            print("Connected:", info["product_string"])
            return dev
    raise SystemExit("No SpaceMouse found. Check that it is plugged in.")


def dz(v):
    return 0 if abs(v) < DEADZONE else v


def main():
    dev = open_spacemouse()
    drag = Drag()
    overlay = Overlay()
    t = [0, 0, 0]          # translation x, y, z
    r = [0, 0, 0]          # rotation x, y, z
    wheel = 0.0
    move_mode = "auto"     # changed with buttons 2, 3 and 4
    lock = None            # motion held until the puck is released
    view = None            # the 3D view, chosen with button 1
    print("Point at the CAESAR II 3D view and press button 1.")
    buttons = 0            # buttons currently held, one bit each
    pressed = 0            # newly pressed since the last tick
    last = time.time()
    spots = load_spots()   # where the toolbar buttons are
    since = {}             # when each mode button went down
    rot_locked = False     # rotation lock, applies in AUTO mode
    try:
        while True:
            while True:
                data = bytes(dev.read(64))
                if not data:
                    break
                if data[0] == 1 and len(data) >= 7:
                    t = list(struct.unpack_from("<3h", data, 1))
                    if len(data) >= 13:     # wireless models send all six
                        r = list(struct.unpack_from("<3h", data, 7))
                    last = time.time()
                elif data[0] == 2 and len(data) >= 7:
                    r = list(struct.unpack_from("<3h", data, 1))
                    last = time.time()
                elif data[0] == 3 and len(data) >= 4:
                    now = int.from_bytes(data[1:5], "little")
                    new = now & ~buttons
                    for bit in range(32):
                        if new >> bit & 1:
                            print("Button bit", bit)
                    pressed |= new
                    buttons = now

            if time.time() - last > 0.3:
                t, r = [0, 0, 0], [0, 0, 0]

            if pressed >> SELECT_BIT & 1 and caesar_is_active():
                hwnd = window_under_pointer()
                if hwnd != view:
                    view = hwnd
                    say("3D view selected.")
            for bit, (name, key, label) in KEYS.items():
                if pressed >> bit & 1:
                    since[bit] = time.time()
                if bit in since and buttons >> bit & 1:         # still held
                    secs = time.time() - since[bit]
                    if secs >= 0.5:
                        notice[:] = [f"Holding for {name}... " +
                                     ("RELEASE NOW" if secs >= 2 else "keep holding"),
                                     time.time() + 0.5]
                if bit in since and not buttons >> bit & 1:     # released
                    held = time.time() - since.pop(bit)
                    drag.stop()
                    print(f"{name} button released after {held:.1f} s")
                    if not caesar_is_active():
                        say("Not saved: CAESAR II is not the active window")
                        continue
                    if held >= 2:
                        spots[name] = pointer_info()
                        with open(SPOTS_FILE, "w") as f:
                            json.dump(spots, f)
                        say("Saved toolbar button:", name)
                    elif name in ("orbit", "pan"):
                        if name == "orbit" and move_mode == "orbit":
                            move_mode = "auto"
                        else:
                            move_mode = name
                        lock = None
                        say("Mode:", move_mode.upper())
                        if name in spots:
                            click_spot(spots[name])
                    elif name in spots:
                        lock = None
                        click_spot(spots[name])
                        say(label)
                    else:
                        say(f"{label} not taught yet: hold {key} over its button")
            if pressed >> LOCK_BIT & 1 and caesar_is_active():
                if move_mode == "auto":
                    rot_locked = not rot_locked
                    drag.stop()
                    say("Rotation", "LOCKED" if rot_locked else "unlocked")
                else:
                    say("Rotation lock works in AUTO mode")
            pressed = 0

            tx, ty, tz = map(dz, t)
            rx, _, rz = map(dz, r)

            strength = {"orbit": max(abs(rx), abs(rz)),
                        "pan": max(abs(tx), abs(tz)),
                        "zoom": abs(ty)}
            # auto allows everything; orbit and pan modes also allow zoom
            allowed = strength if move_mode == "auto" else (move_mode, "zoom")
            if move_mode == "auto" and rot_locked:
                allowed = ("pan", "zoom")
            best = max(allowed, key=strength.get)
            if lock not in allowed:
                lock = None
            if not strength[best]:
                lock = None             # puck released
            elif strength[best] >= START and (
                    lock is None or strength[best] > 2 * strength[lock]):
                lock = best             # only switch for a clearly stronger motion

            # mid-drag the pointer may leave the view, so only check between drags
            over_view = drag.mode or (view and window_under_pointer() == view)

            if not lock or not strength[lock] or not caesar_is_active() or not over_view:
                drag.stop()
            elif lock == "orbit":
                drag.move("orbit", rz * ORBIT_SPEED * SIGN["orbit_x"],
                          rx * ORBIT_SPEED * SIGN["orbit_y"], view)
            elif lock == "pan":
                drag.move("pan", tx * PAN_SPEED * SIGN["pan_x"],
                          tz * PAN_SPEED * SIGN["pan_y"], view)
            else:
                drag.stop()
                wheel += -ty * ZOOM_SPEED * SIGN["zoom"]
                notches = int(wheel)
                if notches:
                    mouse(WHEEL, data=notches * 120)
                    wheel -= notches

            overlay.show(notice[0] if time.time() < notice[1]
                         else next_step(view, spots, move_mode, rot_locked))
            time.sleep(0.01)
    except KeyboardInterrupt:
        pass
    finally:
        drag.stop()
        dev.close()


if __name__ == "__main__":
    main()
