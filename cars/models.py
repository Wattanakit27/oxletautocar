"""
โมเดลหลัก: Car, ScanLog, Cost
- Car.save() gen Car Code อัตโนมัติ (CB-0001 / SP-0001) ด้วย select_for_update กัน race
- เปลี่ยนสเตปด้วย Car.change_stage() -> บันทึก stage_since, ตั้ง frontline_at, log
- T2L = frontline_at - date_in (คิดตอนเข้า show)
"""
from datetime import timedelta

from django.contrib.auth.models import User
from django.db import models, transaction
from django.db.models import Max
from django.db.models.signals import post_save
from django.dispatch import receiver
from django.utils import timezone

from . import constants as C


class Car(models.Model):
    code = models.CharField("รหัสรถ", max_length=12, primary_key=True, editable=False)
    branch = models.CharField("สาขา", max_length=4, default=C.DEFAULT_BRANCH)

    plate = models.CharField("ทะเบียน", max_length=20, blank=True)
    vin = models.CharField("เลขตัวถัง (VIN)", max_length=30, blank=True)
    brand = models.CharField("ยี่ห้อ", max_length=40, blank=True)
    model = models.CharField("รุ่น", max_length=60, blank=True)
    year = models.PositiveIntegerField("ปี", null=True, blank=True)
    color = models.CharField("สี", max_length=30, blank=True)
    km = models.PositiveIntegerField("เลขไมล์", null=True, blank=True)

    category = models.CharField("ประเภทรถ", max_length=12, choices=C.CATEGORY_CHOICES, blank=True)
    source = models.CharField("แหล่งที่มา", max_length=12, choices=C.SOURCE_CHOICES, blank=True)
    parking_zone = models.CharField("จุดจอด/โซน", max_length=40, blank=True)

    stage = models.CharField("สเตป", max_length=20, choices=C.STAGE_CHOICES, default=C.STAGE_KEYS[0])
    stage_since = models.DateTimeField("เข้าสเตปเมื่อ", default=timezone.now)
    date_in = models.DateTimeField("วันรับเข้า", default=timezone.now)
    frontline_at = models.DateTimeField("ขึ้นหน้าร้านเมื่อ", null=True, blank=True)

    cost_buy = models.DecimalField("ราคาทุนรถ", max_digits=12, decimal_places=2, default=0)
    intake_cost = models.DecimalField("ค่าใช้จ่ายแรกเข้า", max_digits=12, decimal_places=2, default=0)
    cost_recon = models.DecimalField("ค่าทำ (รวม)", max_digits=12, decimal_places=2, default=0)
    price_sell = models.DecimalField("ราคาตั้งขาย", max_digits=12, decimal_places=2, default=0)
    price_final = models.DecimalField("ราคาขายจริง", max_digits=12, decimal_places=2, default=0)

    status = models.CharField("สถานะ", max_length=10, choices=C.STATUS_CHOICES, default="active")
    photo = models.ImageField("รูปรถ", upload_to="cars/%Y/%m/", null=True, blank=True)

    # อุปกรณ์ติดรถ (เช็กลิสต์)
    equip_spare_key = models.BooleanField("กุญแจสำรอง", default=False)
    equip_spare_tire = models.BooleanField("ยางอะไหล่", default=False)
    equip_manual = models.BooleanField("คู่มือการใช้งาน", default=False)
    equip_jack = models.BooleanField("แม่แรง", default=False)
    equipment = models.JSONField("ออปชั่น/อุปกรณ์ในรถ", default=list, blank=True)

    # เอกสารแนบ
    doc_registration = models.FileField("เล่มทะเบียน", upload_to="docs/%Y/%m/", null=True, blank=True)
    doc_contract = models.FileField("สัญญาซื้อขาย", upload_to="docs/%Y/%m/", null=True, blank=True)

    # ----- สเปกรถ (รายละเอียดเชิงลึก) -----
    name = models.CharField("ชื่อรถ", max_length=120, blank=True)
    generation = models.CharField("โฉมรถยนต์", max_length=60, blank=True)
    variant = models.CharField("รุ่นย่อย", max_length=60, blank=True)
    engine_no = models.CharField("เลขเครื่องยนต์", max_length=40, blank=True)
    engine_brand = models.CharField("ยี่ห้อเครื่องยนต์", max_length=40, blank=True)
    engine_size = models.CharField("ขนาดเครื่องยนต์ (cc)", max_length=20, blank=True)
    gas_tank_no = models.CharField("เลขถังแก๊ส", max_length=40, blank=True)
    weight = models.CharField("น้ำหนักรถ", max_length=20, blank=True)
    transmission = models.CharField("ระบบเกียร์", max_length=12, choices=C.TRANSMISSION_CHOICES, blank=True)
    drivetrain = models.CharField("ระบบขับเคลื่อน", max_length=8, choices=C.DRIVETRAIN_CHOICES, blank=True)
    fuel_type = models.CharField("ประเภทเครื่องยนต์", max_length=12, choices=C.FUEL_CHOICES, blank=True)
    seat_type = models.CharField("เบาะ", max_length=14, choices=C.SEAT_CHOICES, blank=True)
    body_style = models.CharField("ลักษณะตัวถัง", max_length=16, choices=C.BODY_STYLE_CHOICES, blank=True)

    # ----- ภาษี / จดทะเบียน -----
    registered_date = models.DateField("วันที่จดทะเบียน", null=True, blank=True)
    tax_due_date = models.DateField("วันที่ต่อภาษีรถยนต์", null=True, blank=True)
    tax_per_year = models.DecimalField("ราคาภาษีรถยนต์/ปี", max_digits=10, decimal_places=2, default=0)

    # ----- ข้อมูลผู้ขาย (ซื้อรถเข้าจากใคร) -----
    seller_name = models.CharField("ซื้อจาก", max_length=120, blank=True)
    seller_phone = models.CharField("หมายเลขโทรศัพท์ผู้ขาย", max_length=30, blank=True)
    seller_id = models.CharField("เลขบัตรประชาชน/ทะเบียนพาณิชย์", max_length=30, blank=True)
    seller_address = models.TextField("ที่อยู่ผู้ขาย", blank=True)

    # ----- ไฟแนนซ์ / เล่ม -----
    finance_company = models.ForeignKey(
        "FinanceCompany", verbose_name="บริษัท/ไฟแนนซ์", null=True, blank=True,
        on_delete=models.SET_NULL, related_name="cars")
    finance_period = models.CharField("ระยะเวลา", max_length=40, blank=True)
    book_status = models.CharField("สถานะรอเล่ม", max_length=14, choices=C.BOOK_STATUS_CHOICES, blank=True)
    include_sales_tax = models.BooleanField("เพิ่มภาษีขายในราคานี้", default=False)

    note = models.TextField("หมายเหตุ", blank=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "รถ"
        verbose_name_plural = "รถ"
        ordering = ["-date_in"]

    def __str__(self):
        return f"{self.code} {self.brand} {self.model}".strip()

    # ----- gen Car Code -----
    @staticmethod
    def _next_code(branch):
        """หาเลขลำดับถัดไปของสาขา -> CB-0001 (เรียกใน transaction + select_for_update)"""
        prefix = (branch or C.DEFAULT_BRANCH).strip().upper()
        last = (
            Car.objects.select_for_update()
            .filter(code__startswith=f"{prefix}-")
            .aggregate(m=Max("code"))["m"]
        )
        seq = int(last.split("-")[1]) + 1 if last else 1
        return f"{prefix}-{seq:04d}"

    def save(self, *args, **kwargs):
        if not (self.name or "").strip():
            self.name = " ".join(str(x) for x in [self.brand, self.model, self.year] if x).strip()
        if not self.code:
            with transaction.atomic():
                self.code = self._next_code(self.branch)
                super().save(*args, **kwargs)
            return
        super().save(*args, **kwargs)

    def migrate_to_branch(self, new_branch):
        """ย้ายสาขา + ออกรหัสรถใหม่ตาม prefix สาขาใหม่ (เช่น CB-0003 -> SP-00xx)
        ย้าย FK ที่อ้างถึงรถทั้งหมด (ScanLog/Cost/Sale/รูป/บัญชี/หนี้/ส่งซ่อม) ใน transaction เดียว
        คืน code ใหม่ · เรียกเฉพาะตอนสาขาเปลี่ยนจริง"""
        new_prefix = (new_branch or C.DEFAULT_BRANCH).strip().upper()
        old_code = self.code
        with transaction.atomic():
            new_code = self._next_code(new_prefix)
            self.branch = new_prefix
            self.code = new_code
            models.Model.save(self, force_insert=True)        # สร้างแถวรหัสใหม่ (ไม่ผ่าน save() override)
            for rel in self._meta.related_objects:            # ย้าย FK ทุกตารางที่ชี้มาที่รถ
                attr = rel.field.attname                      # เช่น "car_id"
                rel.related_model.objects.filter(**{attr: old_code}).update(**{attr: new_code})
            Car.objects.filter(code=old_code).delete()        # ลบแถวรหัสเก่า (ไม่มีลูกแล้ว)
        return new_code

    # ----- เปลี่ยนสเตป -----
    def change_stage(self, new_stage, worker_name="", worker_id="", note="", photo=None):
        """เปลี่ยนสเตป + บันทึก ScanLog + ตั้ง frontline_at + คืน (log, should_notify)"""
        now = timezone.now()
        self.stage = new_stage
        self.stage_since = now

        if new_stage == C.FRONTLINE_STAGE and not self.frontline_at:
            self.frontline_at = now
        if new_stage == "sold":
            self.status = "sold"

        self.save()

        log = ScanLog.objects.create(
            car=self,
            stage=new_stage,
            worker_name=worker_name,
            worker_id=worker_id,
            note=note,
            photo=photo,
        )
        return log, new_stage in C.STAGE_NOTIFY

    # ----- computed -----
    @property
    def days_in_stage(self):
        return (timezone.now() - self.stage_since).days

    @property
    def t2l(self):
        """Time-to-Line (วัน): date_in -> frontline_at ; None ถ้ายังไม่ขึ้นหน้าร้าน"""
        if not self.frontline_at:
            return None
        delta = self.frontline_at - self.date_in
        return round(delta.total_seconds() / 86400, 1)

    @property
    def t2l_done(self):
        return self.frontline_at is not None

    @property
    def equipment_display(self):
        """รายการอุปกรณ์ทั้งหมด + มี/ไม่มี -> [(name, has_bool), ...]"""
        have = set(self.equipment or [])
        return [(name, key in have) for key, name in C.EQUIPMENT_CHOICES]

    @property
    def equipment_count(self):
        have = set(self.equipment or [])
        return sum(1 for key, _ in C.EQUIPMENT_CHOICES if key in have)

    @property
    def branch_name(self):
        return branch_name(self.branch)

    @property
    def flag(self):
        """ok / amber / red ตามจำนวนวันค้างสเตป (รถที่ขายแล้วถือว่า ok)"""
        if self.status == "sold" or self.stage in ("sold", "reserve", "show"):
            return "ok"
        d = self.days_in_stage
        if d > C.STUCK_RED_DAYS:
            return "red"
        if d >= C.STUCK_AMBER_DAYS:
            return "amber"
        return "ok"

    @property
    def profit_est(self):
        """กำไรประมาณ = (ขายจริงหรือตั้งขาย) - ทุน - ค่าใช้จ่ายแรกเข้า - ค่าทำ"""
        sell = self.price_final or self.price_sell
        return sell - self.cost_buy - self.intake_cost - self.cost_recon

    # ----- บัญชีระดับสูง: รายรับ-รายจ่ายเพิ่มเติม + หนี้ -----
    @property
    def ledger_income(self):
        """รวมรายรับอื่น ๆ (LedgerEntry kind=income)"""
        return self.ledger.filter(kind="income").aggregate(s=models.Sum("amount"))["s"] or 0

    @property
    def ledger_expense(self):
        """รวมรายจ่ายอื่น ๆ (ภาษี/พ.ร.บ./คอม/อื่น ๆ — ไม่รวมค่าทำใน Cost)"""
        return self.ledger.filter(kind="expense").aggregate(s=models.Sum("amount"))["s"] or 0

    @property
    def debt_outstanding(self):
        """หนี้คงค้างรวม = Σ(รวมทั้งสิ้น − ชำระแล้ว)"""
        agg = self.debts.aggregate(t=models.Sum("total"), p=models.Sum("paid"))
        return (agg["t"] or 0) - (agg["p"] or 0)

    @property
    def cost_total(self):
        """ต้นทุนรวมทุกก้อน = ทุน + แรกเข้า + ค่าทำ + รายจ่ายอื่น ๆ"""
        return self.cost_buy + self.intake_cost + self.cost_recon + self.ledger_expense

    @property
    def profit_net(self):
        """กำไรสุทธิ = (ขายจริง/ตั้งขาย) + รายรับอื่น − ต้นทุนรวมทุกก้อน"""
        sell = self.price_final or self.price_sell
        return sell + self.ledger_income - self.cost_total

    @property
    def stage_name(self):
        return C.STAGE_NAME.get(self.stage, self.stage)

    @property
    def stage_icon(self):
        return C.STAGE_ICON.get(self.stage, "•")

    @property
    def stage_index(self):
        return C.STAGE_ORDER.get(self.stage, 0)

    @property
    def qr_url(self):
        """URL ปลายทางที่ QR ชี้ไป (หน้าสแกน)"""
        from django.conf import settings
        return f"{settings.SITE_URL}/scan/{self.code}/"

    @property
    def cover(self):
        """รูปหน้าปก = รูปแรกในแกลเลอรี (fallback: ฟิลด์ photo เดิม)"""
        first = self.photos.first()
        if first:
            return first.image
        return self.photo or None


class CarPhoto(models.Model):
    """รูปรถ (หลายรูปต่อคัน) — เรียงตามลำดับเพิ่ม"""
    car = models.ForeignKey(Car, on_delete=models.CASCADE, related_name="photos", verbose_name="รถ")
    image = models.ImageField("รูป", upload_to="cars/%Y/%m/")
    created_at = models.DateTimeField("เวลา", auto_now_add=True)

    class Meta:
        verbose_name = "รูปรถ"
        verbose_name_plural = "รูปรถ"
        ordering = ["created_at", "id"]

    def __str__(self):
        return f"{self.car_id} #{self.pk}"


class ScanLog(models.Model):
    car = models.ForeignKey(Car, on_delete=models.CASCADE, related_name="logs", verbose_name="รถ")
    stage = models.CharField("สเตป", max_length=20, choices=C.STAGE_CHOICES)
    worker_name = models.CharField("ผู้สแกน", max_length=80, blank=True)
    worker_id = models.CharField("LINE userId", max_length=64, blank=True)
    photo = models.ImageField("รูป", upload_to="scans/%Y/%m/", null=True, blank=True)
    note = models.TextField("หมายเหตุ", blank=True)
    created_at = models.DateTimeField("เวลา", auto_now_add=True)

    class Meta:
        verbose_name = "ประวัติการสแกน"
        verbose_name_plural = "ประวัติการสแกน"
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.car_id} -> {self.stage} @ {self.created_at:%Y-%m-%d %H:%M}"

    @property
    def stage_name(self):
        return C.STAGE_NAME.get(self.stage, self.stage)

    @property
    def stage_icon(self):
        return C.STAGE_ICON.get(self.stage, "•")


