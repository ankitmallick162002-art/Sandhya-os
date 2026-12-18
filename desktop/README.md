# Sandhya OS desktop app

This folder builds the downloadable Sandhya OS apps. You never need to build them yourself:
GitHub does it every time something in this folder changes (see `.github/workflows/build-desktop.yml`),
then puts the files on the **desktop-latest** release.

| File | For | What the person does |
|---|---|---|
| `Sandhya-OS-Setup.exe` | Windows 10 and 11 | Open it, click Install. Sandhya OS appears on the Desktop and in the Start menu. |
| `Sandhya-OS-Mac-AppleSilicon.dmg` | Macs with an Apple chip (M1 and newer) | Open it, drag Sandhya OS into Applications. |
| `Sandhya-OS-Mac-Intel.dmg` | Macs with an Intel chip | Same as above. |

Python and everything the app needs are inside, so nothing else has to be installed.

Download links that always point to the newest build (the website uses these):

- https://github.com/ankitmallick162002-art/Sandhya-os/releases/latest/download/Sandhya-OS-Setup.exe
- https://github.com/ankitmallick162002-art/Sandhya-os/releases/latest/download/Sandhya-OS-Mac-AppleSilicon.dmg
- https://github.com/ankitmallick162002-art/Sandhya-os/releases/latest/download/Sandhya-OS-Mac-Intel.dmg

## Link the app to your website
When Sandhya OS is online with https, add a repository variable named `SANDHYA_SITE_URL`
(Settings > Secrets and variables > Actions > Variables) with its address, for example
`https://sandhya.example.com`, then run the workflow again (Actions > Build Sandhya OS desktop apps > Run workflow).
The app then opens the customer's account, so a plan bought on the website is already active.

## The first-time security prompt
These builds are not signed with paid certificates, so the first time someone opens Sandhya OS:
- **Windows** may say "Windows protected your PC". Click **More info**, then **Run anyway**.
- **Mac** says Apple could not verify it. Click **Done**, open **System Settings > Privacy & Security**,
  scroll down and click **Open Anyway**.

To remove these prompts you need an Apple Developer account (for Mac signing and notarization) and a
Windows code-signing certificate. The workflow can be extended to sign with them.

## Files
- `app.py`, `index.html`, `orphea.html`: the app itself
- `launcher.py`: starts the app; also the self-check the build runs
- `sandhya.spec`: how PyInstaller packs the app (Windows .exe, Mac .app)
- `installer.iss`: the Windows installer (Inno Setup)
- `icons/`: the app icon for Windows (.ico) and Mac (.icns)
