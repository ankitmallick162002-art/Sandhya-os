"""
Sandhya OS desktop app (Windows / macOS) - Python 3.14 + pywebview.

Run:   python app.py
Needs (Windows): pip install pywebview screen-brightness-control psutil winotify plyer
Needs (macOS):   pip3 install pywebview psutil plyer   (Mac screens use the built-in DisplayServices)

The window shows index.html. The JavaScript side talks to the SandhyaBridge class below
through window.pywebview.api. Every public method of SandhyaBridge is callable from JS,
so anything private is prefixed with an underscore and only fixed, safe actions are exposed
(no "run any command" function).
"""
from __future__ import annotations

import base64
import binascii
import ctypes
import functools
import http.server
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import threading
import time
import urllib.request
from pathlib import Path

import webview  # pip install pywebview

try:
    import psutil  # battery, CPU, RAM, process control
except ImportError:  # the app still runs, just without those features
    psutil = None
try:
    import screen_brightness_control as sbc  # real screen brightness
except Exception:
    sbc = None

SYSTEM = platform.system()  # 'Windows' | 'Darwin' | 'Linux'
APP_DIR = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))  # works inside a PyInstaller exe
DATA_DIR = Path.home() / ".sandhya"

# Your hosted Sandhya OS, for example "https://sandhya.example.com" (or set the SANDHYA_URL variable).
# When it is set and reachable, the app opens your Sandhya account there, so a plan bought on the
# website or started from Sandhya Desk is already active in the app. Leave it empty to run offline.
# Only put your own site here: the page it opens can use the app's desktop features.
SITE_URL = os.environ.get("SANDHYA_URL", "").strip().rstrip("/")
WALL_DIR = DATA_DIR / "wallpapers"
for _d in (DATA_DIR, WALL_DIR):
    _d.mkdir(parents=True, exist_ok=True)

SETTINGS_FILE = DATA_DIR / "settings.json"
REMINDERS_FILE = DATA_DIR / "reminders.json"
HOSTS = Path(r"C:\Windows\System32\drivers\etc\hosts") if SYSTEM == "Windows" else Path("/etc/hosts")
HOSTS_BEGIN, HOSTS_END = "# SANDHYA-FOCUS-BEGIN", "# SANDHYA-FOCUS-END"
DEFAULT_SITES = ["youtube.com", "instagram.com", "facebook.com", "twitter.com", "x.com", "reddit.com", "netflix.com"]
DEFAULT_SETTINGS = {
    "brightness_sync": True,
    "wallpaper_sync": True,
    "block_sites": False,
    "blocked_apps": ["discord", "telegram", "whatsapp", "steam"],
}


# --------------------------------------------------------------------------------------
# small OS helpers
# --------------------------------------------------------------------------------------
def _run(cmd: list[str], timeout: int = 10) -> bool:
    try:
        return subprocess.run(cmd, capture_output=True, timeout=timeout).returncode == 0
    except Exception:
        return False


def _chime() -> None:
    """Play a native notification sound."""
    try:
        if SYSTEM == "Windows":
            import winsound

            winsound.MessageBeep(winsound.MB_ICONASTERISK)
        elif SYSTEM == "Darwin":
            subprocess.Popen(["afplay", "/System/Library/Sounds/Glass.aiff"])
        else:
            for snd in ("/usr/share/sounds/freedesktop/stream/complete.oga",):
                if Path(snd).exists() and shutil.which("paplay"):
                    subprocess.Popen(["paplay", snd])
                    break
    except Exception:
        pass


def _toast(title: str, message: str) -> None:
    """Native OS notification (Windows toast / macOS Notification Centre / Linux notify-send)."""
    try:
        if SYSTEM == "Windows":
            try:
                from winotify import Notification, audio

                n = Notification(app_id="Sandhya OS", title=title, msg=message, duration="short")
                n.set_audio(audio.Default, loop=False)
                n.show()
                return
            except Exception:
                from plyer import notification

                notification.notify(title=title, message=message, app_name="Sandhya OS", timeout=8)
                return
        if SYSTEM == "Darwin":
            script = f"display notification {json.dumps(message)} with title {json.dumps(title)} sound name \"Glass\""
            subprocess.Popen(["osascript", "-e", script])
            return
        if shutil.which("notify-send"):
            subprocess.Popen(["notify-send", title, message])
    except Exception:
        pass


