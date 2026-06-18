"""
Views: หน้าเว็บ (server-rendered) + API (DRF function views)
"""
import io
import math

import qrcode
from django.contrib import messages
from django.contrib.auth import update_session_auth_hash
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.core.exceptions import PermissionDenied
from django.forms import modelform_factory
from django.http import Http404, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from rest_framework import status
from rest_framework.decorators import api_view
from rest_framework.response import Response

from . import constants as C
from . import roles
from .forms import (
    BranchForm, CarForm, CostForm, CustomerForm, DebtForm, LedgerEntryForm,
    PartCategoryForm, PartForm, PasswordForm, ProfileForm, SaleForm,
    SiteSettingForm, StockMovementForm, SubletJobForm, UserCreateForm, UserEditForm,
)
from .line import notify_stage_change
from .models import (
    Branch, Car, CarBrand, CarPhoto, Cost, Customer, Debt, FinanceCompany,
    Giveaway, InsuranceCompany, LedgerEntry, Part, PartCategory, PartPhoto,
    RepairShop, Sale, ScanLog, ScanMedia, SiteSetting, StockMovement, SubletJob,
    branch_pairs, get_profile,
)
from .roles import role_required
from .serializers import (
    CarCreateSerializer,
    CarDetailSerializer,
    CarSerializer,
    ScanInputSerializer,
)


def _actor(user):
    """ชื่อผู้ทำรายการ (สำหรับ ScanLog) จาก user ที่ล็อกอิน"""
    return user.first_name or user.username


# โดนัท: รัศมี/เส้นรอบวง + จานสีสำหรับ 10 สเตป
DONUT_R = 70
DONUT_CIRC = 2 * math.pi * DONUT_R
STAGE_PALETTE = [
    "#3b6fe0", "#7c5cfc", "#1f9d57", "#f0a020", "#e5544b",
    "#16a3b8", "#8a5a2b", "#d65db1", "#5b6577", "#9bbf30",
]


def _donut(items):
    """สร้าง segment ของโดนัท (SVG stroke-dasharray)
    items: list ของ (label, count, color) -> {segments, total}"""
    total = sum(c for _, c, _ in items)
    segs, cum = [], 0.0
    for label, count, color in items:
        if not count:
            continue
        frac = count / total
        length = frac * DONUT_CIRC
        segs.append({
            "label": label, "count": count, "pct": round(frac * 100),
            "color": color,
            "dash": f"{length:.2f} {DONUT_CIRC:.2f}",
            "offset": f"{-cum:.2f}",
        })
        cum += length
    return {"segments": segs, "total": total}


def _stage_options(stage_keys):
    """แปลงคีย์สเตจ -> [(key, name, icon)] เรียงตามลำดับสเตจ"""
    return [(k, n, i) for k, n, i in C.STAGES if k in stage_keys]


# =========================================================
#  หน้าเว็บ (HTML)
# =========================================================
@login_required
def dashboard(request):
    # อู่นอก (ไม่มีสิทธิ์ดูภาพรวม) -> หน้า "งานของฉัน"
    if not roles.can_view_cars(request.user):
        return redirect("my_jobs")
    cars = Car.objects.exclude(status="sold")
    cars_list = list(cars)
    flags = {"red": 0, "amber": 0, "ok": 0}
    for c in cars_list:
        flags[c.flag] += 1

    t2l_vals = [c.t2l for c in Car.objects.filter(frontline_at__isnull=False) if c.t2l is not None]
    avg_t2l = round(sum(t2l_vals) / len(t2l_vals), 1) if t2l_vals else None

    counts = {s[0]: 0 for s in C.STAGES}
    for c in cars_list:
        counts[c.stage] = counts.get(c.stage, 0) + 1
    stage_counts = [
        {"key": key, "name": name, "icon": icon, "count": counts[key]}
        for key, name, icon in C.STAGES
    ]

    # รถต้องรีบจัดการ — แดงก่อน แล้วเหลือง เรียงค้างนานสุดขึ้นก่อน
    _prio = {"red": 0, "amber": 1}
    urgent = sorted(
        [c for c in cars_list if c.flag in _prio],
        key=lambda c: (_prio[c.flag], -c.days_in_stage),
    )[:8]

    # สเตจที่ user เปลี่ยนได้โดยตรง (Exec/Purchasing) -> โชว์ dropdown ต่อแถว
    settable = _stage_options(roles.allowed_stages(request.user)) \
        if not roles.is_worker(request.user) else []

    # โดนัท 1: ตามประเภทรถ (category)
    cat_counts = {}
    for c in cars_list:
        cat_counts[c.category] = cat_counts.get(c.category, 0) + 1
    cat_items = []
    for i, (key, name) in enumerate(C.CATEGORY_CHOICES):
        label = name if key else "ไม่ระบุประเภท"
        cat_items.append((label, cat_counts.get(key, 0), STAGE_PALETTE[i % len(STAGE_PALETTE)]))
    donut_category = _donut(cat_items)

    # โดนัท 2: ตามสเตป (pipeline)
    donut_stage = _donut([
        (sc["name"], sc["count"], STAGE_PALETTE[i % len(STAGE_PALETTE)])
        for i, sc in enumerate(stage_counts)
    ])

    # ===== KPI การเงิน (เห็นเฉพาะผู้บริหาร) =====
    fin = None
    if roles.is_exec(request.user):
        all_cars = Car.objects.prefetch_related("ledger", "debts")
        stock_capital = proj_profit = debt_out_total = 0
        profit_by_car = {}              # code -> กำไรสุทธิต่อคัน (ใช้รวมกำไรเดือนนี้)
        sold_cars = []                  # รถที่ขายแล้ว (code, sell, profit)
        for car in all_cars:
            led_exp = sum(e.amount for e in car.ledger.all() if e.kind == "expense")
            led_inc = sum(e.amount for e in car.ledger.all() if e.kind == "income")
            debt_out_total += sum(d.total - d.paid for d in car.debts.all())
            cost_total = car.cost_buy + car.intake_cost + car.cost_recon + led_exp
            sell = car.price_final or car.price_sell
            profit = sell + led_inc - cost_total
            profit_by_car[car.code] = profit
            if car.status == "sold" or car.stage == "sold":
                sold_cars.append({"code": car.code, "sell": sell, "profit": profit})
            else:
                stock_capital += cost_total
                proj_profit += profit

        # ขายเดือนนี้ = รถที่ขายแล้ว ซึ่งวันที่เปลี่ยนเป็นสเตป 'sold' อยู่ในเดือนปัจจุบัน (เวลาไทย)
        now = timezone.localtime()
        sold_date, latest_log = {}, {}
        for sl in ScanLog.objects.order_by("-created_at").values("car_id", "stage", "created_at"):
            latest_log.setdefault(sl["car_id"], sl["created_at"])
            if sl["stage"] == "sold":
                sold_date.setdefault(sl["car_id"], sl["created_at"])
        sold_month_count = 0
        sold_month_value = month_profit = 0
        for sc in sold_cars:
            dt = sold_date.get(sc["code"]) or latest_log.get(sc["code"])
            if not dt:
                continue
            lt = timezone.localtime(dt)
            if lt.year == now.year and lt.month == now.month:
                sold_month_count += 1
                sold_month_value += sc["sell"]
                month_profit += sc["profit"]

        fin = {
            "stock_capital": stock_capital,
            "proj_profit": proj_profit,
            "month_profit": month_profit,
            "debt_out": debt_out_total,
            "sold_month_count": sold_month_count,
            "sold_month_value": sold_month_value,
            "month_label": now.strftime("%m/%Y"),
        }

    branches = branch_pairs(active_only=True)

    ctx = {
        "cars": cars_list,
        "total": len(cars_list),
        "branch_count": len(branches),
        "flags": flags,
        "urgent": urgent,
        "avg_t2l": avg_t2l,
        "t2l_target": C.T2L_TARGET_DAYS,
        "stage_counts": stage_counts,
        "settable_stages": settable,
        "can_change_stage": bool(settable),
        "donut_category": donut_category,
        "donut_stage": donut_stage,
        "donut_circ": f"{DONUT_CIRC:.2f}",
        "fin": fin,
    }
    return render(request, "dashboard.html", ctx)


