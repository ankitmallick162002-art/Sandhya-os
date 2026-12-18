# PyInstaller recipe for the Sandhya OS desktop app.
# On Windows it makes "dist/Sandhya OS/Sandhya OS.exe"; on a Mac it makes "dist/Sandhya OS.app".
# Python and every part the app needs are bundled inside, so people don't install anything else.
import sys
from PyInstaller.utils.hooks import collect_all, collect_submodules

NAME = "Sandhya OS"
VERSION = "1.2"
WINDOWS = sys.platform == "win32"
MAC = sys.platform == "darwin"

datas = [("index.html", "."), ("orphea.html", "."), ("site.json", ".")]
binaries = []
hiddenimports = ["app"]
for package in ["webview"] + (["screen_brightness_control", "winotify"] if WINDOWS else []):
    d, b, h = collect_all(package)
    datas += d
    binaries += b
    hiddenimports += h
if WINDOWS:
    hiddenimports += collect_submodules("plyer.platforms.win") + ["plyer.facades.notification"]

a = Analysis(
    ["launcher.py"],
    pathex=["."],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    excludes=["tkinter"],
    noarchive=False,
)
pyz = PYZ(a.pure)
icon = "icons/sandhya.ico" if WINDOWS else "icons/sandhya.icns"
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name=NAME,
    console=False,
    icon=icon,
    upx=False,
)
coll = COLLECT(exe, a.binaries, a.datas, name=NAME, upx=False)

if MAC:
    app = BUNDLE(
        coll,
        name=NAME + ".app",
        icon=icon,
        bundle_identifier="com.sandhyaos.desk",
        info_plist={
            "CFBundleName": NAME,
            "CFBundleDisplayName": NAME,
            "CFBundleShortVersionString": VERSION,
            "CFBundleVersion": VERSION,
            "LSMinimumSystemVersion": "11.0",
            "NSHighResolutionCapable": True,
            "NSAppleEventsUsageDescription": "Sandhya OS sets your desktop wallpaper to match its skies and shows reminders.",
            "NSCameraUsageDescription": "Sandhya OS uses the camera only when you take a Sky Snap.",
            "NSMicrophoneUsageDescription": "Sandhya OS uses the microphone only when you record in the music studio.",
        },
    )
