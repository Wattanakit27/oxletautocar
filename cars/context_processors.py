"""ส่งข้อมูลบทบาท/สิทธิ์เข้าทุก template (ใช้ซ่อน/แสดงเมนูและปุ่ม)"""
from . import roles
from .models import SiteSetting


def site(request):
    """ตั้งค่าเว็บ (โลโก้/ชื่อ/ข้อมูลบริษัท) — ใช้ได้ทุก template ผ่านตัวแปร `site`"""
    try:
        return {"site": SiteSetting.load()}
    except Exception:
        return {"site": None}


def perms(request):
    u = request.user
    return {
        "role": roles.get_role(u),
        "role_label": roles.role_label(u),
        "can_view_admin": roles.can_view_admin(u),
        "can_view_cars": roles.can_view_cars(u),
        "can_view_finance": roles.can_view_finance(u),
        "can_add_car": roles.can_add_car(u),
        "can_edit_car": roles.can_edit_car(u),
        "can_add_cost": roles.can_add_cost(u),
        "can_manage_sales": roles.can_manage_sales(u),
        "can_manage_users": roles.can_manage_users(u),
        "can_manage_settings": roles.can_manage_settings(u),
        "can_manage_parts": roles.can_manage_parts(u),
        "can_manage_sublet": roles.can_manage_sublet(u),
        "is_worker": roles.is_worker(u),
        "is_exec": roles.is_exec(u),
    }