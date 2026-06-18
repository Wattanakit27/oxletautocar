# Oxlet Auto — Car Tracking (Django)

ระบบติดตามรถมือสองตั้งแต่ **รถเข้า → ทำสภาพ → ขึ้นโชว์ → ขาย** — Car Code + QR, สแกนเปลี่ยนสเตป,
ต้นทุน/กำไรต่อคัน (P&L), จอง/ลูกค้า, อู่นอก, คลังอะไหล่, Dashboard ผู้บริหาร, แจ้ง LINE
6 บทบาทผ่าน Group · server-rendered + Lucide · ดูสเปก/แผนงานเต็มที่ [CLAUDE.md](CLAUDE.md) · เช็กลิสต์ฟีเจอร์ [FEATURES_100.md](FEATURES_100.md)

## รันแบบ dev (SQLite)
```bash
python -m venv venv && source venv/bin/activate
pip install -r requirements.txt
cp .env.example .env          # DB_HOST เว้นว่าง = SQLite
python manage.py migrate
python manage.py createsuperuser
python manage.py seed_demo     # (ออปชัน) ข้อมูลตัวอย่าง
python manage.py runserver
```
เปิด http://localhost:8000 — ล็อกอินก่อนทุกหน้า · Dashboard, /cars/ รถทั้งหมด, /cars/new/ เพิ่มรถ, /scan/<code>/ หน้าสแกน, /accounting/ การเงิน, /settings/ ตั้งค่า

> Windows: ตั้ง `$env:PYTHONUTF8=1` ก่อนรัน management command ที่พิมพ์ภาษาไทย (เช่น `seed_demo`) กัน console crash

**บัญชีทดสอบ (หลัง `seed_demo` / สร้างเอง):** `admin`/`admin1234` (ผู้บริหาร) · `purchase1` `admin1` `sale1` `chang1` `vendor1` รหัส `test1234` (จัดซื้อ/แอดมิน/เซลล์/ช่าง/อู่นอก)

## ทดสอบบนมือถือจริง + กล้องสแกน QR (Windows)
กล้องสแกน QR ทำงานเฉพาะ **HTTPS** — สคริปต์ `run-mobile.ps1` เปิด Django แล้วต่อ HTTPS tunnel ให้อัตโนมัติ
```powershell
# ครั้งแรกติดตั้ง cloudflared ก่อน (ครั้งเดียว)
winget install Cloudflare.cloudflared

# เปิด PowerShell ที่โฟลเดอร์โปรเจกต์ แล้วรัน
.\run-mobile.ps1
```
สคริปต์จะพิมพ์ลิงก์ `https://xxxx.trycloudflare.com` (สแกนกล้องได้) + `http://<LAN-IP>:8000` (เปิดเร็วๆ บน Wi-Fi เดียวกัน แต่กล้องไม่ทำงาน)

ทดสอบสแกน: เปิดลิงก์ HTTPS บน **PC** → ล็อกอิน `admin` → หน้ารถ → แท็บข้อมูลรถ → โชว์ QR ค้างไว้ ·
บน **มือถือ** เปิดลิงก์เดียวกัน → ล็อกอิน `chang1` → "งานของฉัน" → ปุ่มสแกนมุมขวาล่าง → เล็งกล้องไป QR บนจอ PC
หยุด: `Ctrl+C` (ปิด Django + tunnel ให้เอง)

> ต้องมี `venv\Scripts\python.exe` อยู่แล้ว · สคริปต์ตั้ง `ALLOWED_HOSTS=*` + `SITE_URL` เป็นลิงก์ tunnel ให้ QR ฝัง URL ถูก (dev เท่านั้น)

## รัน production (Docker + Postgres)
```bash
cp .env.example .env   # ตั้ง DB_HOST=db, DEBUG=False, SITE_URL จริง, LINE token
docker compose up -d --build
docker compose exec web python manage.py createsuperuser
```
ตั้งโลโก้/รายละเอียดเว็บที่ `/settings/site/` (ไม่ต้องแก้โค้ด) · ปริ้น QR หลายคันที่ `/cars/qr-print/`
