"""
ค่าคงที่ของระบบ: ขั้นตอน 10 สเตป, สาขา, ชุดสเตปที่ต้องแจ้งเตือน LINE
"""

# ===== Stages (10 สเตป ตามลำดับ) =====
# (key, ชื่อไทย, ไอคอน)
# (key, ชื่อไทย, ชื่อไอคอน Lucide)
STAGES = [
    ("intake",  "รับเข้า",     "log-in"),
    ("inspect", "ตรวจสภาพ",    "search"),
    ("repair",  "ซ่อม",        "wrench"),
    ("paint",   "ทำสี",        "paintbrush"),
    ("detail",  "ดีเทล",       "sparkles"),
    ("qc",      "QC",          "clipboard-check"),
    ("photo",   "ถ่ายรูป",     "camera"),
    ("show",    "หน้าร้าน",    "store"),
    ("reserve", "จอง",         "handshake"),
    ("sold",    "ขายแล้ว",     "banknote"),
]

STAGE_KEYS = [s[0] for s in STAGES]
STAGE_CHOICES = [(s[0], f"{s[2]} {s[1]}") for s in STAGES]
STAGE_NAME = {s[0]: s[1] for s in STAGES}
STAGE_ICON = {s[0]: s[2] for s in STAGES}
STAGE_ORDER = {key: i for i, key in enumerate(STAGE_KEYS)}

# สเตปที่ต้อง push LINE เมื่อเปลี่ยนเข้า
STAGE_NOTIFY = {"intake", "repair", "qc", "show", "reserve", "sold"}

# สเตปที่ถือเป็น "ขึ้นหน้าร้าน" -> ใช้ตั้ง frontline_at (จุดจบ T2L)
FRONTLINE_STAGE = "show"

# ===== Branch =====
# prefix สำหรับ gen Car Code
BRANCH_CHOICES = [
    ("CB", "สาขาชลบุรี"),
    ("SP", "สาขาสมุทรปราการ"),
]
BRANCH_PREFIX = dict(BRANCH_CHOICES)
DEFAULT_BRANCH = "CB"

# ===== Status =====
STATUS_CHOICES = [
    ("active", "กำลังดำเนินการ"),
    ("sold", "ขายแล้ว"),
    ("hold", "พัก/ระงับ"),
]

# ===== แหล่งที่มาของรถ =====
SOURCE_CHOICES = [
    ("", "— ระบุแหล่งที่มา —"),
    ("tent", "เต็นท์รถ"),
    ("auction", "งานประมูล"),
    ("trade", "เทิร์น"),
    ("direct", "ขายตรง"),
]

# ===== ประเภทรถ (body type) =====
CATEGORY_CHOICES = [
    ("", "— ระบุประเภท —"),
    ("suv", "SUV"),
    ("mpv", "MPV"),
    ("wagon", "Wagon"),
    ("pickup", "รถกระบะ"),
    ("van", "รถตู้/VAN"),
    ("sedan2", "รถเก๋ง 2 ประตู"),
    ("sedan4", "รถเก๋ง 4 ประตู"),
    ("hatchback", "รถเก๋ง 5 ประตู"),
]

