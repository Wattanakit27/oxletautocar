"""
ระบบสิทธิ์ 6 บทบาท (1 user = 1 บทบาท ผ่าน Django Group)
  Executive   ผู้บริหาร  - ทำได้ทุกอย่าง (superuser นับเป็น Executive เสมอ)
  Purchasing  จัดซื้อ    - เพิ่ม/แก้รถ, ค่าใช้จ่าย, เลื่อนสเตจช่วงต้น (ไม่ต้องสแกน)
  Admin       แอดมิน     - แก้ข้อมูลรถ + จัดการบทบาท user (เพิ่มรถไม่ได้)
  Sales       เซลล์      - งานช่วงปลาย (QC/ถ่ายรูป/หน้าร้าน/จอง/ขาย) ผ่านการสแกน
  Technician  ช่าง       - งานซ่อม/ดีเทล ผ่านการสแกน
  Vendor      อู่นอก     - ทำสี/ซ่อม ผ่านการสแกน

แนวคิดสำคัญ: บทบาททำงาน (Sales/Technician/Vendor) เปลี่ยนสเตจได้ทาง "การสแกน" เท่านั้น
            ส่วน Executive/Purchasing เปลี่ยนผ่าน UI ได้โดยตรง (ไม่ต้องสแกน)
"""
from functools import wraps

from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied

# ===== คีย์บทบาท (ชื่อ Group) =====
EXEC = "Executive"
PURCHASING = "Purchasing"
ADMIN = "Admin"
SALES = "Sales"
TECH = "Technician"
VENDOR = "Vendor"

# (key, ชื่อไทย) เรียงตามลำดับสิทธิ์
ROLES = [
    (EXEC, "ผู้บริหาร"),
    (PURCHASING, "จัดซื้อ"),
    (ADMIN, "แอดมิน"),
    (SALES, "เซลล์"),
    (TECH, "ช่าง"),
    (VENDOR, "อู่นอก"),
]
ROLE_LABEL = dict(ROLES)

# สเตจ -> เซตบทบาทที่ "กดเปลี่ยนเข้าสเตจนั้น" ได้ (Executive ได้ทุกสเตจเสมอ)
STAGE_ROLES = {
    "intake":  {PURCHASING},
    "inspect": {PURCHASING},
    "repair":  {TECH, VENDOR},
    "paint":   {VENDOR},
    "detail":  {TECH},
    "qc":      {SALES},
    "photo":   {SALES},
    "show":    {SALES},
    "reserve": {SALES},
    "sold":    {SALES},
}

# บทบาทที่ต้อง "สแกนก่อน" ถึงจะเปลี่ยนสเตจได้ (เปลี่ยนตรงผ่าน UI ไม่ได้)
SCAN_ONLY_ROLES = {SALES, TECH, VENDOR}


def set_user_role(user, role_key):
    """ตั้งบทบาทให้ user (1 คน 1 บทบาท) — ล้างของเดิมแล้วใส่ group ใหม่"""
    from django.contrib.auth.models import Group
    user.groups.clear()
    if role_key:
        group, _ = Group.objects.get_or_create(name=role_key)
        user.groups.add(group)


def get_role(user):
    """คืนคีย์บทบาทของ user (superuser = Executive) หรือ None"""
    if not getattr(user, "is_authenticated", False):
        return None
    if user.is_superuser:
        return EXEC
    names = set(user.groups.values_list("name", flat=True))
    for key, _ in ROLES:
        if key in names:
            return key
    return None


def role_label(user):
    return ROLE_LABEL.get(get_role(user), "ไม่มีบทบาท")


# ===== ความสามารถ =====
def is_exec(user):           return get_role(user) == EXEC
def can_manage_users(user):  return get_role(user) in {EXEC, ADMIN}
def can_manage_settings(user): return get_role(user) in {EXEC, ADMIN}  # master-data หลังบ้าน (ไฟแนนซ์/ประกัน ฯลฯ)
def can_manage_parts(user):  return get_role(user) in {EXEC, PURCHASING, ADMIN}  # คลังอะไหล่ (รับเข้า/เบิก/แก้)
def can_manage_sublet(user): return get_role(user) in {EXEC, PURCHASING, ADMIN}  # งานส่งซ่อมอู่นอก
def can_add_car(user):       return get_role(user) in {EXEC, PURCHASING}
def can_edit_car(user):      return get_role(user) in {EXEC, PURCHASING, ADMIN}
def can_delete_car(user):    return get_role(user) == EXEC
def can_add_cost(user):      return get_role(user) in {EXEC, PURCHASING}
def can_manage_sales(user):  return get_role(user) in {EXEC, PURCHASING, SALES}  # จอง/ขาย (เซลล์จัดการได้)
def can_view_admin(user):    return get_role(user) in {EXEC, PURCHASING, ADMIN}  # งานหลังบ้าน (เปลี่ยนสเตจตรง ฯลฯ)
def can_view_cars(user):     return get_role(user) in {EXEC, PURCHASING, ADMIN, SALES, TECH}  # ดู Dashboard/รถทั้งหมด/รายละเอียด (อ่าน)
def can_view_finance(user):  return get_role(user) in {EXEC, PURCHASING}  # เห็นต้นทุน/กำไร/ค่าใช้จ่าย/QR/สแกน เต็มในหน้ารายละเอียด
def is_worker(user):         return get_role(user) in SCAN_ONLY_ROLES


def allowed_stages(user):
    """รายชื่อคีย์สเตจที่ user เปลี่ยนได้"""
    role = get_role(user)
    if role == EXEC:
        return list(STAGE_ROLES.keys())
    return [s for s, roles in STAGE_ROLES.items() if role in roles]


def can_set_stage(user, stage):
    return is_exec(user) or (get_role(user) in STAGE_ROLES.get(stage, set()))


def can_set_stage_direct(user, stage):
    """เปลี่ยนสเตจผ่าน UI โดยตรง (ไม่สแกน) — เฉพาะ Exec/Purchasing"""
    role = get_role(user)
    if role in SCAN_ONLY_ROLES:
        return False
    return can_set_stage(user, stage)


# ===== decorator =====
def role_required(check):
    """ครอบ view: ต้องล็อกอิน + ผ่าน check(user) ไม่งั้น 403"""
    def deco(view):
        @wraps(view)
        @login_required
        def _wrapped(request, *args, **kwargs):
            if not check(request.user):
                raise PermissionDenied("คุณไม่มีสิทธิ์เข้าถึงส่วนนี้")
            return view(request, *args, **kwargs)
        return _wrapped
    return deco