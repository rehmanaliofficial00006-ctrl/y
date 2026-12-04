"""User Agreement, Terms and Conditions aur Privacy."""

VERSION = "1.0"

TEXT = """MyDownloader - User Agreement, Terms and Conditions
Version 1.0 - Effective date: 4 December 2026
Developer: Abdul Rehman    Contact: rehmanaliofficial444@gmail.com

Khulasa (Roman Urdu): Sirf wahi cheez download karein jo aap ki ho ya jis ki ijazat ho.
DRM torna mana hai. Software baghair kisi guarantee ke diya jata hai.

1. ACCEPTANCE
By installing or using MyDownloader (the app and its browser extension), you agree to these
terms. If you do not agree, do not use the software. If you are under 18, use it only with
the permission of a parent or guardian.

2. LICENSE
You may use the software for lawful purposes. It is provided to you under this agreement,
and third-party components remain under their own licenses.

3. YOUR RESPONSIBILITIES
- Download only content that you own, or have permission or a legal right to download.
- Follow copyright law and the terms of the websites you use.
- Scan downloaded files and open them at your own risk.

4. PROHIBITED USE
You must not use the software to:
- infringe copyright or other rights;
- bypass DRM, paywalls, logins or other access controls;
- download or share illegal or harmful content;
- attack or overload any server or network.

5. PRIVACY
- The developer does not collect analytics or personal data through this software.
- Download history (including links and the page they came from), settings and error logs
  are stored on your computer in the ".mydownloader" folder in your user folder.
- The app connects to the servers of the links you download. Those servers can see your IP
  address, and may receive the address of the page where you found the link.
- The browser extension sends download links and page addresses to the app on your own
  computer (127.0.0.1).
- The clipboard is read when you press Paste, or continuously if you turn on clipboard
  detection.
- To erase your data, close the app and delete the ".mydownloader" folder.

6. THIRD-PARTY SOFTWARE
The software uses components such as Python, Tcl/Tk and FFmpeg (through imageio-ffmpeg).
Each is covered by its own license.

7. NO WARRANTY
The software is provided "as is", without warranty of any kind. Downloads may fail, be
incomplete or be unsafe.

8. LIMITATION OF LIABILITY
To the extent permitted by law, the developer is not liable for any loss or damage,
including lost data, arising from use of the software or of downloaded content.

9. TERMINATION
This agreement ends if you break these terms. You must then stop using the software.
You can end it at any time by uninstalling the app and the extension.

10. CHANGES
These terms may be updated. A new version will be shown in the app for you to accept.

11. GOVERNING LAW
These terms are governed by the laws of Pakistan.
"""


def accepted(path):
    """Kya user ne maujooda version qabool kiya hai?"""
    try:
        with open(path, encoding="utf-8") as f:
            return f.read().strip() == VERSION
    except OSError:
        return False


def accept(path):
    with open(path, "w", encoding="utf-8") as f:
        f.write(VERSION)