# ===== สเปกรถ (spec dropdowns) =====
# ระบบเกียร์
TRANSMISSION_CHOICES = [
    ("", "— เลือกระบบเกียร์ —"),
    ("manual", "เกียร์ธรรมดา"),
    ("auto", "เกียร์อัตโนมัติ"),
    ("cvt", "เกียร์อัตโนมัติ CVT"),
    ("dct", "เกียร์อัตโนมัติ Dual Clutch"),
    ("ev", "เกียร์ไฟฟ้า (EV)"),
]
# ระบบขับเคลื่อน
DRIVETRAIN_CHOICES = [
    ("", "— เลือกระบบขับเคลื่อน —"),
    ("fwd", "ขับเคลื่อนล้อหน้า (FWD)"),
    ("rwd", "ขับเคลื่อนล้อหลัง (RWD)"),
    ("awd", "ขับเคลื่อนทุกล้อ (AWD)"),
    ("4wd", "ขับเคลื่อน 4 ล้อ (4WD)"),
]
# ประเภทเครื่องยนต์ / เชื้อเพลิง
FUEL_CHOICES = [
    ("", "— เลือกประเภทเครื่องยนต์ —"),
    ("benzin", "เบนซิน"),
    ("diesel", "ดีเซล"),
    ("hybrid", "ไฮบริด"),
    ("ev", "ไฟฟ้า (EV)"),
    ("lpg", "เบนซิน + LPG"),
    ("ngv", "เบนซิน + NGV"),
]
# เบาะ
SEAT_CHOICES = [
    ("", "— เลือกชนิดเบาะ —"),
    ("fabric", "เบาะผ้า"),
    ("leather", "เบาะหนัง"),
    ("leather_real", "เบาะหนังแท้"),
    ("leather_pvc", "เบาะหนัง PVC"),
    ("half", "เบาะกึ่งหนังกึ่งผ้า"),
]
# ลักษณะ/รูปทรงตัวถัง
BODY_STYLE_CHOICES = [
    ("", "— เลือกลักษณะตัวถัง —"),
    ("sedan2", "เก๋ง 2 ประตู"),
    ("sedan4", "เก๋ง 4 ประตู"),
    ("hatchback", "Hatchback"),
    ("coupe", "Coupe"),
    ("suv", "SUV"),
    ("ppv", "PPV"),
    ("pickup_single", "กระบะตอนเดียว"),
    ("pickup_cab", "กระบะแคป"),
    ("pickup_4d", "กระบะ 4 ประตู"),
    ("mpv", "MPV"),
    ("van", "รถตู้/Van"),
]
# สถานะรอเล่ม
BOOK_STATUS_CHOICES = [
    ("", "— เลือกสถานะเล่ม —"),
    ("ready", "พร้อมเล่ม"),
    ("waiting", "รอเล่ม"),
    ("transferring", "ระหว่างโอน"),
    ("copy", "ใช้สำเนา"),
    ("finance", "ติดไฟแนนซ์"),
]

# ===== ออปชั่น/อุปกรณ์ในรถ (เช็กลิสต์) =====
EQUIPMENT_CHOICES = [
    ("bluetooth", "Bluetooth"),
    ("usb", "USB"),
    ("dvd", "DVD"),
    ("cd", "ซีดี"),
    ("radio_tape", "วิทยุ เทป"),
    ("navigator", "Navigator"),
    ("voice_control", "Voice Control"),
    ("cam_front", "กล้องหน้า"),
    ("cam_rear", "กล้องหลัง"),
    ("power_steering", "พวงมาลัยพาวเวอร์"),
    ("steering_electric", "พวงมาลัยไฟฟ้า"),
    ("steering_multifunction", "พวงมาลัยมัลติฟังชั่น"),
    ("paddle_shift", "พวงมาลัย Paddle Shift"),
    ("window_power", "กระจกไฟฟ้า"),
    ("window_manual", "กระจกมือหมุน"),
    ("mirror_fold_power", "กระจกพับไฟฟ้า"),
    ("side_mirror_power", "กระจกมองข้างปรับไฟฟ้า"),
    ("rear_sunshade_power", "ม่านหลังไฟฟ้า"),
    ("central_lock", "เซ็นทรัลล็อค"),
    ("key_remote", "กุญแจรีโมท"),
    ("seat_power", "เบาะปรับไฟฟ้า"),
    ("airbags", "ถุงลมนิรภัย / Airbags"),
    ("abs", "เบรก ABS"),
    ("alloy_wheel", "ล้อแม็ก"),
    ("steel_wheel", "ล้อกระทะ"),
    ("sunroof", "หลังคาซันรูพ"),
    ("convertible", "เปิดประทุน"),
    ("bodykit", "ชุดแต่งรอบคัน"),
    ("air", "แอร์"),
    ("air_digital", "แอร์ดิจิตอล"),
    ("air_purifier", "เครื่องฟอกอากาศ"),
    ("odo_digital", "ไมล์ดิจิตอล"),
]