def notify(title: str, message: str, chime: bool = True) -> None:
    threading.Thread(target=lambda: (_toast(title, message), _chime() if chime and SYSTEM != "Darwin" else None), daemon=True).start()


def _apply_wallpaper(path: Path) -> tuple[bool, str]:
    try:
        if SYSTEM == "Windows":
            # SPI_SETDESKWALLPAPER = 20, flags: update ini file + broadcast change
            ok = ctypes.windll.user32.SystemParametersInfoW(20, 0, str(path), 3)
            return bool(ok), "" if ok else "Windows refused the wallpaper."
        if SYSTEM == "Darwin":
            script = f'tell application "System Events" to tell every desktop to set picture to "{path}"'
            ok = _run(["osascript", "-e", script])
            return ok, "" if ok else "macOS blocked it. Allow Sandhya OS under System Settings > Privacy > Automation."
        ok = _run(["gsettings", "set", "org.gnome.desktop.background", "picture-uri", f"file://{path}"])
        _run(["gsettings", "set", "org.gnome.desktop.background", "picture-uri-dark", f"file://{path}"])
        return ok, "" if ok else "Could not set the wallpaper on this Linux desktop."
    except Exception as e:  # pragma: no cover
        return False, f"Wallpaper error: {e}"


def _mac_brightness(level: float | None = None) -> float | None:
    """Built-in Mac screens: read (level=None) or set (0.0-1.0) brightness through DisplayServices.

    screen-brightness-control only supports Windows and Linux, so macOS uses this instead.
    Returns the level, or None when the screen (for example an external monitor) refuses.
    """
    if SYSTEM != "Darwin":
        return None
    try:
        cg = ctypes.CDLL("/System/Library/Frameworks/CoreGraphics.framework/CoreGraphics")
        ds = ctypes.CDLL("/System/Library/PrivateFrameworks/DisplayServices.framework/DisplayServices")
        cg.CGMainDisplayID.restype = ctypes.c_uint32
        display = cg.CGMainDisplayID()
        if level is None:
            value = ctypes.c_float()
            ds.DisplayServicesGetBrightness.argtypes = [ctypes.c_uint32, ctypes.POINTER(ctypes.c_float)]
            ds.DisplayServicesGetBrightness.restype = ctypes.c_int
            return float(value.value) if ds.DisplayServicesGetBrightness(display, ctypes.byref(value)) == 0 else None
        ds.DisplayServicesSetBrightness.argtypes = [ctypes.c_uint32, ctypes.c_float]
        ds.DisplayServicesSetBrightness.restype = ctypes.c_int
        return level if ds.DisplayServicesSetBrightness(display, ctypes.c_float(level)) == 0 else None
    except Exception:
        return None


HAS_MAC_BRIGHTNESS = _mac_brightness() is not None


def _read_json(path: Path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return default


def _write_json(path: Path, data) -> None:
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data), encoding="utf-8")
    tmp.replace(path)


def _clean_name(s: str) -> str:
    name = re.sub(r"[^a-z0-9._ -]", "", str(s).lower()).strip()[:40]
    return re.sub(r"\.(exe|app)$", "", name)  # "Discord.exe" -> "discord"


def _clean_site(s: str) -> str:
    return re.sub(r"[^a-z0-9.-]", "", str(s).lower()).strip(".")[:80]