# ตัวเลือกเรียงลำดับ (value, label, order_by)
SORT_OPTIONS = [
    ("updated", "แก้ไขล่าสุด", ("-updated_at",)),
    ("stuck", "ค้างสเตปนานสุด", ("stage_since",)),
    ("price_low", "ราคาขาย ต่ำ→สูง", ("price_sell",)),
    ("price_high", "ราคาขาย สูง→ต่ำ", ("-price_sell",)),
    ("year_new", "ปี ใหม่→เก่า", ("-year",)),
    ("year_old", "ปี เก่า→ใหม่", ("year",)),
    ("km_low", "เลขไมล์ ต่ำ→สูง", ("km",)),
    ("km_high", "เลขไมล์ สูง→ต่ำ", ("-km",)),
    ("datein_new", "วันรับเข้า ใหม่→เก่า", ("-date_in",)),
    ("datein_old", "วันรับเข้า เก่า→ใหม่", ("date_in",)),
    ("name_az", "ชื่อรถ A→Z", ("brand", "model")),
    ("name_za", "ชื่อรถ Z→A", ("-brand", "-model")),
]
SORT_MAP = {v: order for v, _, order in SORT_OPTIONS}


@role_required(roles.can_view_cars)
def car_list(request):
    """หน้ารถทั้งหมด — ฟิลเตอร์ (สาขา/สเตป/ประเภท) + เรียงลำดับ + แท็บ + ค้นหา"""
    branch = request.GET.get("branch", "")
    stage = request.GET.get("stage", "")
    category = request.GET.get("category", "")
    sort = request.GET.get("sort", "updated")

    qs = Car.objects.all()
    if branch:
        qs = qs.filter(branch=branch)
    if stage:
        qs = qs.filter(stage=stage)
    if category:
        qs = qs.filter(category=category)
    qs = qs.order_by(*SORT_MAP.get(sort, ("-updated_at",)))

    cars_list = list(qs)
    flags = {"red": 0, "amber": 0, "ok": 0}
    for c in cars_list:
        flags[c.flag] += 1
    settable = _stage_options(roles.allowed_stages(request.user)) \
        if not roles.is_worker(request.user) else []

    return render(request, "car_list.html", {
        "cars": cars_list,
        "total": len(cars_list),
        "flags": flags,
        "settable_stages": settable,
        "can_change_stage": bool(settable),
        # ฟิลเตอร์
        "branch_choices": branch_pairs(),
        "stage_choices": C.STAGES,
        "category_choices": C.CATEGORY_CHOICES,
        "sort_options": SORT_OPTIONS,
        "cur_branch": branch,
        "cur_stage": stage,
        "cur_category": category,
        "cur_sort": sort,
        "n_filter": sum(1 for v in (branch, stage, category) if v),
    })


@role_required(roles.can_view_admin)
def qr_print(request):
    """หน้าเลือกรถเพื่อพิมพ์ QR ติดรถ (ตัวกรอง สาขา/สเตป/ประเภท + เลือกทั้งหมด)"""
    branch = request.GET.get("branch", "")
    stage = request.GET.get("stage", "")
    category = request.GET.get("category", "")
    qs = Car.objects.all()
    if branch:
        qs = qs.filter(branch=branch)
    if stage:
        qs = qs.filter(stage=stage)
    if category:
        qs = qs.filter(category=category)
    qs = qs.order_by("branch", "code")
    return render(request, "qr_print.html", {
        "cars": list(qs),
        "branch_choices": branch_pairs(),
        "stage_choices": C.STAGES,
        "category_choices": C.CATEGORY_CHOICES,
        "cur_branch": branch, "cur_stage": stage, "cur_category": category,
        "n_filter": sum(1 for v in (branch, stage, category) if v),
    })


@role_required(roles.can_view_admin)
def qr_print_sheet(request):
    """แผ่นพิมพ์ QR ของรถที่เลือก (standalone print) — รับ ?code=..&code=.."""
    codes = request.GET.getlist("code")
    cars = list(Car.objects.filter(code__in=codes)) if codes else []
    cars.sort(key=lambda c: c.code)
    return render(request, "qr_sheet.html", {"cars": cars})


@role_required(roles.can_view_admin)
def kanban(request):
    cars = list(Car.objects.exclude(status="sold"))
    # ผู้รับผิดชอบ = คนล่าสุดที่ทำงานกับรถคันนั้น (worker ล่าสุดจาก ScanLog)
    latest_worker = {}
    for sl in ScanLog.objects.order_by("-created_at").values("car_id", "worker_name"):
        wn = (sl["worker_name"] or "").strip()
        if wn and sl["car_id"] not in latest_worker:
            latest_worker[sl["car_id"]] = wn
    for c in cars:
        c.handler = latest_worker.get(c.code)
    columns = []
    for key, name, icon in C.STAGES:
        items = [c for c in cars if c.stage == key]
        columns.append({"key": key, "name": name, "icon": icon, "cars": items})
    return render(request, "kanban.html",
                  {"columns": columns, "stages": C.STAGES, "total": len(cars)})


@login_required
def scan_page(request, code):
    car = get_object_or_404(Car, code=code)
    # โชว์เฉพาะปุ่มสเตจที่บทบาทนี้กดได้
    stages = _stage_options(roles.allowed_stages(request.user))
    return render(request, "scan.html", {
        "car": car,
        "stages": stages,
        "logs": car.logs.prefetch_related("media")[:20],
        "actor": _actor(request.user),
        "done": request.GET.get("done", ""),
    })


@login_required
def scan_submit(request, code):
    """บันทึกการทำงานจากหน้าสแกน: เปลี่ยนสเตป + โน้ต + แนบรูป/วิดีโอ (multipart)"""
    car = get_object_or_404(Car, code=code)
    if request.method != "POST":
        return redirect("scan", code=code)

    stage = request.POST.get("stage", "")
    if not roles.can_set_stage(request.user, stage):
        raise PermissionDenied("บทบาทของคุณไม่มีสิทธิ์เปลี่ยนเป็นสเตจนี้")

    note = (request.POST.get("note") or "").strip()
    actor = _actor(request.user)
    log, should_notify = car.change_stage(new_stage=stage, worker_name=actor, note=note)

    for f in request.FILES.getlist("media"):
        ScanMedia.objects.create(log=log, file=f)

    if should_notify:
        notify_stage_change(car, worker_name=actor)

    # บันทึกสำเร็จ -> กลับไปหน้า "งานของฉัน" พร้อมแจ้งเตือน (toast)
    messages.success(request, f"บันทึกงาน {car.code} เรียบร้อย — สเตปปัจจุบัน: {car.stage_name}")
    return redirect("my_jobs")


