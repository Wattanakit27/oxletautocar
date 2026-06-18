# CLAUDE.md — Oxlet Auto: ระบบติดตามรถ (Django)

> ทั้ง **สเปก** และ **แผนงาน dev คนเดียว** ตั้งแต่วางระบบจน deploy
> โปรเจกต์นี้รันได้จริงแล้ว — อ่านไฟล์นี้ก่อนทำงานต่อทุกครั้ง
>
> **สถานะล่าสุด:** เฟส 1 เสร็จ + frontend พรีเมียม (โทนเทา-ครีม-ม่วง, liquid glass, Lucide), **ล็อกอิน + 6 บทบาท**,
> backoffice เป็นหน้าเว็บ custom ครบ
> **เซสชันก่อน (ดู §22):** ยกเครื่องลุคพรีเมียม + popup ทุกฟอร์ม + ตั้งค่าเว็บไม่ต้องแก้โค้ด (`SiteSetting`),
> ปริ้น QR หลายคัน, **Dashboard ผู้บริหาร** — KPI การเงิน 5 ใบ เห็นเฉพาะผู้บริหาร (`is_exec`)
> **เซสชันล่าสุด (ดู §23):** ยกระดับ **อนิเมชัน/ความสมูททั้งเว็บ** (count-up, entrance reveal กลาง, โดนัทวาดกวาด, lightbox สแกน),
> **skeleton loading แยกรูปแบบตามหน้า**, kanban โชว์**ผู้รับผิดชอบ**, accounting เพิ่ม**ยอดรายเดือน + ตัวกรองสาขา/ปี**
> (แก้บั๊กยอดขาย: อิง `ScanLog` สเตป sold แทน `Sale`), หน้าสแกนบันทึกแล้วเด้งกลับ my_jobs · **ขึ้น GitHub แล้ว**
> ดูรายละเอียดที่ §5b (บทบาท), §13 (UI/auth), §14–§22 (โมดูลต่างๆ), **§23 (เซสชันล่าสุด)**

---

## 0. TL;DR

ระบบติดตามรถมือสองตั้งแต่ **รถเข้า → ทำสภาพ → ขึ้นโชว์ → ขาย**
รถเข้า → ระบบ gen **Car Code** + ปริ้น **QR** แปะหน้ารถ → คนงานสแกนเปลี่ยนขั้น →
บันทึก DB → อัปเดต Dashboard + แจ้ง **LINE** → วัด **T2L** + ต้นทุน/กำไรต่อคัน

**Stack:** Django 5 + DRF · PostgreSQL · Docker · LINE Messaging API · QR (qrcode lib)
· Auth: Django session login + **6 บทบาทผ่าน Group** · Frontend: server-rendered + Lucide icons (CDN)

---

## 1. เป้าหมาย & KPI

| ปัญหาเดิม | ระบบแก้ |
|---|---|
| ไม่รู้รถอยู่ขั้นไหน | Dashboard real-time |
| รถค้างนาน จมทุน | นับวันค้าง + เตือนอัตโนมัติ |
| ไม่รู้ต้นทุนจริงก่อนตั้งราคา | บันทึกค่าซ่อม/สี/อะไหล่ → กำไรคาด |
| ส่งต่องานช่างตกหล่น | แจ้ง LINE ตอน handoff |

**KPI:** T2L เฉลี่ย ≤ 5 วัน · รถค้าง > 3 วัน = แดง · รู้กำไรคาดต่อคัน
> รถจอดเฉยมีต้นทุนจม ~วันละ 40$/คัน — ยิ่งทำเร็ว ยิ่งได้ขายเร็ว

---

## 2. สถาปัตยกรรม

```
[คนงานสแกน QR] → /scan/<code>/ (Django template + JS)
       │  POST /api/cars/<code>/scan/   (DRF)
       ▼
[Django views] → models (Car.change_stage)
       ├─ บันทึก ScanLog
       ├─ update Car.stage / stage_since
       ├─ stage==show → set frontline_at (หยุดนับ T2L)
       └─ stage ∈ NOTIFY → cars/line.py push เข้า LINE
       ▼
[PostgreSQL]  ◄── Dashboard / Kanban (server-rendered) อ่านตรงจาก ORM
```

ทุก logic อยู่ใน Django (ไม่พึ่ง n8n/Sheets แล้ว) — DB เดียว จบในแอปเดียว

---

## 3. โครงไฟล์ (ที่มีจริงในโปรเจกต์นี้)

```
oxlet_tracking/
├── manage.py
├── requirements.txt · .env.example · Dockerfile · docker-compose.yml · README.md
├── config/
│   ├── settings.py      ← DB switch (Postgres ถ้าตั้ง DB_HOST, ไม่งั้น SQLite), TZ Bangkok, CORS
│   ├── urls.py          ← admin/ + include cars
│   └── wsgi.py / asgi.py
├── static/img/ox_logo.png  ← ☆ โลโก้ (STATICFILES_DIRS ชี้มาที่ static/)
├── cars/
│   ├── constants.py     ← STAGES (ไอคอน = ชื่อ Lucide), BRANCH/STATUS/COST_TYPE/SOURCE/CATEGORY_CHOICES, NOTIFY
│   ├── models.py        ← Car, CarPhoto(☆ แกลเลอรี), ScanLog, Cost (+ gen code, T2L, profit, cover)
│   ├── roles.py         ← 6 บทบาท + STAGE_ROLES + can_view_cars/can_view_finance(☆) + role_required
│   ├── context_processors.py ← ส่ง flag สิทธิ์ (can_*, is_worker, role_label) เข้าทุก template
│   ├── forms.py         ← CarForm(ขยายฟิลด์ + MoneyInput☆), CostForm, UserCreate/EditForm
│   ├── serializers.py   ← CarSerializer (มี computed fields), CarCreateSerializer
│   ├── views.py         ← หน้าเว็บ + car_list(☆) + CRUD รถ/ค่าใช้จ่าย + my_jobs + จัดการ user + API
│   ├── urls.py · admin.py · line.py
│   ├── migrations/0001..0005  ← 0002 photo, 0003 CarPhoto, 0004 ฟิลด์รถ, 0005 category
│   └── management/commands/seed_demo.py
└── templates/
    ├── base.html        ← layout กลาง (sidebar + topbar + back btn☆ + โปรไฟล์มุมขวา☆ + .stage-ic)
    ├── _sidebar.html    ← sidebar (โลโก้☆, เมนูตามบทบาท: Dashboard/Kanban/รถทั้งหมด/เพิ่มรถ)
    ├── login.html · dashboard.html(KPI+chip เท่านั้น) · kanban.html · scan.html
    ├── car_list.html    ← ☆ หน้ารถทั้งหมด (การ์ดแถว + ฟิลเตอร์ + เรียงลำดับ + ค้นหา)
    ├── car_detail.html  ← ศูนย์รวมต่อคัน (แกลเลอรี+QR+การเงิน+อุปกรณ์+เอกสาร popup+ประวัติ) · จำกัดตามสิทธิ์
    ├── car_form.html    ← ฟอร์มรถ 2 คอลัมน์ (รูป+เช็กลิสต์ ซ้าย / ข้อมูล+การเงิน+เอกสาร ขวา)
    ├── car_delete.html · cost_form.html · my_jobs.html · user_list.html · user_form.html
```
> ★ = เซสชัน UI+auth (§13) · ☆ = เซสชันล่าสุด (§14)

---

## 4. Data Model (Django models)

**Car** — `code`(PK, gen อัตโนมัติ), branch, plate, **vin**, brand, model, year, color, km,
**category**(SUV/MPV/กระบะ/เก๋ง...), **source**(เต็นท์/ประมูล/เทิร์น/ขายตรง), **parking_zone**,
`stage`, `stage_since`, `date_in`, `frontline_at`,
`cost_buy`, **intake_cost**(ค่าใช้จ่ายแรกเข้า), `cost_recon`, `price_sell`, `price_final`,
`status`(active/sold/hold), `photo`(legacy เดี่ยว — เลิกใช้ในฟอร์ม),
**equip_spare_key/spare_tire/manual/jack**(bool เช็กลิสต์อุปกรณ์),
**doc_registration/doc_contract**(FileField เล่ม/สัญญา), note

computed `@property`: `days_in_stage`, `t2l`, `t2l_done`, `flag`(ok/amber/red),
`profit_est`(= ขาย − ทุน − แรกเข้า − ค่าทำ), `stage_name`, `stage_icon`(ชื่อ Lucide), `qr_url`,
**`cover`**(รูปแรกในแกลเลอรี fallback `photo`)

**CarPhoto** ☆ — car(FK related_name=`photos`), image(ImageField `cars/Y/m/`), created_at → แกลเลอรีหลายรูป/คัน
**ScanLog** — car(FK), stage, worker_name, worker_id(LINE userId), photo, note, created_at
**Cost** — car(FK), type(ซ่อม/สี/อะไหล่/อู่นอก), detail, amount, vendor, approved_by
→ `Cost.save()` รวมยอด update `Car.cost_recon` อัตโนมัติ

### Car Code (gen ใน `Car.save()`)
แยกสาขา `CB-0001` (ชลบุรี) / `SP-0001` (สมุทรปราการ)
ใช้ `select_for_update()` + `Max(code)` กัน race → เลขถัดไป zero-pad 4 หลัก
> ✅ ทดสอบแล้ว: สร้างสลับสาขาได้เลขแยกถูกต้อง

---

## 5. ขั้นตอน 10 สเตจ (`cars/constants.py`)

intake(แจ้ง) → inspect → repair(แจ้ง) → paint → detail → qc(แจ้ง) →
photo → **show(หยุดนับ T2L, แจ้ง)** → reserve(แจ้ง) → sold(แจ้ง)