class ScanMedia(models.Model):
    """รูป/วิดีโอแนบกับการสแกน 1 ครั้ง (หลายไฟล์ได้)"""
    VIDEO_EXT = (".mp4", ".mov", ".webm", ".avi", ".mkv", ".m4v", ".3gp", ".ogv")
    KIND_CHOICES = [("image", "รูป"), ("video", "วิดีโอ")]

    log = models.ForeignKey(ScanLog, on_delete=models.CASCADE, related_name="media", verbose_name="ประวัติ")
    file = models.FileField("ไฟล์", upload_to="scans/%Y/%m/")
    kind = models.CharField("ชนิด", max_length=8, choices=KIND_CHOICES, default="image")
    created_at = models.DateTimeField("เวลา", auto_now_add=True)

    class Meta:
        verbose_name = "ไฟล์แนบการสแกน"
        verbose_name_plural = "ไฟล์แนบการสแกน"
        ordering = ["id"]

    def save(self, *args, **kwargs):
        name = (self.file.name or "").lower()
        self.kind = "video" if name.endswith(self.VIDEO_EXT) else "image"
        super().save(*args, **kwargs)

    @property
    def is_video(self):
        return self.kind == "video"


class Cost(models.Model):
    car = models.ForeignKey(Car, on_delete=models.CASCADE, related_name="costs", verbose_name="รถ")
    type = models.CharField("ประเภท", max_length=12, choices=C.COST_TYPE_CHOICES, default="part")
    detail = models.CharField("รายละเอียด", max_length=255, blank=True)
    amount = models.DecimalField("จำนวนเงิน", max_digits=12, decimal_places=2, default=0)
    vendor = models.CharField("ผู้ขาย/อู่", max_length=120, blank=True)
    approved_by = models.CharField("อนุมัติโดย", max_length=80, blank=True)
    created_at = models.DateTimeField("เวลา", auto_now_add=True)

    class Meta:
        verbose_name = "ค่าใช้จ่าย"
        verbose_name_plural = "ค่าใช้จ่าย"
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.car_id} {self.get_type_display()} {self.amount:,.0f}"

    def save(self, *args, **kwargs):
        super().save(*args, **kwargs)
        self._recalc_car_recon()

    def delete(self, *args, **kwargs):
        car = self.car
        super().delete(*args, **kwargs)
        self._recalc_car_recon(car=car)

    def _recalc_car_recon(self, car=None):
        car = car or self.car
        total = car.costs.aggregate(s=models.Sum("amount"))["s"] or 0
        if car.cost_recon != total:
            car.cost_recon = total
            car.save(update_fields=["cost_recon", "updated_at"])