# ===== Cost type =====
COST_TYPE_CHOICES = [
    ("part", "อะไหล่"),
    ("paint", "สี"),
    ("other", "อื่นๆ"),
    ("sublet", "อู่นอก"),
]

# ===== สถานะการจอง/ขาย (Sale) =====
# (key, ชื่อไทย, สี badge: ok/amber/red/blue/mut)
SALE_STATUSES = [
    ("booking",   "จอง",         "blue"),
    ("pending",   "รอทำสัญญา",   "amber"),
    ("approved",  "อนุมัติ",      "ok"),
    ("rejected",  "ไม่อนุมัติ",   "red"),
    ("sold",      "ขายแล้ว",      "ok"),
    ("cancelled", "ยกเลิก",       "mut"),
]
SALE_STATUS_CHOICES = [(k, n) for k, n, _ in SALE_STATUSES]
SALE_STATUS_NAME = {k: n for k, n, _ in SALE_STATUSES}
SALE_STATUS_COLOR = {k: c for k, n, c in SALE_STATUSES}

# สถานะการจองที่ทำให้รถอยู่สเตป "จอง" (reserve)
SALE_RESERVE_STATUSES = {"booking", "pending", "approved"}

# ===== บัญชี: รายรับ-รายจ่ายเพิ่มเติม (LedgerEntry) =====
# Cost (ค่าทำ/recon) ยังแยกต่างหาก — Ledger เก็บก้อนที่เหลือ (ภาษี/พ.ร.บ./คอม/รายรับอื่น)
LEDGER_KIND_CHOICES = [
    ("expense", "รายจ่าย"),
    ("income", "รายรับ"),
]
# (key, ชื่อไทย, kind เริ่มต้น) — เลือก kind อัตโนมัติตามหมวดในฟอร์ม
LEDGER_CATEGORIES = [
    ("tax",         "ภาษีรถยนต์",            "expense"),
    ("act",         "พ.ร.บ.",                "expense"),
    ("commission",  "ค่าคอมมิชชั่น",          "expense"),
    ("other_exp",   "ค่าใช้จ่ายอื่น ๆ",       "expense"),
    ("sale_income", "รายรับอื่น ๆ จากการขาย", "income"),
    ("tax_refund",  "เงินคืนภาษี/ไฟแนนซ์",    "income"),
]
LEDGER_CATEGORY_CHOICES = [(k, n) for k, n, _ in LEDGER_CATEGORIES]
LEDGER_CATEGORY_KIND = {k: kind for k, _, kind in LEDGER_CATEGORIES}


# ===== งานส่งซ่อมอู่นอก (Sublet) =====
# ประเภทงาน
SUBLET_TYPE_CHOICES = [
    ("repair", "ซ่อมทั่วไป"),
    ("paint",  "ทำสี"),
    ("body",   "เคาะพ่น/ตัวถัง"),
    ("electric", "ไฟฟ้า"),
    ("other",  "อื่น ๆ"),
]
# สถานะ (key, ชื่อไทย, สี badge)
SUBLET_STATUSES = [
    ("sent",        "ส่งซ่อม",      "blue"),
    ("in_progress", "กำลังซ่อม",    "amber"),
    ("done",        "รับกลับแล้ว",  "ok"),
    ("cancelled",   "ยกเลิก",       "mut"),
]
SUBLET_STATUS_CHOICES = [(k, n) for k, n, _ in SUBLET_STATUSES]
SUBLET_STATUS_NAME = {k: n for k, n, _ in SUBLET_STATUSES}
SUBLET_STATUS_COLOR = {k: c for k, n, c in SUBLET_STATUSES}
# สถานะที่ถือว่า "ปิดงานแล้ว" (ไม่ต้องเตือนเกินกำหนด)
SUBLET_CLOSED_STATUSES = {"done", "cancelled"}


# ===== T2L / flag thresholds (วัน) =====
T2L_TARGET_DAYS = 5          # KPI: T2L ≤ 5 วัน
STUCK_AMBER_DAYS = 2         # ค้างสเตป ≥ 2 วัน = เหลือง
STUCK_RED_DAYS = 3           # ค้างสเตป > 3 วัน = แดง