# --------------------------------------------------------------------------------------
# The bridge: everything JavaScript can call (window.pywebview.api.<method>)
# --------------------------------------------------------------------------------------
class SandhyaBridge:
    def __init__(self) -> None:
        self._settings = {**DEFAULT_SETTINGS, **_read_json(SETTINGS_FILE, {})}
        self._reminders: list[dict] = _read_json(REMINDERS_FILE, [])
        self._focus: dict | None = None
        self._focus_stop = threading.Event()
        self._lock = threading.Lock()
        self._quit = threading.Event()
        threading.Thread(target=self._reminder_loop, daemon=True).start()
        if psutil:
            psutil.cpu_percent(interval=None)  # prime the counter

    # ---------- info / status (6. battery + system) ----------
    def info(self) -> dict:
        has_batt = bool(psutil and getattr(psutil, "sensors_battery", None) and psutil.sensors_battery())
        return {
            "platform": {"Windows": "Windows", "Darwin": "macOS"}.get(SYSTEM, SYSTEM),
            "has_brightness": sbc is not None or HAS_MAC_BRIGHTNESS,
            "has_battery": has_batt,
            "version": "1.2",
        }

    def status(self) -> dict:
        out: dict = {"battery": None, "cpu": 0, "ram": 0}
        if not psutil:
            return out
        try:
            b = psutil.sensors_battery()
            if b is not None:
                out["battery"] = {"percent": int(round(b.percent)), "plugged": bool(b.power_plugged)}
            out["cpu"] = int(round(psutil.cpu_percent(interval=None)))
            out["ram"] = int(round(psutil.virtual_memory().percent))
        except Exception:
            pass
        return out

    # ---------- 1. screen brightness ----------
    def set_brightness(self, percent) -> dict:
        if not self._settings["brightness_sync"]:
            return {"ok": False, "msg": "Brightness sync is turned off in Desktop Link."}
        if sbc is None and not HAS_MAC_BRIGHTNESS:
            if SYSTEM == "Darwin":
                return {"ok": False, "msg": "This Mac screen does not allow brightness control."}
            return {"ok": False, "msg": "Install screen-brightness-control to change brightness."}
        try:
            value = max(10, min(100, int(percent)))  # never go fully black
            if sbc is not None:
                sbc.set_brightness(value)
            elif _mac_brightness(value / 100) is None:
                raise RuntimeError("refused")
            return {"ok": True, "value": value}
        except Exception:
            return {"ok": False, "msg": "This screen does not allow brightness control (common on some desktop monitors)."}

    def get_brightness(self) -> dict:
        try:
            if sbc is not None:
                return {"ok": True, "value": int(sbc.get_brightness()[0])}
            level = _mac_brightness()
            return {"ok": True, "value": int(round(level * 100))} if level is not None else {"ok": False}
        except Exception:
            return {"ok": False}

    # ---------- 2. real desktop wallpaper ----------
    def set_wallpaper(self, data_url) -> dict:
        if not self._settings["wallpaper_sync"]:
            return {"ok": False, "msg": "Wallpaper sync is turned off in Desktop Link."}
        try:
            m = re.match(r"^data:image/(png|jpeg|jpg|webp);base64,(.+)$", str(data_url), re.S)
            if not m:
                return {"ok": False, "msg": "Unsupported image."}
            raw = base64.b64decode(m.group(2), validate=False)
            if len(raw) > 25 * 1024 * 1024:
                return {"ok": False, "msg": "Image is too large."}
            ext = ".png" if m.group(1) == "png" else ".jpg"
            path = WALL_DIR / f"sandhya_{int(time.time())}{ext}"
            path.write_bytes(raw)
            ok, msg = _apply_wallpaper(path)
            for old in sorted(WALL_DIR.glob("sandhya_*"))[:-6]:  # keep the latest few
                try:
                    old.unlink()
                except OSError:
                    pass
            return {"ok": ok, "msg": msg, "path": str(path)}
        except (binascii.Error, ValueError):
            return {"ok": False, "msg": "Could not read the image."}
        except Exception as e:
            return {"ok": False, "msg": f"Wallpaper error: {e}"}

    # ---------- 3. distraction-blocking focus ----------
    def focus_start(self, opts) -> dict:
        opts = opts if isinstance(opts, dict) else {}
        minutes = max(1, min(180, int(opts.get("minutes", 25) or 25)))
        apps = [a for a in (_clean_name(x) for x in (opts.get("apps") or self._settings["blocked_apps"])) if a][:30]
        sites = bool(opts.get("sites")) and self._settings["block_sites"] is not None
        self.focus_stop("")  # replace any running session
        self._focus_stop = threading.Event()
        self._focus = {"end": time.time() + minutes * 60, "source": str(opts.get("source", "focus")), "apps": apps, "sites": False}
        msg = ""
        if sites:
            ok = self._block_sites(True)
            self._focus["sites"] = ok
            msg = "" if ok else "Site blocking needs administrator rights, so only apps are blocked."
        threading.Thread(target=self._focus_loop, args=(self._focus, self._focus_stop), daemon=True).start()
        return {"ok": True, "msg": msg}

    def focus_stop(self, source="") -> dict:
        f = self._focus
        if f and (not source or f["source"] == source):
            self._focus_stop.set()
            if f.get("sites"):
                self._block_sites(False)
            self._focus = None
        return {"ok": True}

    def _focus_loop(self, f: dict, stop: threading.Event) -> None:
        while not stop.is_set() and time.time() < f["end"]:
            self._close_distractions(f["apps"])
            stop.wait(2.5)
        if not stop.is_set():  # finished naturally
            if f.get("sites"):
                self._block_sites(False)
            self._focus = None
            label = "Chai" if f["source"] == "chai" else "Focus"
            notify(f"{label} session complete", "Nicely done. Take a slow breath and stretch.")

    def _close_distractions(self, names: list[str]) -> None:
        if not psutil or not names:
            return
        for p in psutil.process_iter(["name"]):
            try:
                base = (p.info["name"] or "").lower().rsplit(".", 1)[0]
                if base in names:
                    p.terminate()
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                continue

    def _block_sites(self, on: bool) -> bool:
        try:
            text = HOSTS.read_text(encoding="utf-8", errors="ignore")
            text = re.sub(rf"\n?{HOSTS_BEGIN}.*?{HOSTS_END}\n?", "\n", text, flags=re.S)
            if on:
                lines = [f"127.0.0.1 {d}\n127.0.0.1 www.{d}" for d in DEFAULT_SITES]
                text = text.rstrip() + f"\n{HOSTS_BEGIN}\n" + "\n".join(lines) + f"\n{HOSTS_END}\n"
            HOSTS.write_text(text, encoding="utf-8")
            if SYSTEM == "Windows":
                _run(["ipconfig", "/flushdns"])
            return True
        except Exception:
            return False

    # ---------- 4. native reminders ----------
    def sync_reminders(self, items) -> dict:
        clean = []
        for r in (items if isinstance(items, list) else [])[:200]:
            try:
                clean.append({"t": str(r["t"])[:120], "at": float(r["at"]), "d": 1 if r.get("d") else 0})
            except Exception:
                continue
        with self._lock:
            self._reminders = clean
            _write_json(REMINDERS_FILE, clean)
        return {"ok": True, "count": len(clean)}

    def _reminder_loop(self) -> None:
        while not self._quit.is_set():
            if not self._focus:  # reminders wait until focus ends
                now = time.time() * 1000
                with self._lock:
                    due = [r for r in self._reminders if not r["d"] and r["at"] <= now]
                    for r in due:
                        r["d"] = 1
                    if due:
                        _write_json(REMINDERS_FILE, self._reminders)
                for r in due:
                    notify("Reminder", r["t"])
            self._quit.wait(4)

    # ---------- 5. app launcher (fixed allow-list only) ----------
    def launch(self, key) -> dict:
        if key not in ("vscode", "spotify", "chrome", "files"):
            return {"ok": False, "msg": "Unknown app."}
        try:
            home = str(Path.home())
            if SYSTEM == "Windows":
                if key == "vscode":
                    exe = Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Microsoft VS Code" / "Code.exe"
                    subprocess.Popen([str(exe)] if exe.exists() else ["cmd", "/c", "start", "", "code"])
                elif key == "spotify":
                    os.startfile("spotify:")  # type: ignore[attr-defined]
                elif key == "chrome":
                    subprocess.Popen(["cmd", "/c", "start", "", "chrome"])
                else:
                    subprocess.Popen(["explorer", home])
            elif SYSTEM == "Darwin":
                cmd = {
                    "vscode": ["open", "-a", "Visual Studio Code"],
                    "spotify": ["open", "-a", "Spotify"],
                    "chrome": ["open", "-a", "Google Chrome"],
                    "files": ["open", home],
                }[key]
                subprocess.Popen(cmd)
            else:
                cmd = {"vscode": ["code"], "spotify": ["spotify"], "chrome": ["google-chrome"], "files": ["xdg-open", home]}[key]
                subprocess.Popen(cmd)
            return {"ok": True}
        except Exception:
            return {"ok": False, "msg": "That app does not seem to be installed."}

    # ---------- misc ----------
    def notify(self, title="Sandhya OS", message="") -> dict:
        notify(str(title)[:80], str(message)[:200])
        return {"ok": True}

    def get_settings(self) -> dict:
        return dict(self._settings)

    def save_settings(self, d) -> dict:
        d = d if isinstance(d, dict) else {}
        for k in ("brightness_sync", "wallpaper_sync", "block_sites"):
            if k in d:
                self._settings[k] = bool(d[k])
        if isinstance(d.get("blocked_apps"), list):
            self._settings["blocked_apps"] = [a for a in (_clean_name(x) for x in d["blocked_apps"]) if a][:30]
        _write_json(SETTINGS_FILE, self._settings)
        return {"ok": True}

    def _shutdown(self) -> None:
        self._quit.set()
        self.focus_stop("")