class Sale(models.Model):
    """การจอง/ขายต่อคัน — เก็บลูกค้า, เซลล์, ราคาขายจริง, สถานะการจอง
    (หลายรายการ/คันได้: เคสปฏิเสธหลายคนแล้วมีคนจองสำเร็จ)"""
    car = models.ForeignKey(Car, on_delete=models.CASCADE, related_name="sales", verbose_name="รถ")
    customer = models.ForeignKey(
        "Customer", on_delete=models.SET_NULL, null=True, blank=True,
        related_name="sales", verbose_name="ลูกค้า (อ้างอิง)",
    )
    customer_name = models.CharField("ชื่อลูกค้า", max_length=120)
    customer_phone = models.CharField("เบอร์โทร", max_length=30, blank=True)
    salesperson = models.ForeignKey(
        "auth.User", on_delete=models.SET_NULL, null=True, blank=True,
        related_name="sales", verbose_name="เซลล์ผู้ดูแล",
    )
    status = models.CharField("สถานะ", max_length=12, choices=C.SALE_STATUS_CHOICES, default="booking")
    deposit = models.DecimalField("เงินจอง/มัดจำ", max_digits=12, decimal_places=2, default=0)
    price_final = models.DecimalField("ราคาขายจริง", max_digits=12, decimal_places=2, default=0)
    note = models.TextField("หมายเหตุ", blank=True)
    created_at = models.DateTimeField("เวลา", auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "การจอง/ขาย"
        verbose_name_plural = "การจอง/ขาย"
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.car_id} · {self.customer_name} ({self.get_status_display()})"

    @property
    def status_name(self):
        return C.SALE_STATUS_NAME.get(self.status, self.status)

    @property
    def status_color(self):
        return C.SALE_STATUS_COLOR.get(self.status, "mut")