- ขั้น "แจ้ง" = อยู่ใน `STAGE_NOTIFY` → push LINE (ไม่สแปมทุกขั้น)
- ยอมให้กระโดดขั้น แต่บันทึก log ทุกครั้ง
- T2L = `frontline_at − date_in` (เซ็ตตอนเข้า `show`)

---

## 5b. บทบาท & สิทธิ์ (`cars/roles.py`)

**1 user = 1 บทบาท** เก็บผ่าน Django **Group** (superuser นับเป็น ผู้บริหาร เสมอ)

| บทบาท (Group) | จัดการ user | เพิ่มรถ | แก้ข้อมูลรถ | ค่าใช้จ่าย | Dashboard/Kanban | สเตจที่กดได้ |
|---|---|---|---|---|---|---|
| **Executive** ผู้บริหาร | ✅ | ✅ | ✅ | ✅ | ✅ | ทุกสเตจ |
| **Purchasing** จัดซื้อ | ✗ | ✅ | ✅ | ✅ | ✅ | intake, inspect |
| **Admin** แอดมิน | ✅ | ✗ | ✅ | ✗ | ✅ | — |
| **Sales** เซลล์ | ✗ | ✗ | ✗ | ✗ | ดู(อ่าน)☆ | qc, photo, show, reserve, sold |
| **Technician** ช่าง | ✗ | ✗ | ✗ | ✗ | ดู(อ่าน)☆ | repair, detail |
| **Vendor** อู่นอก | ✗ | ✗ | ✗ | ✗ | →my-jobs | paint, repair |

**กฎสำคัญ — "สแกนก่อนทำงาน":**
- บทบาททำงาน (Sales/Technician/Vendor) เปลี่ยนสเตจได้ **ทางการสแกน QR เท่านั้น** (`/api/cars/<code>/scan/`) → หน้าสแกนโชว์เฉพาะปุ่มสเตจของบทบาทตัวเอง · บันทึกชื่อผู้ทำจาก user ที่ล็อกอิน**อัตโนมัติ**
- Executive/Purchasing เปลี่ยนสเตจ **ตรงผ่าน UI** ได้ ผ่าน `car_stage` view (`can_set_stage_direct`) — workers ถูกบล็อก 403