def _save_photos(request, car):
    """บันทึกรูปใหม่ (อัปโหลดหลายไฟล์) + ลบรูปเดิมที่ติ๊กไว้"""
    # ลบรูปเดิมที่ผู้ใช้กดเอาออก (ค่า = id ของ CarPhoto)
    del_ids = request.POST.getlist("delete_photos")
    if del_ids:
        for p in car.photos.filter(id__in=del_ids):
            p.delete()
    # เพิ่มรูปใหม่
    for f in request.FILES.getlist("photos"):
        CarPhoto.objects.create(car=car, image=f)


@role_required(roles.can_add_car)
def car_create(request):
    """เพิ่มรถใหม่ (custom form)"""
    if request.method == "POST":
        form = CarForm(request.POST, request.FILES)
        if form.is_valid():
            car = form.save()
            _save_photos(request, car)
            messages.success(request, f"เพิ่มรถ {car.code} เรียบร้อยแล้ว")
            return redirect("car_detail", code=car.code)
    else:
        form = CarForm()
    return render(request, "car_form.html", {"form": form, "mode": "create"})


@role_required(roles.can_edit_car)
def car_edit(request, code):
    """แก้ไขข้อมูลรถ (custom form)"""
    car = get_object_or_404(Car, code=code)
    if request.method == "POST":
        old_branch = car.branch
        form = CarForm(request.POST, request.FILES, instance=car)
        if form.is_valid():
            car = form.save()
            new_branch = (form.cleaned_data.get("branch") or "").strip().upper()
            # เปลี่ยนสาขา -> ออกรหัสรถใหม่ตามสาขาใหม่ + ย้าย FK ทั้งหมด
            if new_branch != old_branch:
                old_code = car.code
                car.migrate_to_branch(new_branch)
                messages.success(request, f"ย้ายสาขาแล้ว — เปลี่ยนรหัสรถ {old_code} → {car.code} (อย่าลืมปริ้น QR ใหม่)")
            else:
                messages.success(request, f"บันทึกข้อมูลรถ {car.code} แล้ว")
            _save_photos(request, car)
            return redirect("car_detail", code=car.code)
    else:
        form = CarForm(instance=car)
    return render(request, "car_form.html", {
        "form": form, "mode": "edit", "car": car,
        "photos": car.photos.all(),
    })


@role_required(roles.can_delete_car)
def car_delete(request, code):
    """ลบรถ (POST เท่านั้น)"""
    car = get_object_or_404(Car, code=code)
    if request.method == "POST":
        deleted = car.code
        car.delete()
        messages.success(request, f"ลบรถ {deleted} แล้ว")
        return redirect("car_list")
    return render(request, "car_delete.html", {"car": car})


@role_required(roles.can_view_cars)
def car_detail(request, code):
    """ศูนย์รวมข้อมูลรถ: ข้อมูล + QR + ค่าใช้จ่าย + ประวัติสแกน"""
    car = get_object_or_404(Car, code=code)
    # ปุ่มเปลี่ยนสเตจตรง ๆ (Exec/Purchasing) เฉพาะสเตจที่ตัวเองมีสิทธิ์
    settable = _stage_options(roles.allowed_stages(request.user)) \
        if not roles.is_worker(request.user) else []
    return render(request, "car_detail.html", {
        "car": car,
        "costs": car.costs.all(),
        "ledger": car.ledger.all(),
        "debts": car.debts.all(),
        "sublets": car.sublet_jobs.all(),
        "sales": car.sales.all(),
        "logs": car.logs.all()[:30],
        "settable_stages": settable,
    })


# =========================================================
#  การจอง / ขาย (Sale) — Exec / Purchasing / Sales
# =========================================================
def _link_customer(sale):
    """ผูก Sale กับ Customer อัตโนมัติ (find-or-create ตามชื่อ+เบอร์) — ไม่เปลี่ยน UX ฟอร์ม"""
    name = (sale.customer_name or "").strip()
    if not name:
        return
    cust, _ = Customer.objects.get_or_create(
        name=name, phone=(sale.customer_phone or "").strip(),
    )
    if sale.customer_id != cust.id:
        sale.customer = cust
        sale.save(update_fields=["customer"])


def _sync_car_from_sale(car, sale, actor):
    """เลื่อนสเตปรถตามสถานะการจอง (จอง/รอทำสัญญา/อนุมัติ -> reserve, ขายแล้ว -> sold)
    รายการที่ไม่อนุมัติ/ยกเลิก ไม่แตะสเตปรถ"""
    target = None
    if sale.status == "sold":
        target = "sold"
    elif sale.status in C.SALE_RESERVE_STATUSES:
        target = "reserve"
    if not target or car.stage == target:
        if sale.status == "sold" and car.price_final != sale.price_final:
            car.price_final = sale.price_final
            car.save(update_fields=["price_final", "updated_at"])
        return
    if target == "sold" and sale.price_final:
        car.price_final = sale.price_final
    _, should_notify = car.change_stage(new_stage=target, worker_name=actor)
    if should_notify:
        notify_stage_change(car, worker_name=actor)


@role_required(roles.can_manage_sales)
def sale_create(request, code):
    """เพิ่มการจอง/ขายให้รถคันหนึ่ง"""
    car = get_object_or_404(Car, code=code)
    if request.method == "POST":
        form = SaleForm(request.POST)
        if form.is_valid():
            sale = form.save(commit=False)
            sale.car = car
            if not sale.salesperson and roles.get_role(request.user) == roles.SALES:
                sale.salesperson = request.user
            sale.save()
            _link_customer(sale)
            _sync_car_from_sale(car, sale, _actor(request.user))
            return redirect("car_detail", code=car.code)
    else:
        initial = {}
        if roles.get_role(request.user) == roles.SALES:
            initial["salesperson"] = request.user
        if car.price_sell:
            initial["price_final"] = car.price_sell
        form = SaleForm(initial=initial)
    return render(request, "sale_form.html", {"form": form, "car": car, "mode": "create"})


@role_required(roles.can_manage_sales)
def sale_edit(request, pk):
    """แก้ไขการจอง/ขาย"""
    sale = get_object_or_404(Sale, pk=pk)
    if request.method == "POST":
        form = SaleForm(request.POST, instance=sale)
        if form.is_valid():
            sale = form.save()
            _link_customer(sale)
            _sync_car_from_sale(sale.car, sale, _actor(request.user))
            return redirect("car_detail", code=sale.car_id)
    else:
        form = SaleForm(instance=sale)
    return render(request, "sale_form.html", {"form": form, "car": sale.car, "mode": "edit"})


@role_required(roles.can_manage_sales)
def sale_delete(request, pk):
    """ลบการจอง/ขาย (POST เท่านั้น)"""
    sale = get_object_or_404(Sale, pk=pk)
    code = sale.car_id
    if request.method == "POST":
        sale.delete()
    return redirect("car_detail", code=code)