class LedgerEntry(models.Model):
    """รายรับ-รายจ่ายเพิ่มเติมต่อคัน (ภาษี/พ.ร.บ./คอมมิชชั่น/รายรับอื่น)
    — แยกจาก Cost ที่เก็บเฉพาะ 'ค่าทำ' (recon)"""
    car = models.ForeignKey(Car, on_delete=models.CASCADE, related_name="ledger", verbose_name="รถ")
    kind = models.CharField("ชนิด", max_length=8, choices=C.LEDGER_KIND_CHOICES, default="expense")
    category = models.CharField("หมวด", max_length=16, choices=C.LEDGER_CATEGORY_CHOICES)
    detail = models.CharField("รายละเอียด", max_length=255, blank=True)
    amount = models.DecimalField("จำนวนเงิน", max_digits=12, decimal_places=2, default=0)
    receipt = models.FileField("เอกสารแนบ", upload_to="ledger/%Y/%m/", null=True, blank=True)
    created_by = models.ForeignKey(
        "auth.User", on_delete=models.SET_NULL, null=True, blank=True,
        related_name="ledger_entries", verbose_name="ผู้ทำรายการ",
    )
    created_at = models.DateTimeField("เวลา", auto_now_add=True)

    class Meta:
        verbose_name = "รายการบัญชี"
        verbose_name_plural = "รายการบัญชี"
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.car_id} {self.get_category_display()} {self.amount:,.0f}"

    def save(self, *args, **kwargs):
        # ตั้ง kind ให้ตรงกับหมวดอัตโนมัติ (กันกรอกผิดข้าง)
        self.kind = C.LEDGER_CATEGORY_KIND.get(self.category, self.kind)
        super().save(*args, **kwargs)


