# MyDownloader

Python mein bana simple download manager.

## Features
- Multi-part download (1 se 16 parts)
- Pause, resume, cancel (app band karne ke baad bhi resume, agar server support kare)
- Auto retry, progress, speed, baqi waqt
- Download history
- Type: Video, Audio (MP3) ya Dono (FFmpeg se; exe mein shamil hota hai)
- Duplicate link warning, links file import, Retry, queue priority, SHA-256 verify
- Queue (ek saath kitne downloads), speed limit, scheduler
- Bohat se links ek saath, clipboard se link pakarna
- Auto categories, SHA-256, file/folder kholna
- Naya UI: sidebar filters, search, sorting, progress panel, Settings window
- Pause/Resume all, links export, file delete, settings yaad rehti hain
- Dark mode, mukammal hone par shutdown (Windows)

Schedule aur shutdown ke liye app khuli aur PC jaagta rehna chahiye.

Sirf direct file links (http/https) chalte hain. Video websites ke page links
aur DRM content support nahi hote.

## Browser extension (Chrome / Edge)
1. MyDownloader app kholein (extension ke liye app khuli honi chahiye).
2. Chrome mein `chrome://extensions`, Edge mein `edge://extensions` kholein.
3. **Developer mode** on karein.
4. **Load unpacked** dabayein aur `extension` folder chunein.

Features: file download pakar kar app mein popup, right-click menu, video par
download button, on/off switch. App band ho to browser khud download karta hai.

Hadein: login wale downloads fail ho sakte hain (cookies nahi bheji jati).
Streaming sites (YouTube waghera) aur DRM video support nahi.

## GitHub se .exe banana
1. github.com par nayi repository banayein.
2. Is folder ki saari files upload karein, `.github` folder samet.
   `.github/workflows/build.yml` upload na ho to "Add file > Create new file"
   mein yehi naam likh kar uska code paste karein.
3. **Actions** tab kholein, **Build EXE** chalne dein.
4. Hara tick aane par run kholein, **Artifacts** se `MyDownloader-windows`
   download karein aur zip kholein. Andar `MyDownloader.exe` hai.

## PC par seedha chalana
    pip install imageio-ffmpeg
    python app.py

## Note
Exe signed nahi hai, is liye Windows SmartScreen warning de sakta hai.

## Terms
Dekhein TERMS.txt (app mein "Terms" button se bhi). Text badalne ke liye terms.py
edit karein aur VERSION barhayein.