@role_required(roles.can_add_cost)
def cost_create(request, code):
    """เพิ่มค่าใช้จ่ายให้รถคันหนึ่ง"""
    car = get_object_or_404(Car, code=code)
    if request.method == "POST":
        form = CostForm(request.POST)
        if form.is_valid():
            cost = form.save(commit=False)
            cost.car = car
            cost.save()
            return redirect("car_detail", code=car.code)
    else:
        form = CostForm()
    return render(request, "cost_form.html", {"form": form, "car": car, "mode": "create"})


@role_required(roles.can_add_cost)
def cost_edit(request, pk):
    """แก้ไขค่าใช้จ่าย"""
    cost = get_object_or_404(Cost, pk=pk)
    if request.method == "POST":
        form = CostForm(request.POST, instance=cost)
        if form.is_valid():
            form.save()
            return redirect("car_detail", code=cost.car_id)
    else:
        form = CostForm(instance=cost)
    return render(request, "cost_form.html", {"form": form, "car": cost.car, "mode": "edit"})


@role_required(roles.can_add_cost)
def cost_delete(request, pk):
    """ลบค่าใช้จ่าย (POST เท่านั้น)"""
    cost = get_object_or_404(Cost, pk=pk)
    code = cost.car_id
    if request.method == "POST":
        cost.delete()
    return redirect("car_detail", code=code)


# =========================================================
#  ลูกค้า (Customer) — Exec / Purchasing / Sales
# =========================================================
@role_required(roles.can_manage_sales)
def customer_list(request):
    """รายชื่อลูกค้า + จำนวนรายการจอง/ขาย (ค้นหาชื่อ/เบอร์ฝั่ง client)"""
    customers = Customer.objects.prefetch_related("sales")
    rows = [{"c": c, "n_sales": c.sales.count()} for c in customers]
    return render(request, "customer_list.html",
                  {"rows": rows, "total": len(rows), "add_form": CustomerForm()})


@role_required(roles.can_manage_sales)
def customer_detail(request, pk):
    """ข้อมูลลูกค้า + ประวัติการจอง/ซื้อ (รถที่เคยทำรายการ)"""
    cust = get_object_or_404(Customer, pk=pk)
    return render(request, "customer_detail.html", {
        "cust": cust,
        "sales": cust.sales.select_related("car").all(),
    })


@role_required(roles.can_manage_sales)
def customer_create(request):
    if request.method == "POST":
        form = CustomerForm(request.POST)
        if form.is_valid():
            cust = form.save()
            return redirect("customer_detail", pk=cust.pk)
    else:
        form = CustomerForm()
    return render(request, "customer_form.html", {"form": form, "mode": "create"})


@role_required(roles.can_manage_sales)
def customer_edit(request, pk):
    cust = get_object_or_404(Customer, pk=pk)
    if request.method == "POST":
        form = CustomerForm(request.POST, instance=cust)
        if form.is_valid():
            form.save()
            return redirect("customer_detail", pk=cust.pk)
    else:
        form = CustomerForm(instance=cust)
    return render(request, "customer_form.html", {"form": form, "mode": "edit", "cust": cust})


@role_required(roles.can_manage_sales)
def customer_delete(request, pk):
    """ลบลูกค้า (POST) — Sale.customer = SET_NULL จึงไม่ลบใบขาย"""
    cust = get_object_or_404(Customer, pk=pk)
    if request.method == "POST":
        cust.delete()
        return redirect("customer_list")
    return render(request, "customer_detail.html", {
        "cust": cust, "sales": cust.sales.select_related("car").all(), "confirm_delete": True,
    })


# =========================================================
#  บัญชีระดับสูง: รายรับ-รายจ่ายเพิ่มเติม (Ledger) + หนี้ (Debt)
# =========================================================
@role_required(roles.can_add_cost)
def ledger_create(request, code):
    """เพิ่มรายการบัญชี (ภาษี/พ.ร.บ./คอม/รายรับอื่น) ให้รถคันหนึ่ง"""
    car = get_object_or_404(Car, code=code)
    if request.method == "POST":
        form = LedgerEntryForm(request.POST, request.FILES)
        if form.is_valid():
            entry = form.save(commit=False)
            entry.car = car
            entry.created_by = request.user
            entry.save()
            return redirect("car_detail", code=car.code)
    else:
        form = LedgerEntryForm()
    return render(request, "ledger_form.html", {"form": form, "car": car, "mode": "create"})


@role_required(roles.can_add_cost)
def ledger_edit(request, pk):
    """แก้ไขรายการบัญชี"""
    entry = get_object_or_404(LedgerEntry, pk=pk)
    if request.method == "POST":
        form = LedgerEntryForm(request.POST, request.FILES, instance=entry)
        if form.is_valid():
            form.save()
            return redirect("car_detail", code=entry.car_id)
    else:
        form = LedgerEntryForm(instance=entry)
    return render(request, "ledger_form.html", {"form": form, "car": entry.car, "mode": "edit"})


@role_required(roles.can_add_cost)
def ledger_delete(request, pk):
    """ลบรายการบัญชี (POST เท่านั้น)"""
    entry = get_object_or_404(LedgerEntry, pk=pk)
    code = entry.car_id
    if request.method == "POST":
        entry.delete()
    return redirect("car_detail", code=code)


@role_required(roles.can_add_cost)
def debt_create(request, code):
    """เพิ่มบัญชีหนี้ให้รถคันหนึ่ง"""
    car = get_object_or_404(Car, code=code)
    if request.method == "POST":
        form = DebtForm(request.POST)
        if form.is_valid():
            debt = form.save(commit=False)
            debt.car = car
            debt.created_by = request.user
            debt.save()
            return redirect("car_detail", code=car.code)
    else:
        form = DebtForm()
    return render(request, "debt_form.html", {"form": form, "car": car, "mode": "create"})


@role_required(roles.can_add_cost)
def debt_edit(request, pk):
    """แก้ไขบัญชีหนี้"""
    debt = get_object_or_404(Debt, pk=pk)
    if request.method == "POST":
        form = DebtForm(request.POST, instance=debt)
        if form.is_valid():
            form.save()
            return redirect("car_detail", code=debt.car_id)
    else:
        form = DebtForm(instance=debt)
    return render(request, "debt_form.html", {"form": form, "car": debt.car, "mode": "edit"})


@role_required(roles.can_add_cost)
def debt_delete(request, pk):
    """ลบบัญชีหนี้ (POST เท่านั้น)"""
    debt = get_object_or_404(Debt, pk=pk)
    code = debt.car_id
    if request.method == "POST":
        debt.delete()
    return redirect("car_detail", code=code)


TH_MONTHS_ABBR = ["ม.ค.", "ก.พ.", "มี.ค.", "เม.ย.", "พ.ค.", "มิ.ย.",
                  "ก.ค.", "ส.ค.", "ก.ย.", "ต.ค.", "พ.ย.", "ธ.ค."]