class Debt(models.Model):
    """บัญชีหนี้ต่อคัน — ยอดรวม vs ชำระแล้ว -> คงค้าง"""
    car = models.ForeignKey(Car, on_delete=models.CASCADE, related_name="debts", verbose_name="รถ")
    topic = models.CharField("หัวข้อ", max_length=120)
    total = models.DecimalField("รวมทั้งสิ้น", max_digits=12, decimal_places=2, default=0)
    paid = models.DecimalField("ชำระแล้ว", max_digits=12, decimal_places=2, default=0)
    note = models.CharField("รายละเอียด", max_length=255, blank=True)
    created_by = models.ForeignKey(
        "auth.User", on_delete=models.SET_NULL, null=True, blank=True,
        related_name="debts", verbose_name="ผู้ทำรายการ",
    )
    created_at = models.DateTimeField("เวลา", auto_now_add=True)

    class Meta:
        verbose_name = "บัญชีหนี้"
        verbose_name_plural = "บัญชีหนี้"
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.car_id} {self.topic} ค้าง {self.outstanding:,.0f}"

    @property
    def outstanding(self):
        """ค้างชำระ = รวมทั้งสิ้น − ชำระแล้ว"""
        return self.total - self.paid


class MasterBase(models.Model):
    """ฐานข้อมูลตั้งค่าหลังบ้านแบบง่าย (ชื่อ + เบอร์ + โน้ต + เปิดใช้งาน) — reuse ได้หลายตัว"""
    name = models.CharField("ชื่อ", max_length=120)
    phone = models.CharField("เบอร์โทร", max_length=40, blank=True)
    note = models.CharField("รายละเอียด", max_length=255, blank=True)
    active = models.BooleanField("เปิดใช้งาน", default=True)
    created_at = models.DateTimeField("เวลา", auto_now_add=True)

    class Meta:
        abstract = True
        ordering = ["name"]

    def __str__(self):
        return self.name


