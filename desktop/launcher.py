"""Starts the Sandhya OS desktop app. The Windows and Mac apps are built from this file (see sandhya.spec).

site.json (filled in by the build from the SANDHYA_SITE_URL repository variable) links the app to your
hosted Sandhya OS, so a customer's plan is already there. Empty means the app runs on its own, offline.
"""
import json
import os
import sys
import traceback
from pathlib import Path

HERE = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))  # inside the built app, or this folder


def linked_site() -> str:
    try:
        return str(json.loads((HERE / "site.json").read_text(encoding="utf-8")).get("site") or "").strip()
    except Exception:
        return ""


def selftest(report: str) -> int:
    """The build runs the finished app once with SANDHYA_SELFTEST set: it checks that nothing is missing, then quits."""
    try:
        missing = [f for f in ("index.html", "orphea.html") if not (HERE / f).is_file()]
        if missing:
            raise RuntimeError("missing files: " + ", ".join(missing))
        import psutil  # noqa: F401
        import webview  # noqa: F401
        if sys.platform == "win32":
            import clr  # noqa: F401  (pythonnet, which the Windows window needs)
            import screen_brightness_control  # noqa: F401
            import winotify  # noqa: F401
            import plyer.platforms.win.notification  # noqa: F401
        import app  # noqa: F401  (loads everything the app uses, without opening a window)
        Path(report).write_text("ok\n", encoding="utf-8")
        return 0
    except BaseException:
        Path(report).write_text(traceback.format_exc(), encoding="utf-8")
        return 1


def main() -> None:
    site = linked_site()
    if site and not os.environ.get("SANDHYA_URL"):
        os.environ["SANDHYA_URL"] = site
    if os.environ.get("SANDHYA_SELFTEST"):
        sys.exit(selftest(os.environ["SANDHYA_SELFTEST"]))
    if sys.platform == "win32":  # taskbar groups the window with the Sandhya OS shortcut and its icon
        try:
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("SandhyaOS.Desk")
        except Exception:
            pass
    import app
    app.main()


if __name__ == "__main__":
    main()