**สิทธิ์ "ดู" 2 ระดับ (☆ เซสชันล่าสุด):**
- `can_view_cars` = Exec/Purchasing/Admin/**Sales/Tech** → เข้า Dashboard + รถทั้งหมด + รายละเอียดรถ (Vendor เด้งไป my-jobs)
- `can_view_finance` = **Exec/Purchasing เท่านั้น** → ในหน้ารายละเอียดเห็น QR / การเงินเต็ม(ทุน/กำไร) / ตารางค่าใช้จ่าย / ปุ่มหน้าสแกน
  · Admin/Sales/Tech เห็นรายละเอียดแบบจำกัด: **ไม่มี QR, การเงินเห็นแค่ราคาขาย, ไม่มีตารางค่าใช้จ่าย, อุปกรณ์เป็นเช็กบ็อกซ์ disabled**

- helper: `get_role`, `can_add_car/edit_car/delete_car/add_cost/manage_users`, `can_view_admin/view_cars/view_finance`, `is_worker/is_exec`, `allowed_stages`, `can_set_stage[_direct]`, `set_user_role`, decorator `role_required(check)`

> เฟส 1 ใช้ login **username/password**. เฟส 2 จะเปลี่ยนเป็น **LINE Login** (ต้องมี channel + HTTPS)

---

## 6. API Endpoints (DRF)

| method | path | ทำอะไร |
|---|---|---|
| GET | `/api/cars/` | รถทั้งหมด + computed fields (dashboard/kanban) |
| GET | `/api/cars/<code>/` | รถ 1 คัน + logs |
| POST | `/api/cars/<code>/scan/` | เปลี่ยนขั้น (`{stage}`) → เช็คสิทธิ์บทบาท → +log (ชื่อจาก user) → แจ้ง LINE |
| POST | `/api/cars/new/` | สร้างรถ + gen code → คืน `code, qr_url, qr_png` |

**หน้าเว็บ (ต้องล็อกอินทั้งหมด):**

| path | name | ทำอะไร | สิทธิ์ |
|---|---|---|---|
| `/login/` `/logout/` | login/logout | เข้า/ออกระบบ | ทุกคน |
| `/` | dashboard | ภาพรวม (KPI + จำนวนรถต่อสเตป) — Vendor เด้งไป my-jobs | view_cars |
| `/cars/` | car_list ☆ | รถทั้งหมด (การ์ดแถว + ฟิลเตอร์ branch/stage/category + sort + ค้นหา) | view_cars |
| `/kanban/` | kanban | บอร์ดตามสเตจ | view_admin |
| `/cars/new/` | car_create | เพิ่มรถ (ฟอร์มขยาย + แกลเลอรีรูป) → บันทึกแล้วเด้งไป car_detail | add_car |
| `/cars/<code>/` | car_detail | ศูนย์รวม (แกลเลอรี+QR+การเงิน+เอกสาร+ประวัติ) — เนื้อหาจำกัดตาม view_finance | view_cars |
| `/cars/<code>/edit/` | car_edit | แก้ข้อมูลรถ (ไม่มี stage) | edit_car |
| `/cars/<code>/delete/` | car_delete | ลบรถ | exec |
| `/cars/<code>/stage/` | car_stage | เปลี่ยนสเตจตรง (ไม่สแกน) POST | exec/purchasing |
| `/cars/<code>/costs/new/` · `/costs/<id>/edit/` · `/costs/<id>/delete/` | cost_* | CRUD ค่าใช้จ่าย | add_cost |
| `/scan/<code>/` | scan | หน้าสแกนมือถือ (ปุ่มกรองตามบทบาท) | login |
| `/qr/<code>.png` | qr_png | รูป QR ปริ้น | login |
| `/my-jobs/` | my_jobs | งานของฉัน (รถในสเตจตัวเอง + สแกน QR) | login (worker) |
| `/users/` · `/users/new/` · `/users/<id>/edit/` | user_* | จัดการผู้ใช้/บทบาท | manage_users |
| `/admin/` | — | Django admin (fallback) | superuser |
> ✅ ทุก endpoint + ทุกบทบาท ทดสอบ access matrix ผ่าน (200/302/403 ถูกตามสิทธิ์)

---

## 7. รันโปรเจกต์

**Dev (SQLite):**
```bash
pip install -r requirements.txt
cp .env.example .env            # DB_HOST เว้นว่าง = SQLite
python manage.py migrate
python manage.py createsuperuser
python manage.py seed_demo      # ข้อมูลตัวอย่าง 5 คัน
python manage.py runserver
```
**Prod (Docker + Postgres):**
```bash
cp .env.example .env            # DB_HOST=db, DEBUG=False, SITE_URL จริง, LINE token
docker compose up -d --build
docker compose exec web python manage.py createsuperuser
```

---

## 8. Roadmap — Solo Dev

### 🟢 เฟส 1 — MVP + UI/Auth (✅ เสร็จในโปรเจกต์นี้)
- [x] models Car/ScanLog/Cost + gen code + T2L/กำไร
- [x] API: list/get/scan/new
- [x] หน้า Dashboard / Kanban / Scan (มือถือ) / QR png
- [x] **Frontend ใหม่:** ธีมฟ้า-ขาว, sidebar กลาง (component), ไอคอน Lucide
- [x] **ระบบล็อกอิน** (Django session) + บังคับล็อกอินทุกหน้า front
- [x] **6 บทบาท** (Group) + สิทธิ์ตาม matrix + ปุ่มสเตจกรองตามบทบาท + "สแกนก่อนทำงาน"
- [x] **CRUD custom:** เพิ่ม/แก้/ลบรถ, ค่าใช้จ่าย (recon auto), car_detail, my_jobs
- [x] **จัดการผู้ใช้/บทบาท** ผ่านหน้าเว็บ (Exec/Admin) — ไม่ต้องเข้า Django admin
- [x] seed_demo + ทดสอบ access matrix ทุกบทบาทผ่าน
- [ ] **เหลือ:** ตั้ง LINE token จริง, deploy ขึ้น server, self-host Lucide, ปริ้น QR แปะรถจริง

### 🟡 เฟส 2 — LINE & ฉลาดขึ้น
- [ ] **LINE Login (LIFF)** แทน login ธรรมดา → ดึง userId/ชื่อโปรไฟล์ (ต้องมี channel + HTTPS) — #76
- [ ] อัปโหลดรูปตอนสแกน (ScanLog.photo มีฟิลด์แล้ว — ต่อ UI + media storage)
- [ ] Daily stuck-car alert (รถค้าง > 3 วัน) — Celery beat / cron + LINE
- [ ] เช็กลิสต์ก่อนกด `show` (รูปครบ/ตั้งราคาแล้ว)
- [ ] self-host `lucide.min.js` ลง static/ (เลิกพึ่ง CDN)

### 🔵 เฟส 3 — ขยาย
- [ ] อนุมัติราคาซ่อม (ช่างเสนอ → หัวหน้าอนุมัติ)
- [ ] ติดตามงานอู่นอก/ร้านสี (sublet) + วันครบกำหนด
- [ ] รายงานกำไร/T2L เฉลี่ยรายเดือน/สาขา (charts)
- [ ] เชื่อมหน้าประกาศขาย (auto-list ตอน photo/show)
- [x] ~~permission ตามตำแหน่ง~~ → ทำแล้วในเฟส 1 (6 บทบาท)

---

## 9. Deploy Checklist

- [ ] server (VPS เดียวกับ n8n ได้): ติดตั้ง Docker
- [ ] `.env`: `DEBUG=False`, `SECRET_KEY` สุ่มใหม่, `ALLOWED_HOSTS`, `SITE_URL=https://track.oxletauto.com`
- [ ] DNS `track.oxletauto.com` → server (ผ่าน Cloudflare ที่ใช้อยู่)
- [ ] reverse proxy (Nginx/Caddy/Cloudflare Tunnel) + HTTPS หน้า gunicorn
- [ ] `docker compose up -d --build` → `migrate` → `createsuperuser`
- [ ] `collectstatic` (อยู่ใน Dockerfile แล้ว)
- [ ] ตั้ง LINE: `LINE_CHANNEL_TOKEN`, `LINE_GROUP_ID` (ดึง groupId จาก webhook event จริง)
- [ ] ทดสอบสแกนบนมือถือจริง (กล้อง → เปิดถูกหน้า → เปลี่ยนขั้น → เด้ง LINE)

---

## 10. Security

- ✅ **ทุกหน้า front บังคับล็อกอินแล้ว** (`@login_required` / `@role_required`) — คนนอกเข้าไม่ได้
- ✅ **API scan เช็คสิทธิ์บทบาท** ก่อนเปลี่ยนสเตจ + ต้องล็อกอิน (กันยิงตรง)
- prod ตั้ง `CORS_ALLOWED_ORIGINS` (ปิด allow-all — settings ทำ switch ตาม DEBUG ให้แล้ว)
- หน้าสแกน/ฟอร์มใช้ CSRF token (logout เป็น POST form ตามมาตรฐาน Django 5)
- credentials (SECRET_KEY, LINE token, DB pass) อยู่ใน `.env` เท่านั้น — `.gitignore` กันไว้แล้ว
- อย่า expose `/admin/` ออกเน็ตโดยไม่มี IP allowlist/strong password (เปิดเฉพาะ superuser)

---

## 11. ⚠️ Gotchas

| ปัญหา | วิธีแก้ |
|---|---|
| SQLite disk I/O error บน network/mounted FS | dev ใช้ดิสก์ปกติ; prod ใช้ Postgres |
| เวลาเพี้ยน | `TIME_ZONE='Asia/Bangkok'`, `USE_TZ=True` (ตั้งแล้ว) — แสดงผลใช้ `localtime` |
| LINE push ไม่เข้า | groupId ผิด/บอทไม่อยู่ในกลุ่ม — ดึง id จาก webhook จริง |
| QR ชี้ผิดโดเมน | ตั้ง `SITE_URL` ให้ตรง prod ก่อน gen/ปริ้น QR |
| code ซ้ำตอนเพิ่มพร้อมกัน | ใช้ `select_for_update` แล้ว — ต้องรันบน DB ที่รองรับ (Postgres) |
| static ไม่ขึ้นตอน prod | `collectstatic` + เสิร์ฟผ่าน proxy/whitenoise |
| **Windows: management cmd ที่ print ไทย crash** (`UnicodeEncodeError` cp1252) | ตั้ง `$env:PYTHONUTF8=1` ก่อนรัน (เช่น `seed_demo`) — Linux/Docker ไม่เจอ |
| ไอคอน Lucide ไม่ขึ้นตอนออฟไลน์ | ตอนนี้โหลดจาก CDN (unpkg) — prod ควร self-host ลง static/ |
| ลบ Cost แบบ `queryset.delete()` ไม่ recalc recon | ใช้ `instance.delete()` (หน้าเว็บทำถูกแล้ว) — bulk delete ข้าม model.delete() |
| กล้องสแกน QR ไม่ทำงาน | ต้อง secure context (HTTPS หรือ localhost) — มือถือจริงต้อง HTTPS |
| popup ดูเอกสาร/รูปใน iframe ขึ้น "refused to connect" | Django ใส่ `X-Frame-Options: DENY` กับทุก response — ตั้ง `X_FRAME_OPTIONS="SAMEORIGIN"` แล้ว (รูปใช้ `<img>`, PDF ใช้ iframe) |
| ช่องตัวเลขใส่ comma แล้ว submit ไม่ผ่าน validation | ใช้ widget `MoneyInput` (forms.py) ตัด comma ฝั่ง server ก่อน + JS format ตอน blur |
| ไอคอน option ใน `<select>` / ข้อความ JS | ใส่ `<i data-lucide>` ไม่ได้ — ใช้ชื่อสเตปล้วน (ดู car_list dropdown / scan.js) |

---

## 12. คำสั่งสำหรับ Claude เวลาช่วยงานต่อ
- โปรเจกต์ Django ล้วน — แก้ที่ `cars/` เป็นหลัก
- ภาษา: UI/คอมเมนต์ไทย, โค้ด/ฟิลด์อังกฤษ · TZ Bangkok เสมอ
- ทำตามเฟสใน §8 อย่าทำทีเดียวจบ
- LINE logic อยู่ `cars/line.py` — ขยายตาม skill `line-bot-oxlet`
- **สิทธิ์:** เพิ่มหน้าใหม่ → ครอบ `@role_required(roles.can_xxx)` เสมอ · เพิ่มเมนู → แก้ `_sidebar.html` + gate ด้วย flag จาก `context_processors.perms`
- **ธีม/CSS:** ใช้ component กลางใน `base.html` (`.card .frm .grid2 .pill .status .stage-btns` ฯลฯ) — หน้าใหม่ `{% extends "base.html" %}` ได้ครบ
- รัน/ทดสอบบน Windows: `$env:PYTHONUTF8=1` ก่อนเสมอ (กัน console crash)

---

## 13. สิ่งที่ทำแล้ว (เซสชัน UI + Auth + บทบาท)

**Frontend ใหม่ทั้งชุด** (ธีมฟ้า-ขาว #3b6fe0, โทนสว่าง):
- `base.html` = layout กลาง (sidebar + topbar + CSS/JS ร่วม) · ทุกหน้า extend
- `_sidebar.html` = component sidebar เดียว — ย่อ/ขยายได้ (จำสถานะ localStorage), เมนูย่อยกางได้, ไฮไลต์อัตโนมัติ, เมนู**โชว์ตามบทบาท**
- ไอคอน **Lucide** (CDN `unpkg`) ผ่าน `data-lucide` → `lucide.createIcons()`

**Auth + 6 บทบาท** (ดู §5b) — ระบบล็อกอิน, `roles.py`, `context_processors.py`, หน้า `login.html`, จัดการ user/บทบาทผ่านเว็บ

**Backoffice → หน้าเว็บ custom:** เพิ่ม/แก้/ลบรถ, CRUD ค่าใช้จ่าย, car_detail (ศูนย์รวม), เปลี่ยนสเตจผ่าน UI (Exec/จัดซื้อ) + สแกน (บทบาททำงาน), my_jobs

**บัญชีทดสอบ** (สร้างไว้ใน DB dev แล้ว):
| user | รหัส | บทบาท |
|---|---|---|
| `admin` | `admin1234` | ผู้บริหาร (superuser) |
| `purchase1` | `test1234` | จัดซื้อ |
| `admin1` | `test1234` | แอดมิน |
| `sale1` | `test1234` | เซลล์ |
| `chang1` | `test1234` | ช่าง |
| `vendor1` | `test1234` | อู่นอก |
> 6 Groups (Executive/Purchasing/Admin/Sales/Technician/Vendor) ถูกสร้างแล้ว — เพิ่มคนใหม่ผ่านหน้า `/users/`

**ยังไม่ทำ (เฟส 2):** LINE Login, อัปโหลดรูปตอนสแกน (ScanLog), self-host Lucide, daily alert

---

## 14. สิ่งที่ทำแล้ว (เซสชันล่าสุด — รูป/ฟอร์ม/รายการรถ/สิทธิ์/UI)

**แกลเลอรีรูปรถ (หลายรูป/คัน)** — model `CarPhoto` + `Car.cover`
- ฟอร์มรถ: อัปโหลดหลายรูป (สะสม), ลากวางที่ปุ่ม "เพิ่มรูป", แถบรูปย่อย, hero มีลูกศรเลื่อน, รูปแรก = ปก
- car_detail: แกลเลอรี (hero + ลูกศร + คลิกรูปย่อยสลับ)
- รูปใหญ่ใช้ `object-fit:contain` ไม่ครอบขอบ

**ฟอร์มเพิ่ม/แก้รถ ขยายเต็ม** (`car_form.html` — 2 คอลัมน์)
- ฟิลด์ใหม่: VIN, ประเภทรถ(category), แหล่งที่มา(source), จุดจอด/โซน, ค่าใช้จ่ายแรกเข้า(intake_cost),
  เช็กลิสต์อุปกรณ์ 4 รายการ, เอกสารแนบ 2 ไฟล์ (FileInput), ปุ่ม OCR (placeholder เฟส 2)
- ช่องกรอกสไตล์ขาว-มน + ไอคอน Lucide นำหน้า (`.ic-in`) · ตัวเลขใส่ comma (widget `MoneyInput`)
- ปุ่มบันทึก/ยกเลิก = footer ในการ์ดชิดขวา · บันทึก/ยกเลิก → ไป **car_detail** (ลบ → car_list)

**หน้า "รถทั้งหมด" `/cars/` (`car_list`)** — แยกตารางออกจาก dashboard
- dashboard เหลือ **KPI + จำนวนรถต่อสเตป** เท่านั้น
- car_list = **การ์ดแถว**: รูปปก + สเตป(เหนือรูป) + ชื่อ/ทะเบียน + ป้าย + ราคาขาย(แทนกำไร) + ปุ่ม
- แถบเดียว: ฟิลเตอร์ **สาขา/สเตป/ประเภท** (server-side, GET) + ค้นหา(client) + **เรียงลำดับ** + เพิ่มรถ
  · select เชื่อมฟอร์มซ่อนด้วย `form="filterForm"` · แท็บสถานะ(ปกติ/เฝ้าระวัง/ค้าง) + ค้นหา = client

**car_detail แสดงฟิลด์ใหม่ + เอกสาร popup**
- โชว์ VIN/ประเภท/แหล่งที่มา/จุดจอด, ค่าใช้จ่ายแรกเข้า, เช็กลิสต์อุปกรณ์
- เอกสารเปิดเป็น **popup (modal)** ในหน้าเดิม (รูป=`<img>`, PDF=iframe) → ต้องตั้ง `X_FRAME_OPTIONS="SAMEORIGIN"`
- จัดวาง: ซ้าย=รูป+ข้อมูล+ค่าใช้จ่าย / ขวา=QR+การเงิน+อุปกรณ์+ประวัติ

**UI/branding** (base.html + _sidebar.html)
- **โลโก้** `static/img/ox_logo.png` ที่หัว sidebar (ตั้ง `STATICFILES_DIRS=[BASE_DIR/"static"]`)
- **โปรไฟล์** (avatar+ชื่อ+บทบาท) ย้ายไปมุมขวาบน topbar · **ปุ่มย้อนกลับ** เฉพาะหน้าย่อย (ไม่โชว์ใน dashboard/kanban/car_list/users)
- sidebar เมนู: ตัดกลุ่ม "รถ" → เป็นเมนูตรง Dashboard/Kanban/รถทั้งหมด/เพิ่มรถ

**ตัวเลข & ไอคอน**
- **comma คั่นหลักพัน**: display ใช้ `humanize.intcomma` (เพิ่ม `django.contrib.humanize`), ฟอร์มใช้ `MoneyInput`
- **อิโมจิ → Lucide icon**: `STAGES` ใน constants เก็บชื่อ Lucide, template render `<i data-lucide class="stage-ic">`
  (ใน `<select>`/JS ใส่ icon ไม่ได้ → ใช้ชื่อล้วน)

**สิทธิ์ (roles.py + context_processors.py)**
- `can_view_cars` (Exec/Purchasing/Admin/**Sales/Tech**) → ดู Dashboard/รถทั้งหมด/รายละเอียด (อ่าน)
- `can_view_finance` (**Exec/Purchasing**) → เห็น QR/การเงินเต็ม/ค่าใช้จ่าย/ปุ่มสแกน ในรายละเอียด
- ดูสรุปสิทธิ์ที่ §5b · ทดสอบ render ทุกบทบาทผ่าน (200/302/403 + ปุ่มซ่อนถูกต้อง)

**migrations เพิ่ม:** 0002(photo เดี่ยว), 0003(CarPhoto), 0004(vin/source/parking_zone/intake_cost/เช็กลิสต์/เอกสาร), 0005(category)
> หมายเหตุ: รันบน Windows ต้อง `$env:PYTHONUTF8=1` เสมอ · แก้ `settings.py` (humanize/STATICFILES_DIRS/X_FRAME) ต้องรีสตาร์ท server

---

## 15. สิ่งที่ทำแล้ว (เซสชันการจอง/ขาย — Sale)

อ้างอิงระบบเดิม (legacy PHP) แท็บ "รายละเอียดการขาย" → ทำเป็น **ระบบการจอง/ขายต่อคัน** ในของเรา

**model `Sale`** (`models.py`) — car(FK related_name=`sales`), customer_name, customer_phone,
salesperson(FK User, SET_NULL), status, deposit, price_final, note, created/updated_at
- `SALE_STATUSES` (constants.py): จอง/รอทำสัญญา/อนุมัติ/ไม่อนุมัติ/ขายแล้ว/ยกเลิก + สี badge + `status_name`/`status_color`
- **ผูกกับสเตป**: `_sync_car_from_sale()` (views) — จอง/รอทำสัญญา/อนุมัติ → รถเลื่อนเป็น `reserve` ·
  ขายแล้ว → `sold` + เซ็ต `car.price_final` จากใบขาย + แจ้ง LINE (ผ่าน change_stage) · ไม่อนุมัติ/ยกเลิก = ไม่แตะสเตป
- หมายเหตุ: การจอง/ขายเป็น action หน้าโต๊ะเซลล์ → เลื่อนสเตปผ่าน UI ได้ (ข้ามกฎ "สแกนก่อน") โดยตั้งใจ

**สิทธิ์**: `can_manage_sales` = **Exec/Purchasing/Sales** (roles.py + context_processors)
→ เติมช่องว่างบทบาท Sales ที่เดิมทำได้แค่สแกน · ราคามัดจำเห็นเฉพาะ `can_view_finance`

**หน้า/route**: `cars/<code>/sales/new/` (sale_create), `sales/<pk>/edit/`, `sales/<pk>/delete/`
- `sale_form.html` (ฟอร์ม 2 คอลัมน์ตามแพตเทิร์น cost_form) · auto-fill salesperson=ตัวเอง(ถ้าเป็น Sales) + price_final=ราคาตั้งขาย
- **section "การจอง/ขาย"** ใน `car_detail.html` (คอลัมน์ซ้าย ใต้ค่าใช้จ่าย) — badge สถานะมีสี + add/edit/delete (gate ด้วย can_manage_sales)
- admin: register `Sale` + `SaleInline` ใน CarAdmin

**migration**: `0006_..._sale` · ทดสอบ sync stage (booking→reserve, sold→sold+price) ผ่านแล้ว

**ยังเหลือจาก legacy ที่ยังไม่ทำ** (เรียงคุณค่า): พิมพ์ใบ สคบ./สเปกรถ,
ข้อมูลเจ้าของ/ผู้ขายเข้า, เอกสารหลายไฟล์ (CarDocument), อุปกรณ์เสริม ~30 รายการ (Equipment master)

---

## 16. สิ่งที่ทำแล้ว (เซสชันบัญชีระดับสูง — เฟส A)

อ้างอิง legacy แท็บการเงินต่อคัน (ภาษี/พ.ร.บ. · ค่าซ่อม · ค่าใช้จ่ายอื่น · รายรับอื่น · **บัญชีหนี้** · กล่อง "ราคา")
→ ทำเป็น **งบกำไรขาดทุนต่อคัน (P&L) ที่ครบทุกก้อน** ในของเรา (เดิม `profit_est` จับแค่ ทุน/แรกเข้า/ค่าทำ)

**โมเดลใหม่ 2 ตัว** (`models.py`, migration `0007_debt_ledgerentry`):
- **`LedgerEntry`** — รายรับ-รายจ่าย**เพิ่มเติม**ต่อคัน (แยกจาก `Cost` ที่เก็บเฉพาะค่าทำ/recon)
  · `kind`(expense/income) ตั้ง**อัตโนมัติ**จาก `category` ใน `save()` (กันกรอกผิดข้าง) · `category`: tax/act/commission/other_exp/sale_income/tax_refund (`LEDGER_*` ใน constants) · `receipt`(FileField แนบเอกสาร) · `created_by`
- **`Debt`** (บัญชีหนี้) — `topic`/`total`/`paid` → `outstanding`(@property = total−paid)

**`Car` property การเงินใหม่:** `ledger_income`, `ledger_expense`, `debt_outstanding`,
`cost_total`(=ทุน+แรกเข้า+ค่าทำ+รายจ่ายอื่น), **`profit_net`**(=ขาย+รายรับอื่น−cost_total) — `profit_est` เดิมคงไว้ (dashboard/serializer ยังใช้)

**CRUD** (`views.py`+`urls.py`+`forms.py`) — gate ด้วย `can_add_cost` (Exec/Purchasing), แสดงผล gate `can_view_finance`:
- `cars/<code>/ledger/new/` · `ledger/<pk>/edit|delete/` (form: `ledger_form.html`, multipart รับ receipt)
- `cars/<code>/debts/new/` · `debts/<pk>/edit|delete/` (form: `debt_form.html`)

**car_detail.html:** กล่อง "การเงิน" → **ตาราง P&L เต็ม** (`.pnl` CSS, แดงถ้ากำไรติดลบ/มีหนี้) ·
เพิ่ม section **"บัญชี รายรับ-รายจ่ายอื่น ๆ"** + **"บัญชีหนี้"** (คอลัมน์ซ้าย ใต้ค่าใช้จ่าย, receipt เปิด popup เดิม) ·
admin: register `LedgerEntry`/`Debt` + inline ใน CarAdmin

**ทดสอบผ่าน:** logic P&L (kind auto, cost_total, profit_net, outstanding) + render car_detail/ledger_form/debt_form = 200

**หน้า `/accounting/` (เฟส C — บัญชีระดับสูงตัวจริง)** — `accounting_overview` view + `accounting.html`
- gate `can_view_finance` (Exec/Purchasing เท่านั้น · ทดสอบ matrix: admin/purchase=200, admin1/sale/chang/vendor=403)
- KPI 4 ใบ: **เงินจมในสต็อก** (Σ cost_total ของรถยังไม่ขาย), **กำไรคาด** (Σ profit_net รถ active), **กำไรจริง** (Σ profit_net รถ sold), **หนี้คงค้างรวม**
- ตาราง **แยกตามสาขา** (CB/SP) + แถวรวมบริษัท: สต็อก/เงินจม/กำไรคาด/ขายแล้ว/กำไรจริง/T2L เฉลี่ย/หนี้ค้าง
- ตาราง **รถที่มีหนี้คงค้าง** (เรียงมาก→น้อย, ลิงก์ไป car_detail)
- คำนวณด้วย `prefetch_related("ledger","debts")` แล้ว loop Python (3 queries รวม — ไม่ N+1)
- เมนู sidebar "บัญชีระดับสูง" (icon wallet, gate `can_view_finance`) + ยกเว้น back-btn ใน base.html

**car_detail แท็บ 4 กลุ่ม (เสร็จ)** — รีแฟกเตอร์จากหน้าเลื่อนยาว 2 คอลัมน์ → **ส่วนหัวเห็นตลอด** (รูปปก+code+สเตป+flag+**กำไรสุทธิ/หนี้ค้าง** หรือราคาขายถ้าไม่ใช่ finance) + แท็บ in-page (JS `showTab`, จำใน `#hash`, ไม่โหลดหน้าใหม่):
- **ข้อมูลรถ** (default): แกลเลอรี+รายละเอียด+เปลี่ยนสเตจ / QR+อุปกรณ์+เอกสาร · **การเงิน** (gate `can_view_finance`, ซ่อนทั้งแท็บถ้าไม่มีสิทธิ์): P&L + ค่าทำ + บัญชี + หนี้ · **การขาย**: Sale · **ประวัติ**: ScanLog
- ใช้ `.tabs/.tab/.cnt` กลางจาก base + `.tabpane`(display toggle) · ทดสอบ render: admin เห็น 4 แท็บ, sale1 ไม่เห็นแท็บ/เนื้อหาการเงิน = ผ่าน

**ยังเหลือ:** กราฟกำไร/T2L รายเดือน · กรองช่วงเวลาในหน้า accounting · พิมพ์ใบ สคบ./สเปกรถ (legacy)

---

## 17. สิ่งที่ทำแล้ว (เซสชันตั้งค่าหลังบ้าน — Settings hub + master-data)

อ้างอิง legacy หน้า "ตั้งค่า" (การ์ดไอคอน: สาขา/ร้านซ่อม/ไฟแนนซ์/ประกัน/ของแถม/อะไหล่ ฯลฯ)
→ ทำ **Settings hub + ระบบ master-data ที่ reuse ได้** (ทำตัวอย่าง 2 ตัว, ที่เหลือเป็นการ์ด "เร็วๆ นี้")

**สิทธิ์ใหม่:** `can_manage_settings` (**Exec/Admin**) — roles.py + context_processors · gate ทุก view ตั้งค่า

**โมเดล (migration `0008`):** `MasterBase`(abstract: name/phone/note/active/created_at) →
`FinanceCompany`, `InsuranceCompany` · เพิ่ม master ตัวใหม่ = subclass `MasterBase` + 1 บรรทัดใน `MASTER_REGISTRY`

**ระบบ generic CRUD** (`views.py`) — `MASTER_REGISTRY` (slug→model/label/icon) + `modelform_factory(fields=MASTER_FIELDS)`:
- `settings_hub` (`/settings/`) — การ์ดไอคอนจาก `SETTINGS_CARDS` (ready=True ลิงก์ได้, False = "เร็วๆ นี้")
- `master_list/create/edit/delete` (`/settings/<slug>/...`) ใช้ view ชุดเดียวคุมทุก master · slug มั่ว→404

**templates:** `settings_hub.html`(grid `.set-card`), `master_list.html`(ตาราง+active badge), `master_form.html`
**sidebar:** เมนู "ตั้งค่า" (icon settings, gate `can_manage_settings`) ในกลุ่ม "จัดการ" · ยกเว้น back-btn (settings_hub)
**admin:** register `FinanceCompany`/`InsuranceCompany`

**ทดสอบผ่าน:** hub access (Exec/Admin=200, Purchasing/Sales/Vendor=403) + CRUD รอบเต็ม (create/edit/toggle active/delete) + slug→404

**ขยายต่อ (เพิ่มการ์ดให้ ready):** ร้านซ่อม/อู่ (เชื่อม vendor ใน Cost), รายการของแถม, อะไหล่, ข้อมูลเกี่ยวกับรถ (brand/model master) — ทำได้เลยด้วย pattern เดิม · สาขา/สถานะรถ = ย้ายจาก hardcode (constants) ต้องระวัง gen Car Code

---

## 18. สิ่งที่ทำแล้ว (เซสชันลูกค้า — Customer module)

อ้างอิงเมนู exec legacy (หน้าแรก/ข้อมูลรถ/ส่งซ่อม/คลังอะไหล่/**ลูกค้า**/จัดการ/รายงาน/ตั้งค่า) — ของเรามี 4/8, ทำหมวด **ลูกค้า** เพิ่ม
> ขาดอยู่: คลังอะไหล่ (Parts), งานส่งซ่อม (Sublet), รายงานเพิ่ม (กราฟ/รายเดือน)