class Customer(models.Model):
    """ลูกค้า — รวมจากใบจอง/ขาย (Sale.customer ผูกอัตโนมัติ) เพื่อดูประวัติซื้อต่อคน"""
    name = models.CharField("ชื่อลูกค้า", max_length=120)
    phone = models.CharField("เบอร์โทร", max_length=30, blank=True)
    address = models.CharField("ที่อยู่", max_length=255, blank=True)
    note = models.CharField("หมายเหตุ", max_length=255, blank=True)
    created_at = models.DateTimeField("เวลา", auto_now_add=True)

    class Meta:
        verbose_name = "ลูกค้า"
        verbose_name_plural = "ลูกค้า"
        ordering = ["name"]

    def __str__(self):
        return self.name


class SubletJob(models.Model):
    """งานส่งซ่อมอู่นอก/ร้านสี — ติดตามสถานะ + วันครบกำหนด + ค่าซ่อม
    เมื่อ 'รับกลับแล้ว' + มีค่าซ่อม -> ไหลเข้า Cost ของรถอัตโนมัติ (ผ่าน cost_record)"""
    car = models.ForeignKey(Car, on_delete=models.CASCADE, related_name="sublet_jobs", verbose_name="รถ")
    shop = models.CharField("ร้าน/อู่", max_length=120, blank=True)
    job_type = models.CharField("ประเภทงาน", max_length=12, choices=C.SUBLET_TYPE_CHOICES, default="repair")
    detail = models.CharField("รายละเอียดงาน", max_length=255, blank=True)
    status = models.CharField("สถานะ", max_length=12, choices=C.SUBLET_STATUS_CHOICES, default="sent")
    cost = models.DecimalField("ค่าซ่อม", max_digits=12, decimal_places=2, default=0)
    sent_date = models.DateField("วันส่งซ่อม", null=True, blank=True)
    due_date = models.DateField("กำหนดเสร็จ", null=True, blank=True)
    returned_date = models.DateField("วันรับกลับ", null=True, blank=True)
    note = models.CharField("หมายเหตุ", max_length=255, blank=True)
    cost_record = models.OneToOneField(
        "Cost", on_delete=models.SET_NULL, null=True, blank=True,
        related_name="sublet_job", verbose_name="ค่าใช้จ่ายที่ผูก",
    )
    created_by = models.ForeignKey(
        "auth.User", on_delete=models.SET_NULL, null=True, blank=True,
        related_name="sublet_jobs", verbose_name="ผู้ทำรายการ",
    )
    created_at = models.DateTimeField("เวลา", auto_now_add=True)

    class Meta:
        verbose_name = "งานส่งซ่อม"
        verbose_name_plural = "งานส่งซ่อม"
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.car_id} · {self.get_job_type_display()} ({self.get_status_display()})"

    @property
    def status_name(self):
        return C.SUBLET_STATUS_NAME.get(self.status, self.status)

    @property
    def status_color(self):
        return C.SUBLET_STATUS_COLOR.get(self.status, "mut")

    @property
    def overdue(self):
        """เกินกำหนดเสร็จ (ยังไม่ปิดงาน)"""
        if self.status in C.SUBLET_CLOSED_STATUSES or not self.due_date:
            return False
        return self.due_date < timezone.localdate()


class PartCategory(models.Model):
    """หมวดหมู่อะไหล่ (master) — ใช้เป็น dropdown ในฟอร์มอะไหล่"""
    name = models.CharField("ชื่อหมวดหมู่", max_length=80)
    active = models.BooleanField("เปิดใช้งาน", default=True)
    created_at = models.DateTimeField("เวลา", auto_now_add=True)

    class Meta:
        verbose_name = "หมวดหมู่อะไหล่"
        verbose_name_plural = "หมวดหมู่อะไหล่"
        ordering = ["name"]

    def __str__(self):
        return self.name


