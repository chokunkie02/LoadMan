<div align="center">
<img src="assets/loadman-128.png" width="96" alt="โลโก้ LoadMan">

# LoadMan

ตัวโหลดไฟล์สำหรับ Windows พร้อม extension สำหรับ Chrome, Brave และ Edge

*A download manager for Windows with a Thai UI and a browser extension.*
</div>

![หน้าต่างหลัก](docs/main.png)

## ทำอะไรได้บ้าง

**โหลดไฟล์**
- แบ่งไฟล์โหลดพร้อมกันได้ถึง 8 สาย
- เริ่มโหลดตั้งแต่กล่องข้อมูลไฟล์เด้งขึ้นมา ยังไม่ต้องกดเริ่ม
- หยุดแล้วโหลดต่อได้ ถ้าเว็บรองรับ
- ลิงก์หมดอายุก็ใส่ลิงก์ใหม่แล้วโหลดต่อจากเดิมได้
- โหลดทอร์เรนต์จากไฟล์ `.torrent` และลิงก์ magnet

**วิดีโอและเพลง** (ผ่าน [yt-dlp](https://github.com/yt-dlp/yt-dlp))
- YouTube, TikTok, Instagram และเว็บอื่นที่ yt-dlp รองรับ
- เลือกความละเอียดได้ หรือโหลดเป็น MP3 พร้อมปกและชื่อเพลง
- โหลดทั้ง playlist ได้

**จัดการ**
- แยกไฟล์ลงโฟลเดอร์ตามหมวด จำกัดความเร็ว และตั้งเวลาโหลด
- สั่งปิดเครื่องหรือ sleep หลังโหลดเสร็จ

![หน้าต่างความคืบหน้า](docs/progress.png)

## ติดตั้ง

ตอนนี้ยังไม่มีไฟล์ติดตั้งให้ดาวน์โหลด ต้องสร้างเองจากโค้ด

ต้องมี Windows 11, [Python 3.12](https://www.python.org/downloads/) และ [Inno Setup 6](https://jrsoftware.org/isinfo.php) ส่วนการโหลดวิดีโอต้องมี yt-dlp กับ ffmpeg ด้วย

```powershell
winget install yt-dlp.yt-dlp
winget install Gyan.FFmpeg
```

สร้างตัวติดตั้ง:

```powershell
python -m venv .venv
.\.venv\Scripts\pip install PySide6 libtorrent pyinstaller
.\.venv\Scripts\python -m PyInstaller LoadMan.spec --noconfirm --clean
& "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe" installer\LoadMan.iss
```

> ถ้าติดตั้ง Inno Setup แบบทุกผู้ใช้ `ISCC.exe` จะอยู่ใน `C:\Program Files (x86)\Inno Setup 6`

แล้วเปิด `dist\LoadMan-Setup-1.0.exe` ไม่ต้องใช้สิทธิ์ admin โปรแกรมจะลงที่ `%LOCALAPPDATA%\Programs\LoadMan`

### ใส่ extension ในเบราว์เซอร์

1. เปิดหน้า `chrome://extensions` (Brave ใช้ `brave://extensions`, Edge ใช้ `edge://extensions`)
2. เปิด **Developer mode**
3. กด **Load unpacked** แล้วเลือกโฟลเดอร์ `%LOCALAPPDATA%\Programs\LoadMan\extension`

ทดสอบแล้วใน Edge กับ Brave ส่วน Chrome ยังไม่ได้ทดสอบ

## วิธีใช้

| อยากทำอะไร | ทำยังไง |
|---|---|
| โหลดไฟล์จากเว็บ | คลิกลิงก์ตามปกติ กล่องของ LoadMan จะเด้งขึ้นมา |
| ให้เบราว์เซอร์โหลดเอง | กด `Alt` ค้างตอนคลิก หรือปิด LoadMan |
| โหลดลิงก์หรือไฟล์ที่ไม่ได้ดักไว้ | คลิกขวา → **โหลดด้วย LoadMan** |
| โหลดวิดีโอ | คลิกไอคอน extension หรือปุ่ม **โหลดวิดีโอนี้** บน YouTube |
| เพิ่มลิงก์ที่คัดลอกไว้ | `Ctrl+Alt+D` จากหน้าจอไหนก็ได้ |

ในหน้าต่างหลัก: `Ctrl+V` เพิ่มลิงก์, `Delete` ลบ, `Space` หยุดหรือโหลดต่อ

ถ้าโหลดวิดีโอไม่ได้ ให้กด **อัปเดต yt-dlp** ในเมนูข้างนาฬิกาก่อน เว็บวิดีโอเปลี่ยนบ่อย ตัวเก่าจึงใช้ไม่ได้เป็นระยะ

## ข้อมูลเก็บไว้ที่ไหน

- การตั้งค่าและประวัติอยู่ใน `%APPDATA%\LoadMan` ในเครื่องเท่านั้น
- ไฟล์ที่โหลดอยู่ใน `Downloads` แยกโฟลเดอร์ตามหมวด
- extension คุยกับแอปผ่าน `127.0.0.1:47821` และส่ง cookie ของเว็บที่กดโหลดมาให้แอป เพื่อให้โหลดไฟล์ที่ต้องล็อกอินได้

## สำหรับนักพัฒนา

```powershell
.\.venv\Scripts\python app\main.py        # รันจากโค้ด
.\.venv\Scripts\python -m unittest tests.test_engine tests.test_app tests.test_relay
.\.venv\Scripts\python -m unittest tests.test_video tests.test_torrent   # ต้องต่อเน็ต
.\.venv\Scripts\python tests\ext_test.py edge   # ปิด LoadMan ตัวจริงก่อน เพราะใช้พอร์ตเดียวกัน
```

| โฟลเดอร์ | มีอะไร |
|---|---|
| `app/engine.py` | ตัวโหลด HTTP หลายสาย ไม่พึ่ง Qt |
| `app/manager.py` | คิวที่รวมไฟล์ วิดีโอ และทอร์เรนต์ |
| `app/video.py`, `app/torrent.py` | เรียก yt-dlp และ libtorrent |
| `app/server.py` | รับงานจาก extension |
| `app/ui/` | หน้าต่างทั้งหมด (PySide6) |
| `extension/` | extension แบบ Manifest V3 |
| `installer/` | สคริปต์ Inno Setup |

## หมายเหตุ

โหลดเฉพาะเนื้อหาที่คุณมีสิทธิ์โหลด และทำตามข้อกำหนดของแต่ละเว็บ

## License

[MIT](LICENSE) เอาไปใช้ แก้ และแจกต่อได้ แค่คงข้อความลิขสิทธิ์ไว้