**โมเดล (migration `0009` schema + `0010` backfill):** `Customer`(name/phone/address/note) + `Sale.customer` FK (SET_NULL, nullable)
- **`0010_backfill_customers`** — RunPython สร้าง Customer จาก Sale เดิม (dedup ชื่อ+เบอร์) แล้วผูก `Sale.customer` (reverse = noop)

**ผูกอัตโนมัติ ไม่แตะ UX ฟอร์ม:** `_link_customer(sale)` ใน views — `get_or_create(name, phone)` แล้ว set `sale.customer`
· เรียกใน `sale_create`/`sale_edit` หลัง save · ชื่อ+เบอร์ซ้ำ → ผูกคนเดิม ไม่สร้าง dup (ทดสอบแล้ว)

**สิทธิ์:** ใช้ `can_manage_sales` (**Exec/Purchasing/Sales**) — Admin/Tech/Vendor เข้าไม่ได้ (403)

**หน้า/route:** `/customers/`(list+ค้นหา client), `/customers/<pk>/`(detail+ประวัติจอง/ซื้อ), `new/edit/delete`
- `customer_list.html`(ตาราง+จำนวนครั้งจอง/ซื้อ), `customer_detail.html`(ข้อมูล+ตารางรถที่ทำรายการ, ราคาเห็นเฉพาะ finance, ลบแบบ confirm inline), `customer_form.html`
- delete = SET_NULL → ใบขายเดิมไม่หาย · sidebar เมนู "ลูกค้า" (icon users-round, gate can_manage_sales) · ยกเว้น back-btn (customer_list) · admin register