# --------------------------------------------------------------------------------------
# a tiny local web server so the page runs on http://127.0.0.1 (camera + audio work there,
# and localStorage keeps your profiles because the address never changes)
# --------------------------------------------------------------------------------------
class _Handler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args) -> None:  # keep the console quiet
        pass

    def do_GET(self) -> None:
        page = self.path.split("?")[0].split("#")[0]
        if page not in ("/", "/index.html", "/orphea.html"):
            self.send_error(404)
            return
        self.path = "/orphea.html" if page == "/orphea.html" else "/index.html"
        try:
            super().do_GET()
        except (BrokenPipeError, ConnectionResetError):
            pass


def _serve() -> tuple[http.server.ThreadingHTTPServer, int]:
    handler = functools.partial(_Handler, directory=str(APP_DIR))
    for port in range(47321, 47341):
        try:
            srv = http.server.ThreadingHTTPServer(("127.0.0.1", port), handler)
            threading.Thread(target=srv.serve_forever, daemon=True).start()
            return srv, port
        except OSError:
            continue
    raise RuntimeError("No free local port found (47321-47340).")


def _start_url(port: int) -> str:
    """Your hosted Sandhya account when SITE_URL is set and answers, otherwise the bundled offline page."""
    local = f"http://127.0.0.1:{port}/index.html"
    url = SITE_URL
    if not url or not re.match(r"^(https://|http://(localhost|127\.0\.0\.1)(:\d+)?$)", url):
        return local
    try:
        with urllib.request.urlopen(url + "/", timeout=5) as resp:
            return url + "/" if resp.status < 500 else local
    except Exception:
        return local  # offline or the site is down: open the bundled page instead


def main() -> None:
    if SYSTEM == "Windows":  # lets the intro music play without a click
        os.environ.setdefault("WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS", "--autoplay-policy=no-user-gesture-required")
    server, port = _serve()
    bridge = SandhyaBridge()
    webview.create_window(
        "Sandhya OS",
        _start_url(port),
        js_api=bridge,
        width=1360,
        height=860,
        min_size=(380, 640),
        background_color="#120d1f",
    )
    try:
        try:  # Orphea's studio exports (MP3, WAV, video) save to your Downloads folder
            webview.settings["ALLOW_DOWNLOADS"] = True
        except Exception:
            pass
        # private_mode=False + storage_path keeps localStorage (your profiles) between launches
        webview.start(private_mode=False, storage_path=str(DATA_DIR / "webview"), debug=False)
    finally:
        bridge._shutdown()
        server.shutdown()


if __name__ == "__main__":
    main()
