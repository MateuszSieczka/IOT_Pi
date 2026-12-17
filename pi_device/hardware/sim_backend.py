import contextlib
import ctypes
import queue
import sys
import time
import tkinter as tk
from collections.abc import Callable
from ctypes import wintypes
from typing import Final

from PIL import Image, ImageTk

from pi_device.gestures import ButtonStateMachine, EncoderAggregator
from pi_device.hardware.base import (
    DisplayBackend,
    EnvironmentReading,
    EnvironmentSensorBackend,
    InputBackend,
    InputCallback,
)
from pi_device.input_events import InputEvent, RfidEvent
from pi_device.ui.renderer import OLED_HEIGHT, OLED_WIDTH
from shared.protocol import ButtonControl

SIM_SCALE: Final[int] = 4
GWL_WNDPROC: Final[int] = -4
GWL_EXSTYLE: Final[int] = -20
WS_EX_NOACTIVATE: Final[int] = 0x08000000
WM_MOUSEACTIVATE: Final[int] = 0x0021
MA_NOACTIVATE: Final[int] = 3
SWP_FRAME_FLAGS: Final[int] = 0x0001 | 0x0002 | 0x0004 | 0x0010 | 0x0020

_LRESULT = ctypes.c_ssize_t
_WNDPROC = ctypes.WINFUNCTYPE(
    _LRESULT,
    wintypes.HWND,
    wintypes.UINT,
    wintypes.WPARAM,
    wintypes.LPARAM,
)

SIM_CARDS: Final[tuple[tuple[str, str], ...]] = (
    ("Default", "SIM-DEFAULT"),
    ("Work", "SIM-WORK"),
    ("Unknown", "SIM-UNKNOWN"),
)

SIM_ENV_PRESETS: Final[tuple[tuple[str, EnvironmentReading], ...]] = (
    ("Cold", EnvironmentReading(temperature_c=17.0, pressure_hpa=998.0, humidity_pct=65.0)),
    ("Mild", EnvironmentReading(temperature_c=21.0, pressure_hpa=1013.0, humidity_pct=50.0)),
    ("Warm", EnvironmentReading(temperature_c=26.0, pressure_hpa=1022.0, humidity_pct=40.0)),
    ("Storm", EnvironmentReading(temperature_c=18.0, pressure_hpa=988.0, humidity_pct=85.0)),
)

ENV_SLIDER_DEBOUNCE_S: Final[float] = 0.12