**ทดสอบผ่าน:** backfill รัน · access matrix (Exec/Purchasing/Sales=200, Admin/Tech=403) · CRUD · **auto-link ไม่สร้าง dup**

---

## 19. สิ่งที่ทำแล้ว (เซสชันคลังอะไหล่ — Parts inventory)

หมวด exec legacy "คลังอะไหล่" → ระบบสต็อกอะไหล่ + รับเข้า/เบิก (เหลือ exec gap: งานส่งซ่อม/sublet)

**โมเดล (migration `0011`):**
- **`Part`** — code/name/category/unit/cost_price/**stock(คำนวณ)**/reorder_level/active · @property `low_stock`(stock≤reorder>0), `stock_value`(stock×cost)
- **`StockMovement`** — kind(in/out)/qty/**car**(เบิกผูกรถ, SET_NULL)/note/created_by · `save/delete` → `_recalc_stock` (Σ in − Σ out ด้วย conditional aggregate) **เหมือน Cost→cost_recon**

**สิทธิ์:** `can_manage_parts` (**Exec/Purchasing/Admin**) — roles.py + context_processors

**หน้า/route:** `/parts/`(list+KPI สต็อกต่ำ/มูลค่ารวม+ค้นหา client), `/parts/<pk>/`(detail+ประวัติเคลื่อนไหว+ปุ่มรับเข้า/เบิก), `new/edit/delete`, `/parts/<pk>/move/<in|out>/`(stock_move)
- เบิก (out): เลือกรถ + **เบิกเกินคงเหลือไม่ได้** (form error) · รับเข้า (in): ไม่ผูกรถ · kind อื่น→404
- templates: `parts_list/part_detail/part_form/stock_move_form` · sidebar "คลังอะไหล่" (icon package, gate can_manage_parts) · การ์ด Settings "คลังอะไหล่" ลิงก์มา part_list · admin: Part+inline movement, StockMovement · ยกเว้น back-btn (part_list)

**ทดสอบผ่าน:** access (Exec/Purchasing/Admin=200, Sales/Tech=403) · stock recompute (รับเข้า/เบิก/ลบ movement) · เบิกเกิน→บล็อก · เตือนสต็อกต่ำ · comma ในราคา

**รูปอะไหล่ (หลายรูป/ชิ้น) — เพิ่มภายหลัง:** model `PartPhoto`(part FK related_name=`photos`, image `parts/Y/m/`) + `Part.cover`(รูปแรก) · migration `0013`
- part_form: `enctype=multipart`, อัปโหลดหลายรูป (preview JS `ppPreview`) + ลบรูปเดิม (checkbox `delete_photos`) · helper `_save_part_photos` (mirror `_save_photos` ของรถ) · part_create/edit รับ `request.FILES`
- part_detail: แกลเลอรี `.pgal` (คลิกเปิดแท็บใหม่) · parts_list: รูปปกหน้าคอลัมน์ชื่อ (fallback icon package) · admin: `PartPhotoInline`
- ทดสอบ: สร้าง+2รูป/cover, ลบ1+เพิ่ม1 ผ่าน edit ถูกต้อง

**หมวดหมู่ (dropdown) + ตัวกรอง — เพิ่มภายหลัง (migration `0014`):**
- `PartCategory`(name/active) master · `Part.category` **CharField → FK** (SET_NULL) · เพิ่ม `Part.branch`(choices BRANCH)
- ฟอร์มอะไหล่: หมวด = **dropdown** (เฉพาะ active) + ปุ่ม **"เพิ่มหมวดหมู่"** (ลิงก์ `part_cat_manage?next=<ฟอร์มเดิม>`) + ช่องสาขา
- จัดการหมวด `/parts/categories/` (`part_cat_manage`: เพิ่ม+ลบ, รองรับ `?next=` เด้งกลับ) + `part_cat_delete` · gate **`can_manage_parts`** (ไม่ใช่ settings — ให้จัดซื้อเพิ่มได้)
- parts_list: **ฟิลเตอร์ สาขา + หมวดหมู่** (server GET, dropdown auto-submit) + คอลัมน์สาขา/หมวด + ปุ่ม "หมวดหมู่" · admin: PartCategory
- ทดสอบ: add+next, ฟิลเตอร์ branch×category ทุกคอมบิเนชัน, dropdown+ปุ่มในฟอร์ม = ผ่าน

**ขยายคลังต่อ:** auto-สร้าง Cost ของรถตอนเบิก (qty×cost_price) · หมวดอะไหล่เป็น master

---

## 20. สิ่งที่ทำแล้ว (เซสชันงานส่งซ่อม — Sublet) → เมนู exec ครบ

หมวด exec legacy "ข้อมูลการส่งซ่อม" → ติดตามงานส่งอู่นอก/ร้านสี + วันครบกำหนด + ค่าซ่อมเข้า P&L

**โมเดล (migration `0012`):** `SubletJob` — car/shop/job_type(`SUBLET_TYPE`)/detail/status(`SUBLET_STATUSES` มีสี)/cost/
sent_date/due_date/returned_date/**cost_record**(OneToOne→Cost)/created_by
- @property `status_name/status_color/overdue`(due_date < วันนี้ และยังไม่ปิดงาน)
- constants: `SUBLET_TYPE_CHOICES`, `SUBLET_STATUSES`, `SUBLET_STATUS_NAME/COLOR`, `SUBLET_CLOSED_STATUSES`

**ค่าซ่อมไหลเข้า Cost อัตโนมัติ (idempotent):** `_sync_sublet_cost(job)` ใน views — เรียกหลัง save (create/edit)
- `status=done` + `cost>0` → สร้าง/อัปเดต `Cost(type=sublet)` ผูกผ่าน `cost_record` (Cost.save recalc `cost_recon`)
- ไม่ done/ไม่มีค่า → ลบ Cost ที่ผูก (กันค้าง/ซ้ำ) · delete job → ลบ Cost ด้วย
- **ทดสอบครบ:** done→recon +5000, revert→recon กลับเดิม, delete→กลับเดิม (ไม่มี leftover)

**สิทธิ์:** `can_manage_sublet` (**Exec/Purchasing/Admin**) — roles.py + context_processors

**หน้า/route:** `/sublet/`(list+KPI กำลังทำ/เกินกำหนด+ฟิลเตอร์สถานะ+ไฮไลต์แดงเกินกำหนด), `new/edit/delete`
· `sublet_create?car=<code>` pre-fill รถ · templates `sublet_list/sublet_form`
· **car_detail แท็บการเงิน**: section "งานส่งซ่อมอู่นอก" (รายการ+ปุ่มส่งซ่อม) · sidebar "งานส่งซ่อม" (icon wrench, gate can_manage_sublet) · back-btn ยกเว้น · admin register

**✅ เมนู exec legacy ครบแล้ว:** หน้าแรก · ข้อมูลรถ · งานส่งซ่อม · คลังอะไหล่ · ลูกค้า · จัดการ(users) · รายงาน(`/accounting/`) · ตั้งค่า

**Dashboard กราฟโดนัท (SVG ล้วน ไม่พึ่ง library):** 2 วง — *(เปลี่ยนใน §21: ตอนนี้เป็น **ตามประเภทรถ** + **ตามสเตป**)* เดิม: ตามสเตป + ตามสถานะ
- helper `_donut(items)` ใน views (items=`[(label,count,color)]`) → segment ด้วย `stroke-dasharray`/`stroke-dashoffset` สะสม · `DONUT_R=70`, `DONUT_CIRC=2πr` · ข้าม count=0
- SVG หมุน -90° (เริ่มบนสุด), เลขรวมกลางวง (`.donut-mid`), legend สี+ชื่อ+count+% , `<title>` tooltip · ทดสอบ: segment รวม=เส้นรอบวง, %, offset ถูก, render 200
- ดู `dashboard.html` (`.charts/.donut-card/.donut-wrap/.legend`) · ขยายต่อได้: โดนัทตามสาขา/กราฟกำไรรายเดือนในหน้า accounting

**รองรับมือถือ (responsive, ใน `base.html`):** breakpoint `≤860px`
- **sidebar → drawer** เลื่อนจากซ้าย (ปุ่มแฮมเบอร์เกอร์ `.menu-btn` ใน topbar + `.nav-backdrop` + JS `openNav/closeNav`, ปิดด้วย Esc/แตะพื้นหลัง) · ปิดโหมดย่อ (collapsed) บนมือถือ
- เลย์เอาต์ stack: `.content .grid{grid-template-columns:1fr !important}` (ทับ inline style ทุกหน้า) · ฟอร์ม `.grid2`→1 คอลัมน์ (≤680) · KPI 2→1 คอลัมน์ (≤480)
- ตารางเลื่อนแนวนอน: `.card{overflow-x:auto}` + `.card table{min-width:540px}` · topbar/content กระชับ, ซ่อนปุ่ม back/search/bell บนมือถือ
- ทดสอบ render ทุกหน้า 200 + element มือถือครบ · เทสต์จริงบนมือถือ: `.\run-mobile.ps1` (§ดู run-mobile.ps1)
- **ยังไม่ทำ:** PWA (manifest + service worker + icons) — ทำให้ติดตั้งลงหน้าจอ/ออฟไลน์ได้
**เหลือเสริม (optional):** รายงานกราฟ/รายเดือน · master ร้านซ่อม (ผูก SubletJob.shop) · auto-cost ตอนเบิกอะไหล่ · พิมพ์ใบ สคบ.

---

## 21. สิ่งที่ทำแล้ว (เซสชัน UX overhaul มือถือ + บันทึกงานสแกน + อุปกรณ์)

ปรับ UX เน้นมือถือ/พรีเมียม หลายหน้า + เพิ่มบันทึกงานตอนสแกน + เช็กลิสต์อุปกรณ์ครบ

**หน้าสแกน `/scan/<code>/` ยกเครื่อง (`scan.html` + view `scan_submit`)** — เดิมแค่ปุ่มสเตป
- โชว์รายละเอียดรถคร่าวๆ (รูปปก `object-fit:contain` 128×96 + รหัส/รุ่น/ทะเบียน/สี + สเตปปัจจุบัน)
- ฟอร์ม 3 ขั้น: **(1) เลือกสเตป = dropdown** (เฉพาะสเตปของบทบาท) · **(2) โน้ต "ทำอะไรไปบ้าง"** · **(3) แนบรูป/วิดีโอ** หลายไฟล์ (เลือกจากคลังหรือถ่ายได้ — **ห้ามใส่ `capture`** ไม่งั้นมือถือเด้งกล้องอย่างเดียว) มี preview ก่อนส่ง
- POST multipart → `scan_submit` (login_required, เช็ค `can_set_stage` เดิม) → `change_stage`+โน้ต+`ScanMedia` → redirect `?done=<stage>` โชว์แบนเนอร์สำเร็จ · **API JSON `api_car_scan` เดิมยังอยู่** (LINE ใช้)
- ประวัติการทำงาน: โน้ต + แกลเลอรีรูป/วิดีโอ (วิดีโอมีปุ่ม play, แตะเปิดเต็ม)
- **โมเดล (migration `0015`):** `ScanMedia`(log FK related_name=`media`, file FileField, `kind` image/video เดาจากนามสกุลใน `save()`, `is_video`) · `ScanLog.note` **CharField→TextField** · admin `ScanMediaInline`

**หน้า "งานของฉัน" `/my-jobs/` (`my_jobs.html`)** — เดิมตารางล้นจอ
- **การ์ดงานแบบแตะได้** (กริด auto-fill, มือถือ 1 คอลัมน์): สเตป pill + ป้ายวันค้างสีตาม flag + รูปปก + รหัส/ชื่อ/ทะเบียน + ปุ่มเปิดงาน
- **ปุ่มสแกนลอย (FAB)** มุมขวาล่าง → เปิดกล้องเป็น modal (`html5-qrcode`)
- แถบ "สเตปที่คุณดูแล" = **dropdown ตัวกรอง** (view รับ `?stage=`, ค่ามั่ว→ตกเป็นทุกสเตป)

**หน้า "รถทั้งหมด" `/cars/` (`car_list.html`)** — ลดความรก
- ตัวกรอง 3 ตัว + เรียงลำดับ → **ยุบเข้าปุ่ม "ตัวกรอง"** (พับได้, มีตัวกรองใช้อยู่→กางอัตโนมัติ + ป้ายจำนวน `n_filter` จาก view + ลิงก์ "ล้างตัวกรอง")
- แท็บสถานะ → ชิปเลื่อนแถวเดียว · การ์ดลดป้ายซ้ำ (รวมวันค้างเข้าป้ายสถานะ) · มือถือปุ่มไอคอนล้วน · **เอาปุ่มสแกนออก** · กำไร gate `can_view_finance`
- เพิ่ม sort **`stuck`** ("ค้างสเตปนานสุด" = order by `stage_since`)

**หน้า car_detail ส่วนหัวใหม่ (`car_detail.html`)** — เอาแถบหัว (det-head) ออกทั้งแถบ
- รหัสเห็นบน topbar อยู่แล้ว · **ปุ่มแก้ไขย้ายไปขวาสุดแถวแท็บ** (`.tabbar`) · **เอาปุ่มสแกนออก**
- ชื่อรถ + **ราคาขาย** (ป้าย+ตัวเลข ฿) ย้ายไปเป็นหัวการ์ด **ใต้รูป** (`.dh-title` flex)
- รายละเอียดรถ → **definition-list พรีเมียม** (`.spec`: ป้ายซ้าย/ค่าขวา+เส้นคั่น, เดสก์ท็อป 2 คอลัมน์ มือถือ 1) · แทน "OK" ด้วยป้ายสถานะคำไทย (`.st-pill`)

**อุปกรณ์/ออปชั่นรถ ครบตาม legacy (migration `0016`)**
- `EQUIPMENT_CHOICES` 32 รายการ (constants) · `Car.equipment` = **JSONField(default=list)** (ไม่เพิ่มคอลัมน์) · property `equipment_display`(→[(name,has)…]) / `equipment_count`
- `CarForm`: field `equipment` = `MultipleChoiceField(CheckboxSelectMultiple)` (ไม่อยู่ใน Meta.fields) + `__init__` ตั้ง initial จาก instance + override `save()` เขียนกลับ · `car_form.html` section "ออปชั่น/อุปกรณ์ในรถ" (`.opt-grid` 3 คอลัมน์)
- `car_detail.html`: เช็กลิสต์ **check เขียว / x เทา** (`.opt-list`) + ตัวนับ (n/32) · 4 อุปกรณ์รับมอบเดิม (กุญแจ/ยาง/คู่มือ/แม่แรง) ยังอยู่แยก
- > 4 ฟิลด์ `equip_*` (bool) = อุปกรณ์รับมอบ · `equipment` (JSON) = ออปชั่น/ฟีเจอร์ในรถ — คนละชุดกัน

**Dashboard ปรับ (`dashboard.html` + view)**
- เพิ่ม section **"รถต้องรีบจัดการ"** ใต้ KPI — การ์ดรถ flag แดง/เหลือง เรียงค้างนานสุด (สูงสุด 8, `urgent` ใน view: red ก่อน amber, `-days_in_stage`) + ลิงก์ "ดูรถทั้งหมด" (`?sort=stuck`) + empty state เขียว
- **โดนัทเปลี่ยน:** วง1 = **ตามประเภทรถ** (`donut_category` จาก `category`) · วง2 = **ตามสเตป** (เดิม) · เอาโดนัทสถานะออก
- > **เก็บสเตปงาน 10 ขั้นไว้** — ตัดสินใจไม่ยุบเหลือ 5 สถานะธุรกิจ (เสีย T2L แยกขั้น/scan handoff/kanban); ถ้าจะทำ "สถานะธุรกิจ" ให้ทำเป็น rollup property ไม่แตะ stage จริง

**base.html:** เพิ่ม `.content{overflow-x:hidden}` ใน media ≤860px (กันทุกหน้าล้นแนวนอน, ตารางยังเลื่อนในการ์ดได้, drawer ไม่กระทบเพราะอยู่นอก content)

**ทดสอบผ่าน:** scan submit (สเตป+โน้ต+รูป/วิดีโอ, kind auto) · my_jobs ฟิลเตอร์/FAB · car_list ตัวกรองพับ+นับ · car_detail หัวใหม่+spec+st-pill · equipment form save/initial/render (32 choices) · dashboard urgent (backdrop intake→red) + 2 โดนัท · ทุกบทบาท 200/403 ถูก
> ทดสอบโดย backdate/แก้ข้อมูลชั่วคราวแล้ว**คืนค่าเดิมเสมอ** (CB-0004 อยู่ reserve = flag ok เสมอ by design)

**ยังเหลือ/แนะนำต่อ:** Dashboard เพิ่ม การเงินย่อ/แจ้งเตือนข้ามโมดูล/ความเคลื่อนไหวล่าสุด (เคยเสนอ §ถาม) · กรอกประเภทรถให้ครบเพื่อโดนัทแยกสี · PWA

---

## 22. สิ่งที่ทำแล้ว (เซสชันยกเครื่อง UI พรีเมียม + ตั้งค่าเว็บ + ปริ้นเอกสาร + Dashboard ผู้บริหาร)

รวมงานหลายเซสชันต่อจาก §21: ปรับลุคพรีเมียม (ขาว-ครีม-ม่วง), popup ทุกฟอร์ม, ตั้งค่าเว็บไม่ต้องแก้โค้ด, ปริ้น QR หลายคัน, skeleton loading, Dashboard ผู้บริหารชั้นการเงิน

**ธีม/ลุคพรีเมียม (base.html)**
- พาเลตใหม่ โทนเทานิวทรัล + ม่วง `#6c4cf1` (เลิกฟ้า) · พื้นครีม `#FAF9F6` หน้า login
- **ธีมเริ่มต้น = light** (ใช้ค่าที่ผู้ใช้เคยตั้งจาก localStorage ถ้ามี) · ตั้งก่อนวาดหน้า กันจอกระพริบ
- **topbar + sidebar = liquid glass** (`backdrop-filter:blur+saturate`, ตัวแปร `--glass`/`--glass-line`) + เงาทิศทางทอดลงเนื้อหา (sidebar→ขวา, topbar→ลง)
- รูปทุกหน้า: พื้นหลังขาว ไม่มีขอบ (`.thumb`/`.panel` ฯลฯ object-fit ตามบริบท)

**มือถือ full-bleed (≤860px)**
- การ์ด/ลิสต์ดันออกเต็มกว้างจอ (`width:100vw;margin-left:50%;transform:translateX(-50%)`) + **มุมตรง** (border-radius:0) · เนื้อห้ามีระยะขอบให้ตัวหนังสือไม่ติดขอบ
- `.content{overflow-x:hidden}` กันล้นแนวนอน · sidebar→drawer, topbar/การ์ดมุมตรง

**Popup component กลาง (`.pmodal` ใน base.html)** — CSS + JS `openModal/closeModal` + ปิดด้วย Esc/แตะพื้นหลัง
- แปลงฟอร์ม **เพิ่ม/แก้ไขเป็น popup**: ผู้ใช้ (avatar + สไลด์เปิดใช้งาน + confirm 2 ชั้น), สาขา, master-data (finance/insurance/repairshop/carbrand/giveaway), ลูกค้า, งานส่งซ่อม
- **ปุ่มฟอร์มมาตรฐานทั้งเว็บ**: ชิดขวา เรียงจากขวา = บันทึก แล้วยกเลิก, ไม่มีไอคอน (`.form-actions` row-reverse + ซ่อน icon save)

**ตั้งค่าเว็บไม่ต้องแก้โค้ด (`SiteSetting` singleton)** — migration ใหม่
- model `SiteSetting` (pk=1 เสมอ, `load()` classmethod): ชื่อเว็บ/tagline/โลโก้/ชื่อบริษัท/ที่อยู่/โทร/อีเมล/เลขภาษี/ท้ายเอกสาร
- context_processor `site` → ใช้ทุก template (โลโก้ sidebar + login ดึงจาก `site.logo`)
- หน้า `/settings/site/` (`site_settings` view, gate `can_manage_settings`) — อัปโหลดโลโก้ + ดูตัวอย่าง · `SiteSettingForm`
- **Settings hub จัดหมวด** (`SETTINGS_GROUPS` 3 กลุ่ม): ผู้ใช้&องค์กร / คู่ค้า / ข้อมูลรถ&สต็อก

**ปริ้น QR หลายคัน (`/cars/qr-print/`)** — `qr_print` view (ฟิลเตอร์ branch/stage/category) + เลือกทั้งหมด/รายคัน
- "พิมพ์ QR ที่เลือก" → **popup** (`.qm-modal`) เลือกเลย์เอาต์/กระดาษ: 1·2·4·6·9·12 ดวง/หน้า A4 (CSS var `--qcols`/`--qcell` + `@media print`)
- ปุ่มย้อนกลับชี้ไปหน้ารถทั้งหมด

**Skeleton loading ตอนเปลี่ยนหน้า (base.html)** — แทนหน้าขาว/spinner
- `.pg-skel` วางทับพื้นที่ `.content` (sidebar/topbar ยังอยู่) + shimmer วิ่ง (`@keyframes skSh`) · โครง = toolbar + การ์ดกริด 6 ใบ
- JS ดักคลิกลิงก์ภายใน + submit ฟอร์ม → โชว์ skeleton · ข้าม: แท็บใหม่/ดาวน์โหลด/`#`/`mailto:`/`tel:`/ลิงก์นอก/`data-no-skel`/confirm-cancel (`defaultPrevented`) · ซ่อนเมื่อ `pageshow` (รวม bfcache)

**Dashboard ผู้บริหาร — ชั้น KPI การเงิน (เห็นเฉพาะ `is_exec` ผู้บริหารเท่านั้น)**
- **แถบสรุประบบ** บนสุด (ทุกบทบาท): รถในระบบ N คัน · M สาขา (`branch_count` จาก `branch_pairs(active_only=True)`)
- **KPI การเงิน 5 ใบ** (`fin` ใน view, คำนวณ P&L ชุดเดียวกับ `/accounting/` ด้วย `prefetch_related("ledger","debts")`):
  เงินจมในสต็อก (Σ cost_total รถยังไม่ขาย) · กำไรคาดทั้งสต็อก (Σ profit รถ active) · **ขายเดือนนี้** (จำนวนคัน+มูลค่า จาก Sale สถานะ sold ที่ updated เดือนปัจจุบัน) · **กำไรจริงเดือนนี้** (Σ กำไรต่อคันของรถที่ขายเดือนนี้ — `profit_by_car` map) · หนี้คงค้างรวม + ลิงก์ไป accounting
- ไอคอนการ์ดกำไรจริงใช้สัญลักษณ์ **฿** (Lucide ไม่มีไอคอนบาท) · ติดลบ = แดง · responsive 5→3→2→1
- > สิทธิ์การเงินบน Dashboard ใช้ `is_exec` (ผู้บริหารเท่านั้น) **เข้มกว่า** `can_view_finance` (Exec+Purchasing) ในหน้ารายละเอียดรถ — ตั้งใจให้ภาพรวมเงินทั้งบริษัทจำกัดที่ผู้บริหาร

**ทดสอบผ่าน:** render ทุกหน้า 200 · KPI การเงิน admin=เห็น / purchase1,sale1=ไม่เห็น · แถบสาขาเห็นทุกบทบาท · popup/ปริ้น QR/skeleton render ปกติ

**ยังเหลือ/แนะนำต่อ (Dashboard ผู้บริหาร):**
- **ชั้น 2** การ์ดปฏิบัติการ: T2L เฉลี่ยเทียบเป้า · รถขึ้นโชว์ยังไม่ขาย · งานส่งซ่อมเกินกำหนด · อะไหล่สต็อกต่ำ
- **ชั้น 3** กราฟยอดขาย/กำไรรายเดือน 6 เดือน
- **ชั้น 4** ความเคลื่อนไหวล่าสุด (ScanLog/Sale)
- อื่นๆ: พิมพ์ใบ สคบ./ใบสเปกรถ (ดึง SiteSetting หัวเอกสาร) · LINE Login · PWA

---

## 23. สิ่งที่ทำแล้ว (เซสชันอนิเมชัน/ความสมูท + skeleton ตามหน้า + scan/kanban/accounting + GitHub)

ยกระดับ "ความรู้สึก" ทั้งเว็บ (entrance/count-up/lightbox) + เพิ่มฟีเจอร์ kanban/accounting + ขึ้น GitHub

**อนิเมชันตัวเลข count-up (reusable pattern)** — นับ 0→ค่าจริง easeOutCubic + คอมมาวิ่ง, ฿/หน่วยอยู่นอก span
- ใช้ที่: Dashboard KPI การเงิน 5 ใบ (`.fk-amt`) · เลขกลางโดนัท · หน้า accounting KPI 4 ใบ (`.acc-amt`)
- แพตเทิร์น: หุ้มเลขใน `<span class="x-amt" data-count="{{ ค่า|floatformat:0 }}">{{ ค่า|intcomma }}</span>` + JS `setTimeout` ทยอย + `toLocaleString('en-US')` · เคารพ `prefers-reduced-motion`

**Dashboard อนิเมชัน (dashboard.html)**
- โดนัท: **วาดกวาดเข้าตามเข็ม** (transition `stroke-dasharray` เริ่มที่ `.charts.pre` ยาว 0 → JS ถอด `.pre` หลัง ~320ms ให้ sync กับบล็อก) + วงเด้ง + legend ทยอย + เลขกลางนับ
- ทั้งหน้า: บล็อกไหลขึ้นทีละชั้น (`dashUp` stagger: แถบสรุป→KPI→โดนัท→รถต้องรีบจัดการ)
- ⚠️ **บั๊กที่แก้:** `.charts` เป็น full-bleed มือถือ (`transform:translateX(-50%)`) แต่ `dashUp` คุม transform ด้วย → ลบ translateX ทำกราฟหลุดขอบ · แก้ด้วย `@media ≤860px` ให้ `.charts` ใช้ `dashFade` (opacity-only)

**ระบบ entrance reveal กลาง (base.html) — ทุกหน้าอัตโนมัติ**
- `.content` ได้คลาส `auto-reveal` ผ่าน `{% block content_anim %}` (default เปิด) → JS ตั้ง `transition-delay` ต่อบล็อกลูกแล้วเติม `.revealed` ให้ทยอยจางขึ้น
- **กัน full-bleed:** มือถือ fade **opacity อย่างเดียว**, เลื่อน `translateY` เฉพาะ ≥861px (กัน transform ชน) + `<noscript>` fallback
- **opt-out** 5 หน้าที่มีอนิเมชันเฉพาะตัว: dashboard/car_list/car_detail/car_form/qr_print (ใส่ `{% block content_anim %}{% endblock %}`)

**ความสมูทเฉพาะหน้า**
- **car_list:** การ์ดทยอยไหลขึ้น (nth-child) · แผงตัวกรอง**สไลด์**เปิด/ปิด (max-height+opacity แทน display:none) · ค้นหา/แท็บกรองแบบ**จางเข้า-ออก** (`.filtering-out`)
- **car_detail:** แท็บจางลงมา + **เนื้อหาแต่ละแท็บ fade-in** ตอนสลับ (`paneIn`)
- **car_form:** การ์ด 6 ส่วนทยอยขึ้น (`cfUp`) + โฟกัสช่องกรอกนุ่ม (transition border/shadow)
- **qr_print:** การ์ดเด้งเข้า + เลือกการ์ดยกตัว/ติ๊กเด้ง + พื้นหลัง popup จางเข้า

**หน้าสแกน (scan.html / scan_submit)**
- บันทึกสำเร็จ → **redirect ไป `my_jobs`** + `messages.success` (toast) แทนค้างหน้าเดิม
- **กดดูรูป/วิดีโอในประวัติ = lightbox popup** (เดิมเปิดแท็บใหม่) — เปลี่ยน `<a target=_blank>` เป็น `<button onclick="openLightbox">` (กันชน skeleton), วิดีโอเล่นได้, ปิดด้วย ✕/พื้นหลัง/Esc, ปิดแล้วล้าง DOM หยุดวิดีโอ

**Skeleton loading: รูปแบบตามหน้าปลายทาง (base.html)** — เดิมกริดเดียวทุกหน้า ดูสับสน
- JS `variantFor(path)` เดารูปแบบจาก URL → เติม HTML โครงที่ตรง: **dashboard**(KPI+โดนัท) · **list**(แถวตาราง) · **grid**(การ์ด) · **detail**(2 คอลัมน์) · **form**(ช่องกรอก) · **kanban**(คอลัมน์)
- โครงใช้สี/เงา/มุมตามธีมการ์ดจริง · ดักทั้งคลิกลิงก์ + submit ฟอร์ม

**บอร์ดตามสเตป (kanban) — ผู้รับผิดชอบ**
- การ์ดรถโชว์ชิป **คนล่าสุดที่ทำงาน** (`worker_name` ล่าสุดจาก `ScanLog`) · view สร้าง map `code→worker` ด้วย query เดียว (ไม่ N+1) แล้ว set `c.handler`
- > ระบบยังไม่มีมอบหมายรถให้ "คน" รายตัว (สเตปผูก *บทบาท* ผ่าน `STAGE_ROLES`); "ผู้รับผิดชอบ" = คนที่สแกนเปลี่ยนสเตปล่าสุด (อาจเป็นคนสเตปก่อนหน้า) — เลือกไว้แบบนี้

**ภาพรวมการเงิน (accounting) — ยอดรายเดือน + ตัวกรอง**
- ตัวกรอง **สาขา + ปี** (GET, auto-submit) กรองทั้งหน้า
- ตาราง **ยอดรายเดือน** 12 เดือน (คันขาย/ยอดขาย/กำไรจริง + รวมทั้งปี) ของปีที่เลือก
- ⚠️ **บั๊กที่แก้ (สำคัญ):** เดิมยอดรายเดือน + Dashboard "ขายเดือนนี้/กำไรจริงเดือนนี้" อิง `Sale`(status=sold) — แต่ระบบขายผ่าน**สแกนเปลี่ยนสเตป sold ไม่มีใบขาย** → ได้ 0 · แก้เป็นอิง **รถ sold + วันที่จาก `ScanLog`(stage='sold')** (fallback log ล่าสุด) ตรงกับคอลัมน์ "ขายแล้ว" · รองรับทั้งขายแบบสแกนและใบขาย (Sale sync ก็เรียก change_stage สร้าง sold log)
- > **บทเรียน:** "วันที่ขาย" ของรถ = `ScanLog` ที่เปลี่ยนเป็นสเตป `sold` (ระบบไม่มีฟิลด์ sold_date) — ใช้ที่นี่เป็นมาตรฐาน

**ขึ้น GitHub** — `git init` + commit แรก + push ไป `github.com/Wattanakit27/oxletautocar` (branch main)
- `.gitignore` กัน `.env`/`db.sqlite3`/`venv/`/`media/` ครบ (เพิ่ม `cf.out`/`cf.err`) — ยืนยัน .env ไม่หลุด
- README เพิ่มวิธีรัน `run-mobile.ps1` (cloudflared tunnel ทดสอบมือถือ/กล้องสแกน) · FEATURES_100 มาร์ก ~45 ข้อเสร็จ
- รอบหน้าแก้โค้ด: `git add -A && git commit -m "..." && git push`

**ทดสอบผ่าน:** render ทุกหน้า 200 · count-up/skeleton variant/auto-reveal opt-in-out · scan redirect+lightbox · kanban handler · accounting filter+ยอดรายเดือน (มิ.ย.2026 = 2 คัน 1,298,990 กำไร 144,390 ตรง Dashboard) · ทุกบทบาท 200/403 ถูก