@role_required(roles.can_view_finance)
def accounting_overview(request):
    """บัญชีระดับสูง — รวม P&L ทุกคันเป็นภาพบริษัท/สาขา + ยอดรายเดือน · กรองสาขา/ปี"""
    branch_pairs_all = branch_pairs(active_only=False)
    valid_branches = {b for b, _ in branch_pairs_all}

    # ===== ตัวกรอง =====
    branch_f = (request.GET.get("branch") or "").strip().upper()
    if branch_f not in valid_branches:
        branch_f = ""

    cars = Car.objects.prefetch_related("ledger", "debts")
    if branch_f:
        cars = cars.filter(branch=branch_f)

    # accumulator ต่อสาขา
    rows = {b: {
        "key": b, "name": n, "stock_count": 0, "stock_capital": 0,
        "proj_profit": 0, "sold_count": 0, "real_profit": 0,
        "debt_out": 0, "t2l_sum": 0, "t2l_n": 0,
    } for b, n in branch_pairs_all}

    debt_cars = []
    profit_by_car = {}          # code -> กำไรสุทธิ (ใช้รวมยอดรายเดือน)
    sold_cars = []              # รถที่ขายแล้ว (ใช้รวมยอดรายเดือน)
    for car in cars:
        r = rows.get(car.branch)
        # คำนวณจาก prefetch (ไม่ยิง query ต่อคัน)
        led_exp = sum(e.amount for e in car.ledger.all() if e.kind == "expense")
        led_inc = sum(e.amount for e in car.ledger.all() if e.kind == "income")
        debt_out = sum(d.total - d.paid for d in car.debts.all())
        cost_total = car.cost_buy + car.intake_cost + car.cost_recon + led_exp
        sell = car.price_final or car.price_sell
        profit = sell + led_inc - cost_total
        profit_by_car[car.code] = profit
        if car.status == "sold" or car.stage == "sold":
            sold_cars.append({"code": car.code, "sell": sell, "profit": profit})

        if debt_out > 0:
            debt_cars.append({"car": car, "out": debt_out})

        if r is None:        # สาขาที่ไม่อยู่ใน choices (กันพัง)
            continue
        r["debt_out"] += debt_out
        if car.status == "sold" or car.stage == "sold":
            r["sold_count"] += 1
            r["real_profit"] += profit
        else:
            r["stock_count"] += 1
            r["stock_capital"] += cost_total
            r["proj_profit"] += profit
        if car.t2l is not None:
            r["t2l_sum"] += car.t2l
            r["t2l_n"] += 1

    branch_rows = []
    for r in rows.values():
        if branch_f and r["key"] != branch_f:
            continue
        r["t2l_avg"] = round(r["t2l_sum"] / r["t2l_n"], 1) if r["t2l_n"] else None
        branch_rows.append(r)

    tot = {k: sum(r[k] for r in branch_rows)
           for k in ("stock_count", "stock_capital", "proj_profit",
                     "sold_count", "real_profit", "debt_out")}

    debt_cars.sort(key=lambda x: x["out"], reverse=True)

    # ===== ยอดรายเดือน (ปีที่เลือก) — อิงใบขายสถานะ "ขายแล้ว" =====
    now = timezone.localtime()
    try:
        year = int(request.GET.get("year") or now.year)
    except (TypeError, ValueError):
        year = now.year

    months = [{"m": i + 1, "name": TH_MONTHS_ABBR[i], "count": 0, "value": 0, "profit": 0}
              for i in range(12)]

    # วันที่ขายของแต่ละคัน = ScanLog ที่เปลี่ยนเป็นสเตป 'sold' (ล่าสุด) · fallback: log ล่าสุดใดๆ
    sold_date, latest_log = {}, {}
    for sl in ScanLog.objects.order_by("-created_at").values("car_id", "stage", "created_at"):
        latest_log.setdefault(sl["car_id"], sl["created_at"])
        if sl["stage"] == "sold":
            sold_date.setdefault(sl["car_id"], sl["created_at"])

    years_set = {now.year, year}
    for sc in sold_cars:
        dt = sold_date.get(sc["code"]) or latest_log.get(sc["code"])
        if not dt:
            continue
        lt = timezone.localtime(dt)
        years_set.add(lt.year)
        if lt.year != year:
            continue
        mrow = months[lt.month - 1]
        mrow["count"] += 1
        mrow["value"] += sc["sell"]
        mrow["profit"] += sc["profit"]

    month_tot = {
        "count": sum(m["count"] for m in months),
        "value": sum(m["value"] for m in months),
        "profit": sum(m["profit"] for m in months),
    }
    years = sorted(years_set, reverse=True)

    return render(request, "accounting.html", {
        "branch_rows": branch_rows,
        "tot": tot,
        "debt_cars": debt_cars,
        "branches": branch_pairs_all,
        "cur_branch": branch_f,
        "year": year,
        "years": years,
        "months": months,
        "month_tot": month_tot,
        "single_branch": bool(branch_f),
    })


@login_required
def my_jobs(request):
    """หน้าแรกบทบาททำงาน — รถที่ค้างอยู่ในสเตจของฉัน + ปุ่มสแกนงานใหม่"""
    mine = roles.allowed_stages(request.user)
    sel = request.GET.get("stage") or ""
    if sel not in mine:
        sel = ""
    stages = [sel] if sel else mine
    cars = (Car.objects.exclude(status="sold").filter(stage__in=stages)
            if mine else Car.objects.none())
    return render(request, "my_jobs.html", {
        "cars": list(cars),
        "my_stages": _stage_options(mine),
        "stage_sel": sel,
    })


@login_required
def car_stage(request, code):
    """เปลี่ยนสเตจโดยตรงผ่าน UI (Exec/Purchasing เท่านั้น) — POST"""
    car = get_object_or_404(Car, code=code)
    if request.method == "POST":
        new_stage = request.POST.get("stage", "")
        if not roles.can_set_stage_direct(request.user, new_stage):
            raise PermissionDenied("คุณไม่มีสิทธิ์เปลี่ยนเป็นสเตจนี้")
        actor = _actor(request.user)
        _, should_notify = car.change_stage(new_stage=new_stage, worker_name=actor)
        if should_notify:
            notify_stage_change(car, worker_name=actor)
    return redirect(request.POST.get("next") or "dashboard")


# =========================================================
#  โปรไฟล์ของตัวเอง (ทุกบทบาทที่ล็อกอิน)
# =========================================================
@login_required
def my_profile(request):
    user = request.user
    get_profile(user)                       # กันกรณี user เก่าที่ยังไม่มี Profile
    active_tab = "profile"
    form = ProfileForm(instance=user)
    pw_form = PasswordForm(user)

    if request.method == "POST":
        which = request.POST.get("form_type")
        if which == "password":
            active_tab = "security"
            pw_form = PasswordForm(user, request.POST)
            if pw_form.is_valid():
                user.set_password(pw_form.cleaned_data["new_password"])
                user.save()
                update_session_auth_hash(request, user)   # คงเซสชันหลังเปลี่ยนรหัส
                messages.success(request, "เปลี่ยนรหัสผ่านแล้ว")
                return redirect("my_profile")
        else:
            form = ProfileForm(request.POST, request.FILES, instance=user)
            if form.is_valid():
                form.save()
                messages.success(request, "บันทึกโปรไฟล์แล้ว")
                return redirect("my_profile")

    return render(request, "profile.html", {
        "form": form,
        "pw_form": pw_form,
        "target": user,
        "role_name": roles.role_label(user),
        "active_tab": active_tab,
    })