class Part(models.Model):
    """อะไหล่ในคลัง — stock คำนวณจาก StockMovement (รับเข้า − เบิก)"""
    code = models.CharField("รหัส/SKU", max_length=40, blank=True)
    name = models.CharField("ชื่ออะไหล่", max_length=150)
    branch = models.CharField("สาขา", max_length=4, blank=True)
    category = models.ForeignKey(
        PartCategory, on_delete=models.SET_NULL, null=True, blank=True,
        related_name="parts", verbose_name="หมวดหมู่",
    )
    unit = models.CharField("หน่วย", max_length=20, default="ชิ้น")
    cost_price = models.DecimalField("ราคาทุน/หน่วย", max_digits=12, decimal_places=2, default=0)
    stock = models.IntegerField("คงเหลือ", default=0)               # คำนวณอัตโนมัติ
    reorder_level = models.PositiveIntegerField("จุดเตือนสต็อก", default=0)
    note = models.CharField("หมายเหตุ", max_length=255, blank=True)
    active = models.BooleanField("เปิดใช้งาน", default=True)
    created_at = models.DateTimeField("เวลา", auto_now_add=True)

    class Meta:
        verbose_name = "อะไหล่"
        verbose_name_plural = "อะไหล่"
        ordering = ["name"]

    def __str__(self):
        return f"{self.name}".strip()

    @property
    def branch_name(self):
        return branch_name(self.branch)

    @property
    def low_stock(self):
        """ต่ำกว่า/เท่าจุดเตือน (เฉพาะที่ตั้งจุดเตือนไว้)"""
        return self.reorder_level > 0 and self.stock <= self.reorder_level

    @property
    def stock_value(self):
        """มูลค่าสต็อกคงเหลือ = คงเหลือ × ราคาทุน"""
        return self.stock * self.cost_price

    @property
    def cover(self):
        """รูปหน้าปก = รูปแรก"""
        first = self.photos.first()
        return first.image if first else None


class PartPhoto(models.Model):
    """รูปอะไหล่ (หลายรูปต่อชิ้น) — เรียงตามลำดับเพิ่ม"""
    part = models.ForeignKey(Part, on_delete=models.CASCADE, related_name="photos", verbose_name="อะไหล่")
    image = models.ImageField("รูป", upload_to="parts/%Y/%m/")
    created_at = models.DateTimeField("เวลา", auto_now_add=True)

    class Meta:
        verbose_name = "รูปอะไหล่"
        verbose_name_plural = "รูปอะไหล่"
        ordering = ["created_at", "id"]

    def __str__(self):
        return f"{self.part_id} #{self.pk}"


class StockMovement(models.Model):
    """การเคลื่อนไหวสต็อกอะไหล่ — รับเข้า (in) / เบิก-จ่าย (out)"""
    KIND_CHOICES = [("in", "รับเข้า"), ("out", "เบิก/จ่าย")]
    part = models.ForeignKey(Part, on_delete=models.CASCADE, related_name="movements", verbose_name="อะไหล่")
    kind = models.CharField("ประเภท", max_length=4, choices=KIND_CHOICES, default="in")
    qty = models.PositiveIntegerField("จำนวน", default=1)
    car = models.ForeignKey(
        Car, on_delete=models.SET_NULL, null=True, blank=True,
        related_name="part_uses", verbose_name="เบิกใช้กับรถ",
    )
    note = models.CharField("หมายเหตุ", max_length=255, blank=True)
    created_by = models.ForeignKey(
        "auth.User", on_delete=models.SET_NULL, null=True, blank=True,
        related_name="stock_moves", verbose_name="ผู้ทำรายการ",
    )
    created_at = models.DateTimeField("เวลา", auto_now_add=True)

    class Meta:
        verbose_name = "ความเคลื่อนไหวสต็อก"
        verbose_name_plural = "ความเคลื่อนไหวสต็อก"
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.part_id} {self.get_kind_display()} {self.qty}"

    def save(self, *args, **kwargs):
        super().save(*args, **kwargs)
        self._recalc_stock()

    def delete(self, *args, **kwargs):
        part = self.part
        super().delete(*args, **kwargs)
        self._recalc_stock(part=part)

    def _recalc_stock(self, part=None):
        part = part or self.part
        agg = part.movements.aggregate(
            i=models.Sum("qty", filter=models.Q(kind="in")),
            o=models.Sum("qty", filter=models.Q(kind="out")),
        )
        new_stock = (agg["i"] or 0) - (agg["o"] or 0)
        if part.stock != new_stock:
            part.stock = new_stock
            part.save(update_fields=["stock"])


class FinanceCompany(MasterBase):
    class Meta(MasterBase.Meta):
        verbose_name = "บริษัทไฟแนนซ์"
        verbose_name_plural = "บริษัทไฟแนนซ์"


class InsuranceCompany(MasterBase):
    class Meta(MasterBase.Meta):
        verbose_name = "บริษัทประกันภัย"
        verbose_name_plural = "บริษัทประกันภัย"


class RepairShop(MasterBase):
    class Meta(MasterBase.Meta):
        verbose_name = "ร้านซ่อม/อู่"
        verbose_name_plural = "ร้านซ่อม/อู่"