class SimulatorHost(DisplayBackend, InputBackend, EnvironmentSensorBackend):
    """Tkinter desktop simulator sharing Gizmo's exact 96x64 Pillow buffer and gesture logic."""

    def __init__(self) -> None:
        self._frame_queue: queue.Queue[Image.Image] = queue.Queue(maxsize=4)
        self._on_event: InputCallback | None = None
        self._on_env_change: Callable[[], None] | None = None
        self._env_reading = SIM_ENV_PRESETS[1][1]
        self._env_publish_at: float | None = None
        self._syncing_env_controls = False
        self._photo: ImageTk.PhotoImage | None = None
        self._top_hwnd: int | None = None
        self._orig_wndproc: int | None = None
        self._wndproc_ref: object | None = None

        self._buttons = {
            ButtonControl.GREEN: ButtonStateMachine(ButtonControl.GREEN),
            ButtonControl.RED: ButtonStateMachine(ButtonControl.RED),
        }
        self._encoder_agg = EncoderAggregator(window_s=0.05)

        self._root = tk.Tk()
        self._root.title("Gizmo Simulator (96x64 OLED)")
        self._root.configure(bg="#11151d")
        self._root.resizable(False, False)

        self._build_ui()
        self._configure_overlay_window()

    def show(self, image: Image.Image) -> None:
        frame = image.copy()
        if self._frame_queue.full():
            with contextlib.suppress(queue.Empty):
                self._frame_queue.get_nowait()
        self._frame_queue.put_nowait(frame)

    def close(self) -> None:
        pass

    def start(self, on_event: InputCallback) -> None:
        self._on_event = on_event

    def stop(self) -> None:
        self._on_event = None

    def get_temperature(self) -> float:
        return self._env_reading.temperature_c

    def get_pressure(self) -> float:
        return self._env_reading.pressure_hpa

    def get_humidity(self) -> float:
        return self._env_reading.humidity_pct

    def read(self) -> EnvironmentReading:
        return self._env_reading

    def set_env_change_callback(self, callback: Callable[[], None]) -> None:
        self._on_env_change = callback

    def run_mainloop(self, on_close: Callable[[], None]) -> None:
        def _handle_close() -> None:
            on_close()
            self._restore_wndproc()
            self._root.destroy()

        self._root.protocol("WM_DELETE_WINDOW", _handle_close)
        self._root.after(20, self._poll_ui)
        self._root.mainloop()

    def _configure_overlay_window(self) -> None:
        # Keep simulator on top and return MA_NOACTIVATE so clicks never steal focus from PC apps.
        self._root.attributes("-topmost", True)
        if sys.platform != "win32":
            return

        self._root.update_idletasks()
        user32 = ctypes.windll.user32
        user32.SetWindowLongPtrW.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_void_p]
        user32.SetWindowLongPtrW.restype = ctypes.c_void_p
        user32.CallWindowProcW.argtypes = [
            ctypes.c_void_p,
            wintypes.HWND,
            wintypes.UINT,
            wintypes.WPARAM,
            wintypes.LPARAM,
        ]
        user32.CallWindowProcW.restype = _LRESULT

        hwnd = int(user32.GetParent(self._root.winfo_id()))
        ex_style = user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
        user32.SetWindowLongW(hwnd, GWL_EXSTYLE, ex_style | WS_EX_NOACTIVATE)
        user32.SetWindowPos(hwnd, 0, 0, 0, 0, 0, SWP_FRAME_FLAGS)

        def _handle_msg(w_hwnd: int, msg: int, wparam: int, lparam: int) -> int:
            if msg == WM_MOUSEACTIVATE:
                return MA_NOACTIVATE
            return int(user32.CallWindowProcW(self._orig_wndproc, w_hwnd, msg, wparam, lparam))

        wndproc = _WNDPROC(_handle_msg)
        self._top_hwnd = hwnd
        self._wndproc_ref = wndproc
        self._orig_wndproc = user32.SetWindowLongPtrW(
            hwnd,
            GWL_WNDPROC,
            ctypes.cast(wndproc, ctypes.c_void_p).value,
        )

    def _restore_wndproc(self) -> None:
        if self._top_hwnd is not None and self._orig_wndproc is not None:
            ctypes.windll.user32.SetWindowLongPtrW(self._top_hwnd, GWL_WNDPROC, self._orig_wndproc)
            self._orig_wndproc = None

    def _build_ui(self) -> None:
        display_w = OLED_WIDTH * SIM_SCALE
        display_h = OLED_HEIGHT * SIM_SCALE

        self._canvas = tk.Canvas(
            self._root,
            width=display_w,
            height=display_h,
            bg="#000000",
            highlightthickness=2,
            highlightbackground="#2b3648",
            takefocus=0,
        )
        self._canvas.pack(padx=12, pady=(12, 8))
        self._canvas_img_id = self._canvas.create_image(0, 0, anchor=tk.NW)
        self._root.bind("<MouseWheel>", self._on_mouse_wheel)

        ctrl_frame = tk.Frame(self._root, bg="#11151d")
        ctrl_frame.pack(padx=12, pady=4, fill=tk.X)

        green_btn = tk.Button(
            ctrl_frame,
            text="GREEN",
            width=10,
            bg="#26a65b",
            fg="white",
            activebackground="#1e824c",
            relief=tk.FLAT,
            takefocus=0,
        )
        green_btn.bind("<ButtonPress-1>", lambda _e: self._on_btn(ButtonControl.GREEN, True))
        green_btn.bind("<ButtonRelease-1>", lambda _e: self._on_btn(ButtonControl.GREEN, False))
        green_btn.pack(side=tk.LEFT, padx=(0, 6))

        red_btn = tk.Button(
            ctrl_frame,
            text="RED (Hold=Menu)",
            width=15,
            bg="#d64541",
            fg="white",
            activebackground="#a93226",
            relief=tk.FLAT,
            takefocus=0,
        )
        red_btn.bind("<ButtonPress-1>", lambda _e: self._on_btn(ButtonControl.RED, True))
        red_btn.bind("<ButtonRelease-1>", lambda _e: self._on_btn(ButtonControl.RED, False))
        red_btn.pack(side=tk.LEFT, padx=(0, 12))

        tk.Button(
            ctrl_frame,
            text="◄",
            width=3,
            bg="#2b3648",
            fg="white",
            relief=tk.FLAT,
            takefocus=0,
            command=lambda: self._on_encoder(-1),
        ).pack(side=tk.LEFT, padx=2)

        tk.Button(
            ctrl_frame,
            text="►",
            width=3,
            bg="#2b3648",
            fg="white",
            relief=tk.FLAT,
            takefocus=0,
            command=lambda: self._on_encoder(1),
        ).pack(side=tk.LEFT, padx=2)

        rfid_frame = tk.Frame(self._root, bg="#11151d")
        rfid_frame.pack(padx=12, pady=(4, 4), fill=tk.X)

        tk.Label(rfid_frame, text="RFID:", bg="#11151d", fg="#9aa8bd").pack(
            side=tk.LEFT, padx=(0, 6)
        )
        for label, uid in SIM_CARDS:
            tk.Button(
                rfid_frame,
                text=label,
                bg="#1f293a",
                fg="#dce4f0",
                relief=tk.FLAT,
                takefocus=0,
                command=self._make_rfid_handler(uid),
            ).pack(side=tk.LEFT, padx=3)

        env_frame = tk.Frame(self._root, bg="#11151d")
        env_frame.pack(padx=12, pady=(2, 12), fill=tk.X)

        preset_row = tk.Frame(env_frame, bg="#11151d")
        preset_row.pack(fill=tk.X, pady=(0, 6))
        tk.Label(preset_row, text="Env:", bg="#11151d", fg="#9aa8bd").pack(
            side=tk.LEFT, padx=(0, 6)
        )
        for label, reading in SIM_ENV_PRESETS:
            tk.Button(
                preset_row,
                text=label,
                bg="#1f293a",
                fg="#dce4f0",
                relief=tk.FLAT,
                takefocus=0,
                command=self._make_env_handler(reading),
            ).pack(side=tk.LEFT, padx=3)

        self._temp_var = tk.DoubleVar(value=self._env_reading.temperature_c)
        self._press_var = tk.DoubleVar(value=self._env_reading.pressure_hpa)
        self._hum_var = tk.DoubleVar(value=self._env_reading.humidity_pct)

        self._temp_value_label = self._add_env_slider(
            env_frame, "Temp", self._temp_var, -10.0, 40.0, 0.5
        )
        self._press_value_label = self._add_env_slider(
            env_frame, "Press", self._press_var, 950.0, 1050.0, 1.0
        )
        self._hum_value_label = self._add_env_slider(
            env_frame, "Hum", self._hum_var, 0.0, 100.0, 1.0
        )
        self._refresh_env_labels()

    def _add_env_slider(
        self,
        parent: tk.Frame,
        label: str,
        variable: tk.DoubleVar,
        from_: float,
        to: float,
        resolution: float,
    ) -> tk.Label:
        row = tk.Frame(parent, bg="#11151d")
        row.pack(fill=tk.X, pady=1)

        tk.Label(row, text=label, width=6, anchor=tk.W, bg="#11151d", fg="#9aa8bd").pack(
            side=tk.LEFT
        )
        tk.Scale(
            row,
            variable=variable,
            from_=from_,
            to=to,
            resolution=resolution,
            orient=tk.HORIZONTAL,
            showvalue=False,
            bg="#11151d",
            fg="#dce4f0",
            troughcolor="#1f293a",
            activebackground="#26a65b",
            highlightthickness=0,
            bd=0,
            sliderlength=14,
            takefocus=0,
            command=lambda _v: self._on_env_slider_change(),
        ).pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(4, 8))
        value_label = tk.Label(row, width=9, anchor=tk.E, bg="#11151d", fg="#dce4f0")
        value_label.pack(side=tk.RIGHT)
        return value_label

    def _refresh_env_labels(self) -> None:
        r = self._env_reading
        self._temp_value_label.config(text=f"{r.temperature_c:.1f} C")
        self._press_value_label.config(text=f"{r.pressure_hpa:.0f} hPa")
        self._hum_value_label.config(text=f"{r.humidity_pct:.0f} %")

    def _make_rfid_handler(self, uid: str) -> Callable[[], None]:
        def _trigger() -> None:
            self._emit(RfidEvent(uid=uid))

        return _trigger

    def _make_env_handler(self, reading: EnvironmentReading) -> Callable[[], None]:
        def _trigger() -> None:
            self._env_reading = reading
            self._env_publish_at = None
            self._syncing_env_controls = True
            try:
                self._temp_var.set(reading.temperature_c)
                self._press_var.set(reading.pressure_hpa)
                self._hum_var.set(reading.humidity_pct)
            finally:
                self._syncing_env_controls = False
            self._refresh_env_labels()
            if self._on_env_change is not None:
                self._on_env_change()

        return _trigger

    def _on_env_slider_change(self) -> None:
        if self._syncing_env_controls:
            return
        self._env_reading = EnvironmentReading(
            temperature_c=round(float(self._temp_var.get()), 2),
            pressure_hpa=round(float(self._press_var.get()), 2),
            humidity_pct=round(float(self._hum_var.get()), 2),
        )
        self._refresh_env_labels()
        self._env_publish_at = time.monotonic() + ENV_SLIDER_DEBOUNCE_S

    def _on_btn(self, button: ButtonControl, pressed: bool) -> None:
        now = time.monotonic()
        for ev in self._buttons[button].on_edge(pressed, now):
            self._emit(ev)

    def _on_encoder(self, delta: int) -> None:
        self._encoder_agg.add(delta, time.monotonic())

    def _on_mouse_wheel(self, event: tk.Event) -> None:
        if event.delta > 0:
            self._on_encoder(1)
        elif event.delta < 0:
            self._on_encoder(-1)

    def _poll_ui(self) -> None:
        now = time.monotonic()
        for sm in self._buttons.values():
            for ev in sm.tick(now):
                self._emit(ev)
        if (enc_ev := self._encoder_agg.poll(now)) is not None:
            self._emit(enc_ev)
        if self._env_publish_at is not None and now >= self._env_publish_at:
            self._env_publish_at = None
            if self._on_env_change is not None:
                self._on_env_change()

        latest: Image.Image | None = None
        while not self._frame_queue.empty():
            latest = self._frame_queue.get_nowait()

        if latest is not None:
            scaled = latest.resize(
                (OLED_WIDTH * SIM_SCALE, OLED_HEIGHT * SIM_SCALE),
                Image.Resampling.NEAREST,
            )
            self._photo = ImageTk.PhotoImage(scaled)
            self._canvas.itemconfig(self._canvas_img_id, image=self._photo)

        self._root.after(20, self._poll_ui)

    def _emit(self, event: InputEvent) -> None:
        if self._on_event is not None:
            self._on_event(event)