# =========================================================
#  จัดการผู้ใช้ + บทบาท (Exec / Admin)
# =========================================================
@role_required(roles.can_manage_users)
def user_list(request):
    users = User.objects.select_related("profile").order_by("username")
    rows = [
        {
            "u": u,
            "role": roles.role_label(u),
            "role_key": roles.get_role(u),
            "form": UserEditForm(instance=u),
            "lock": u.is_superuser or u.pk == request.user.pk,  # กันปิดตัวเอง/superuser
        }
        for u in users
    ]
    return render(request, "user_list.html", {"rows": rows, "roles": roles.ROLES})


@role_required(roles.can_manage_users)
def user_toggle_active(request, pk):
    """สลับสถานะเปิด/ปิดใช้งานผู้ใช้ (ปุ่มสไลด์) — กันปิดตัวเอง/superuser"""
    if request.method != "POST":
        return JsonResponse({"ok": False, "error": "method"}, status=405)
    target = get_object_or_404(User, pk=pk)
    if target.is_superuser or target.pk == request.user.pk:
        return JsonResponse({"ok": False, "error": "locked"}, status=403)
    target.is_active = not target.is_active
    target.save(update_fields=["is_active"])
    return JsonResponse({"ok": True, "is_active": target.is_active})


@role_required(roles.can_manage_users)
def user_create(request):
    if request.method == "POST":
        form = UserCreateForm(request.POST)
        if form.is_valid():
            user = form.save(commit=False)
            user.set_password(form.cleaned_data["password"])
            user.save()
            roles.set_user_role(user, form.cleaned_data["role"])
            return redirect("user_list")
    else:
        form = UserCreateForm()
    return render(request, "user_form.html", {"form": form, "mode": "create"})


@role_required(roles.can_manage_users)
def user_edit(request, pk):
    target = get_object_or_404(User, pk=pk)
    if request.method == "POST":
        form = UserEditForm(request.POST, instance=target)
        if form.is_valid():
            user = form.save()
            roles.set_user_role(user, form.cleaned_data["role"])
            pw = form.cleaned_data.get("new_password")
            if pw:
                user.set_password(pw)
                user.save()
            return redirect("user_list")
    else:
        form = UserEditForm(instance=target)
    return render(request, "user_form.html", {"form": form, "mode": "edit", "target": target})


# =========================================================
#  งานส่งซ่อมอู่นอก (SubletJob) — Exec / Purchasing / Admin
# =========================================================
def _sync_sublet_cost(job):
    """ค่าซ่อม sublet ไหลเข้า Cost ของรถ (idempotent): รับกลับ+มีค่า -> สร้าง/อัปเดต Cost,
    ไม่งั้น -> ลบ Cost ที่เคยผูก (กันค้าง/ซ้ำ)"""
    if job.status == "done" and job.cost and job.cost > 0:
        detail = f"งานส่งซ่อม: {job.get_job_type_display()}"
        if job.cost_record_id:
            cr = job.cost_record
            cr.amount, cr.detail, cr.vendor = job.cost, detail, job.shop
            cr.save()
        else:
            cr = Cost.objects.create(car=job.car, type="sublet", amount=job.cost,
                                     detail=detail, vendor=job.shop)
            job.cost_record = cr
            job.save(update_fields=["cost_record"])
    elif job.cost_record_id:
        cr = job.cost_record
        job.cost_record = None
        job.save(update_fields=["cost_record"])
        cr.delete()      # Cost.delete() recalc cost_recon ให้เอง


@role_required(roles.can_manage_sublet)
def sublet_list(request):
    """งานส่งซ่อมทั้งหมด — ฟิลเตอร์สถานะ + ไฮไลต์เกินกำหนด"""
    status_f = request.GET.get("status", "")
    qs = SubletJob.objects.select_related("car")
    if status_f:
        qs = qs.filter(status=status_f)
    jobs = list(qs)
    open_jobs = [j for j in jobs if j.status not in C.SUBLET_CLOSED_STATUSES]
    overdue = sum(1 for j in jobs if j.overdue)
    return render(request, "sublet_list.html", {
        "jobs": jobs, "total": len(jobs),
        "open_count": len(open_jobs), "overdue": overdue,
        "statuses": C.SUBLET_STATUSES, "cur_status": status_f,
        "add_form": SubletJobForm(),
    })


@role_required(roles.can_manage_sublet)
def sublet_create(request):
    car_code = request.GET.get("car")
    if request.method == "POST":
        form = SubletJobForm(request.POST)
        if form.is_valid():
            job = form.save(commit=False)
            job.created_by = request.user
            job.save()
            _sync_sublet_cost(job)
            messages.success(request, f"เพิ่มงานส่งซ่อม {job.car.code} · {job.get_job_type_display()} แล้ว")
            return redirect("sublet_list")
    else:
        initial = {}
        if car_code and Car.objects.filter(code=car_code).exists():
            initial["car"] = car_code
        form = SubletJobForm(initial=initial)
    return render(request, "sublet_form.html", {"form": form, "mode": "create"})


@role_required(roles.can_manage_sublet)
def sublet_edit(request, pk):
    job = get_object_or_404(SubletJob, pk=pk)
    if request.method == "POST":
        form = SubletJobForm(request.POST, instance=job)
        if form.is_valid():
            job = form.save()
            _sync_sublet_cost(job)
            messages.success(request, f"บันทึกงานส่งซ่อม {job.car.code} แล้ว")
            return redirect("sublet_list")
    else:
        form = SubletJobForm(instance=job)
    return render(request, "sublet_form.html", {"form": form, "mode": "edit", "job": job})


@role_required(roles.can_manage_sublet)
def sublet_delete(request, pk):
    job = get_object_or_404(SubletJob, pk=pk)
    if request.method == "POST":
        if job.cost_record_id:      # ลบ Cost ที่ผูกไว้ด้วย
            job.cost_record.delete()
        code = job.car.code
        job.delete()
        messages.success(request, f"ลบงานส่งซ่อมของ {code} แล้ว")
    return redirect("sublet_list")


# =========================================================
#  คลังอะไหล่ (Part / StockMovement) — Exec / Purchasing / Admin
# =========================================================
@role_required(roles.can_manage_parts)
def part_list(request):
    """รายการอะไหล่ + คงเหลือ + เตือนสต็อกต่ำ · ฟิลเตอร์ สาขา/หมวดหมู่ (server) + ค้นหา (client)"""
    branch = request.GET.get("branch", "")
    cat = request.GET.get("category", "")
    qs = Part.objects.select_related("category")
    if branch:
        qs = qs.filter(branch=branch)
    if cat:
        qs = qs.filter(category_id=cat)
    parts = list(qs)
    low = sum(1 for p in parts if p.low_stock)
    total_value = sum(p.stock_value for p in parts)
    return render(request, "parts_list.html", {
        "parts": parts, "total": len(parts), "low": low, "total_value": total_value,
        "branch_choices": branch_pairs(), "categories": PartCategory.objects.all(),
        "cur_branch": branch, "cur_category": cat,
        "add_form": PartForm(),
    })