class CarBrand(MasterBase):
    class Meta(MasterBase.Meta):
        verbose_name = "ยี่ห้อรถ"
        verbose_name_plural = "ยี่ห้อรถ"


class Giveaway(MasterBase):
    class Meta(MasterBase.Meta):
        verbose_name = "รายการของแถม"
        verbose_name_plural = "รายการของแถม"


class Branch(models.Model):
    """สาขา (DB-driven) — code = prefix รหัสรถ (CB-/SP-/...) แก้/เพิ่มได้จากหน้าตั้งค่า"""
    code = models.CharField("รหัสสาขา (prefix)", max_length=4, unique=True)
    name = models.CharField("ชื่อสาขา", max_length=120)
    active = models.BooleanField("เปิดใช้งาน", default=True)
    created_at = models.DateTimeField("เวลา", auto_now_add=True)

    class Meta:
        verbose_name = "สาขา"
        verbose_name_plural = "สาขา"
        ordering = ["code"]

    def __str__(self):
        return f"{self.code} · {self.name}"

    def save(self, *args, **kwargs):
        self.code = (self.code or "").strip().upper()
        super().save(*args, **kwargs)

    @property
    def car_count(self):
        return Car.objects.filter(branch=self.code).count()


def branch_pairs(active_only=True):
    """[(code, name), ...] จาก DB — fallback เป็น constant ถ้ายังไม่มีข้อมูล"""
    qs = Branch.objects.filter(active=True) if active_only else Branch.objects.all()
    pairs = [(b.code, b.name) for b in qs.order_by("code")]
    return pairs or list(C.BRANCH_CHOICES)


def branch_name(code):
    """ชื่อสาขาจาก code — constant ก่อน (ไม่ยิง query) แล้วค่อย DB"""
    if not code:
        return "—"
    if code in C.BRANCH_PREFIX:
        return C.BRANCH_PREFIX[code]
    b = Branch.objects.filter(code=code).first()
    return b.name if b else code


# =========================================================
#  โปรไฟล์ผู้ใช้ (ข้อมูลเสริม + รูปโปรไฟล์) — 1:1 กับ User
# =========================================================
class Profile(models.Model):
    user = models.OneToOneField(
        "auth.User", on_delete=models.CASCADE, related_name="profile")
    avatar = models.ImageField("รูปโปรไฟล์", upload_to="avatars/%Y/%m/",
                               null=True, blank=True)
    phone = models.CharField("เบอร์โทร", max_length=30, blank=True)
    address = models.CharField("ที่อยู่", max_length=255, blank=True)

    def __str__(self):
        return f"Profile<{self.user.username}>"


def get_profile(user):
    """คืน Profile ของ user (สร้างให้ถ้ายังไม่มี)"""
    profile, _ = Profile.objects.get_or_create(user=user)
    return profile


@receiver(post_save, sender=User)
def _ensure_profile(sender, instance, created, **kwargs):
    """สร้าง Profile อัตโนมัติเมื่อมี User ใหม่"""
    if created:
        Profile.objects.get_or_create(user=instance)


# =========================================================
#  ตั้งค่าเว็บ (โลโก้ + ข้อมูลบริษัท) — singleton แก้ผ่านหน้าเว็บได้
# =========================================================
class SiteSetting(models.Model):
    site_name = models.CharField("ชื่อเว็บ/ระบบ", max_length=120, default="Oxlet Auto")
    tagline = models.CharField("คำโปรย (หน้า login)", max_length=200, blank=True,
                               default="เข้าสู่ระบบเพื่อจัดการและติดตามสถานะรถของคุณ")
    logo = models.ImageField("โลโก้", upload_to="site/", null=True, blank=True)
    # ข้อมูลบริษัท (ใช้บนหัวเอกสาร สคบ./ใบสเปก)
    company_name = models.CharField("ชื่อบริษัท (เอกสาร)", max_length=200, blank=True)
    address = models.TextField("ที่อยู่", blank=True)
    phone = models.CharField("เบอร์โทร", max_length=60, blank=True)
    email = models.CharField("อีเมล", max_length=120, blank=True)
    tax_id = models.CharField("เลขผู้เสียภาษี", max_length=30, blank=True)
    doc_footer = models.TextField("ข้อความท้ายเอกสาร", blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "ตั้งค่าเว็บ"
        verbose_name_plural = "ตั้งค่าเว็บ"

    def __str__(self):
        return self.site_name

    def save(self, *args, **kwargs):
        self.pk = 1                       # singleton — แถวเดียวเสมอ
        super().save(*args, **kwargs)

    @classmethod
    def load(cls):
        obj, _ = cls.objects.get_or_create(pk=1)
        return obj