# ----- หมวดหมู่อะไหล่ (จัดการในคลัง, gate can_manage_parts) -----
@role_required(roles.can_manage_parts)
def part_cat_manage(request):
    """จัดการหมวดหมู่อะไหล่ — เพิ่ม (รองรับ ?next= กลับฟอร์มเดิม) + ลบ"""
    nxt = request.GET.get("next") or request.POST.get("next") or ""
    if request.method == "POST":
        form = PartCategoryForm(request.POST)
        if form.is_valid():
            form.save()
            return redirect(nxt or "part_cat_manage")
    else:
        form = PartCategoryForm()
    return render(request, "part_cat_manage.html", {
        "form": form, "cats": PartCategory.objects.all(), "next": nxt,
    })


@role_required(roles.can_manage_parts)
def part_cat_delete(request, pk):
    cat = get_object_or_404(PartCategory, pk=pk)
    if request.method == "POST":
        cat.delete()       # Part.category = SET_NULL จึงไม่ลบอะไหล่
    return redirect("part_cat_manage")


@role_required(roles.can_manage_parts)
def part_detail(request, pk):
    part = get_object_or_404(Part, pk=pk)
    return render(request, "part_detail.html", {
        "part": part,
        "moves": part.movements.select_related("car", "created_by").all()[:50],
        "edit_form": PartForm(instance=part),
        "photos": part.photos.all(),
    })


def _save_part_photos(request, part):
    """บันทึกรูปอะไหล่ใหม่ + ลบรูปเดิมที่ติ๊กไว้ (mirror _save_photos ของรถ)"""
    del_ids = request.POST.getlist("delete_photos")
    if del_ids:
        for p in part.photos.filter(id__in=del_ids):
            p.delete()
    for f in request.FILES.getlist("photos"):
        PartPhoto.objects.create(part=part, image=f)


@role_required(roles.can_manage_parts)
def part_create(request):
    if request.method == "POST":
        form = PartForm(request.POST, request.FILES)
        if form.is_valid():
            part = form.save()
            _save_part_photos(request, part)
            return redirect("part_detail", pk=part.pk)
    else:
        form = PartForm()
    return render(request, "part_form.html", {"form": form, "mode": "create"})


@role_required(roles.can_manage_parts)
def part_edit(request, pk):
    part = get_object_or_404(Part, pk=pk)
    if request.method == "POST":
        form = PartForm(request.POST, request.FILES, instance=part)
        if form.is_valid():
            form.save()
            _save_part_photos(request, part)
            return redirect("part_detail", pk=part.pk)
    else:
        form = PartForm(instance=part)
    return render(request, "part_form.html", {
        "form": form, "mode": "edit", "part": part, "photos": part.photos.all(),
    })


@role_required(roles.can_manage_parts)
def part_delete(request, pk):
    part = get_object_or_404(Part, pk=pk)
    if request.method == "POST":
        part.delete()
        return redirect("part_list")
    return render(request, "part_detail.html", {
        "part": part, "moves": part.movements.all()[:50], "confirm_delete": True,
    })


@role_required(roles.can_manage_parts)
def stock_move(request, pk, kind):
    """รับเข้า (in) / เบิก-จ่าย (out) — เบิกเกินคงเหลือไม่ได้"""
    if kind not in ("in", "out"):
        raise Http404
    part = get_object_or_404(Part, pk=pk)
    if request.method == "POST":
        form = StockMovementForm(request.POST)
        if form.is_valid():
            move = form.save(commit=False)
            if kind == "out" and move.qty > part.stock:
                form.add_error("qty", f"เบิกเกินคงเหลือ (เหลือ {part.stock} {part.unit})")
            else:
                move.part = part
                move.kind = kind
                move.created_by = request.user
                if kind == "in":
                    move.car = None      # รับเข้าไม่ผูกรถ
                move.save()
                return redirect("part_detail", pk=part.pk)
    else:
        form = StockMovementForm()
    return render(request, "stock_move_form.html", {"form": form, "part": part, "kind": kind})


# =========================================================
#  ตั้งค่าหลังบ้าน (Settings) — master-data แบบ reuse ได้
# =========================================================
# registry: เพิ่ม master ตัวใหม่ = เพิ่ม 1 บรรทัด (model + label + icon)
MASTER_REGISTRY = {
    "finance":   {"model": FinanceCompany,   "label": "บริษัทไฟแนนซ์",  "icon": "landmark", "phone": True},
    "insurance": {"model": InsuranceCompany, "label": "บริษัทประกันภัย", "icon": "umbrella",  "phone": True},
    "repairshop": {"model": RepairShop,      "label": "ร้านซ่อม/อู่",    "icon": "wrench",    "phone": True},
    "carbrand":  {"model": CarBrand,         "label": "ยี่ห้อรถ",        "icon": "car",       "phone": False},
    "giveaway":  {"model": Giveaway,         "label": "รายการของแถม",   "icon": "gift",      "phone": False},
}
MASTER_FIELDS = ["name", "phone", "note", "active"]


def _master_fields(cfg):
    return MASTER_FIELDS if cfg.get("phone", True) else ["name", "note", "active"]


# หมวดอ้างอิงแบบอ่านอย่างเดียว (กำหนดในระบบ — ผูกกับ logic หลัก แก้ต้องผ่าน dev)
REFERENCE_REGISTRY = {
    "carstatus": {
        "label": "สถานะของรถ", "icon": "tag", "choices": C.STATUS_CHOICES,
        "note": "สถานะผูกกับตรรกะระบบ (เช่น ขายแล้ว = หยุดนับ T2L) — แก้ต้องผ่าน dev",
    },
}

# การ์ดในหน้า hub (ready=False = ยังไม่ทำ, โชว์ "เร็วๆ นี้")
SETTINGS_GROUPS = [
    {
        "title": "ผู้ใช้ & องค์กร",
        "icon": "building-2",
        "cards": [
            {"label": "ผู้ใช้และบทบาท", "icon": "users",     "ready": True, "url": "user_list"},
            {"label": "สาขา",           "icon": "git-fork",  "ready": True, "url": "branch_list"},
            {"label": "ตั้งค่าเว็บ/โลโก้", "icon": "settings", "ready": True, "url": "site_settings"},
        ],
    },
    {
        "title": "คู่ค้า / พาร์ทเนอร์",
        "icon": "handshake",
        "cards": [
            {"label": "บริษัทไฟแนนซ์",  "icon": "landmark", "ready": True, "slug": "finance"},
            {"label": "บริษัทประกันภัย", "icon": "umbrella", "ready": True, "slug": "insurance"},
            {"label": "ร้านซ่อม/อู่",    "icon": "wrench",   "ready": True, "slug": "repairshop"},
        ],
    },
    {
        "title": "ข้อมูลรถ & สต็อก",
        "icon": "car",
        "cards": [
            {"label": "ข้อมูลเกี่ยวกับรถ", "icon": "car",     "ready": True, "slug": "carbrand"},
            {"label": "สถานะของรถ",     "icon": "tag",      "ready": True, "ref": "carstatus"},
            {"label": "รายการของแถม",   "icon": "gift",     "ready": True, "slug": "giveaway"},
            {"label": "คลังอะไหล่",      "icon": "package",  "ready": True, "url": "part_list"},
        ],
    },
]


def _master_cfg(slug):
    cfg = MASTER_REGISTRY.get(slug)
    if not cfg:
        raise Http404("ไม่พบหมวดตั้งค่านี้")
    return cfg


@role_required(roles.can_manage_settings)
def settings_hub(request):
    return render(request, "settings_hub.html", {"groups": SETTINGS_GROUPS})


@role_required(roles.can_manage_settings)
def site_settings(request):
    """ตั้งค่าเว็บ: โลโก้ + ข้อมูลบริษัท (singleton) — แก้ผ่านหน้าเว็บ ไม่ต้องแตะโค้ด"""
    obj = SiteSetting.load()
    if request.method == "POST":
        form = SiteSettingForm(request.POST, request.FILES, instance=obj)
        if form.is_valid():
            form.save()
            messages.success(request, "บันทึกตั้งค่าเว็บแล้ว")
            return redirect("site_settings")
    else:
        form = SiteSettingForm(instance=obj)
    return render(request, "site_settings.html", {"form": form, "obj": obj})


@role_required(roles.can_manage_settings)
def master_list(request, slug):
    cfg = _master_cfg(slug)
    return render(request, "master_list.html", {
        "slug": slug, "cfg": cfg, "show_phone": cfg.get("phone", True),
        "items": cfg["model"].objects.all(),
    })


@role_required(roles.can_manage_settings)
def master_create(request, slug):
    cfg = _master_cfg(slug)
    Form = modelform_factory(cfg["model"], fields=_master_fields(cfg))
    if request.method == "POST":
        form = Form(request.POST)
        if form.is_valid():
            form.save()
            return redirect("master_list", slug=slug)
    else:
        form = Form()
    return render(request, "master_form.html",
                  {"slug": slug, "cfg": cfg, "form": form, "mode": "create",
                   "show_phone": cfg.get("phone", True)})


@role_required(roles.can_manage_settings)
def master_edit(request, slug, pk):
    cfg = _master_cfg(slug)
    obj = get_object_or_404(cfg["model"], pk=pk)
    Form = modelform_factory(cfg["model"], fields=_master_fields(cfg))
    if request.method == "POST":
        form = Form(request.POST, instance=obj)
        if form.is_valid():
            form.save()
            return redirect("master_list", slug=slug)
    else:
        form = Form(instance=obj)
    return render(request, "master_form.html",
                  {"slug": slug, "cfg": cfg, "form": form, "mode": "edit",
                   "show_phone": cfg.get("phone", True)})


@role_required(roles.can_manage_settings)
def master_delete(request, slug, pk):
    cfg = _master_cfg(slug)
    obj = get_object_or_404(cfg["model"], pk=pk)
    if request.method == "POST":
        obj.delete()
    return redirect("master_list", slug=slug)


@role_required(roles.can_manage_settings)
def settings_reference(request, slug):
    """หมวดอ้างอิงแบบอ่านอย่างเดียว (สถานะรถ — กำหนดในระบบ)"""
    cfg = REFERENCE_REGISTRY.get(slug)
    if not cfg:
        raise Http404("ไม่พบหมวดอ้างอิงนี้")
    rows = [(k, n) for k, n in cfg["choices"] if k]
    return render(request, "settings_reference.html", {"cfg": cfg, "rows": rows})


# ===== สาขา (DB-driven CRUD) =====
@role_required(roles.can_manage_settings)
def branch_list(request):
    return render(request, "branch_list.html", {"branches": Branch.objects.all()})


@role_required(roles.can_manage_settings)
def branch_create(request):
    if request.method == "POST":
        form = BranchForm(request.POST)
        if form.is_valid():
            b = form.save()
            messages.success(request, f"เพิ่มสาขา {b.code} · {b.name} แล้ว")
            return redirect("branch_list")
    else:
        form = BranchForm()
    return render(request, "branch_form.html", {"form": form, "mode": "create"})


@role_required(roles.can_manage_settings)
def branch_edit(request, pk):
    obj = get_object_or_404(Branch, pk=pk)
    if request.method == "POST":
        form = BranchForm(request.POST, instance=obj)
        if form.is_valid():
            b = form.save()
            messages.success(request, f"บันทึกสาขา {b.code} แล้ว")
            return redirect("branch_list")
    else:
        form = BranchForm(instance=obj)
    return render(request, "branch_form.html", {"form": form, "mode": "edit", "obj": obj})


@role_required(roles.can_manage_settings)
def branch_delete(request, pk):
    obj = get_object_or_404(Branch, pk=pk)
    if request.method == "POST":
        # กันลบถ้ามีรถผูกสาขานี้ (รหัสรถสร้างไปแล้ว) — ปิดใช้งานแทน
        if Car.objects.filter(branch=obj.code).exists():
            obj.active = False
            obj.save()
            messages.warning(request, f"สาขา {obj.code} มีรถใช้อยู่ — ปิดใช้งานแทนการลบ")
        else:
            obj.delete()
            messages.success(request, f"ลบสาขา {obj.code} แล้ว")
    return redirect("branch_list")


@login_required
def qr_png(request, code):
    """รูป QR (PNG) ชี้ไปหน้า /scan/<code>/"""
    car = get_object_or_404(Car, code=code)
    img = qrcode.make(car.qr_url)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return HttpResponse(buf.getvalue(), content_type="image/png")


# =========================================================
#  API (DRF)
# =========================================================
@api_view(["GET"])
def api_car_list(request):
    qs = Car.objects.all()
    branch = request.GET.get("branch")
    stage = request.GET.get("stage")
    status_f = request.GET.get("status")
    if branch:
        qs = qs.filter(branch=branch)
    if stage:
        qs = qs.filter(stage=stage)
    if status_f:
        qs = qs.filter(status=status_f)
    return Response(CarSerializer(qs, many=True).data)


@api_view(["GET"])
def api_car_detail(request, code):
    car = get_object_or_404(Car, code=code)
    return Response(CarDetailSerializer(car).data)


@api_view(["POST"])
def api_car_scan(request, code):
    # ต้องล็อกอิน
    if not request.user.is_authenticated:
        return Response({"detail": "ต้องเข้าสู่ระบบ"}, status=status.HTTP_403_FORBIDDEN)

    car = get_object_or_404(Car, code=code)
    s = ScanInputSerializer(data=request.data)
    s.is_valid(raise_exception=True)
    data = s.validated_data

    # บทบาทต้องมีสิทธิ์เปลี่ยนเป็นสเตจนี้
    if not roles.can_set_stage(request.user, data["stage"]):
        return Response({"detail": "บทบาทของคุณไม่มีสิทธิ์เปลี่ยนเป็นสเตจนี้"},
                        status=status.HTTP_403_FORBIDDEN)

    # บันทึกผู้ทำจาก user ที่ล็อกอินอัตโนมัติ
    actor = _actor(request.user)
    log, should_notify = car.change_stage(
        new_stage=data["stage"],
        worker_name=actor,
        note=data.get("note", ""),
    )
    if should_notify:
        notify_stage_change(car, worker_name=actor)

    return Response({
        "ok": True,
        "car": CarSerializer(car).data,
        "log_id": log.id,
        "notified": should_notify,
    })


@api_view(["POST"])
def api_car_new(request):
    s = CarCreateSerializer(data=request.data)
    s.is_valid(raise_exception=True)
    car = s.save()
    return Response({
        "ok": True,
        "code": car.code,
        "qr_url": car.qr_url,
        "qr_png": f"{request.build_absolute_uri('/')[:-1]}/qr/{car.code}.png",
        "car": CarSerializer(car).data,
    }, status=status.HTTP_201_CREATED)
