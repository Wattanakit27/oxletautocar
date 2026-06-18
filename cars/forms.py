"""
ฟอร์มสำหรับหน้าเพิ่ม/แก้ไขรถ (custom HTML แทน admin)
หมายเหตุ: ไม่รวม 'stage' — การเปลี่ยนสเตปทำผ่านหน้าสแกน (เพื่อให้บันทึก ScanLog ครบ)
         'cost_recon' คำนวณอัตโนมัติจากค่าใช้จ่าย จึงไม่ให้แก้ตรงนี้
"""
from django import forms
from django.contrib.auth.models import User

from . import constants as C
from .models import (
    Branch, Car, Cost, Customer, Debt, FinanceCompany, LedgerEntry, Part,
    PartCategory, Sale, SiteSetting, StockMovement, SubletJob, branch_pairs,
)
from .roles import ROLES, get_role


class MoneyInput(forms.TextInput):
    """ช่องตัวเลขที่โชว์ comma คั่นหลักพันได้ — ตัด comma ออกก่อนส่งเข้า validation"""
    def __init__(self, attrs=None):
        base = {"inputmode": "numeric", "class": "money"}
        if attrs:
            base.update(attrs)
        super().__init__(base)

    def value_from_datadict(self, data, files, name):
        v = super().value_from_datadict(data, files, name)
        if v is not None:
            v = v.replace(",", "").strip()
        return v


class CarForm(forms.ModelForm):
    branch = forms.ChoiceField(label="สาขา")
    equipment = forms.MultipleChoiceField(
        label="ออปชั่น/อุปกรณ์ในรถ",
        choices=C.EQUIPMENT_CHOICES,
        required=False,
        widget=forms.CheckboxSelectMultiple,
    )

    class Meta:
        model = Car
        fields = [
            "branch", "name", "plate", "vin", "brand", "model", "year", "color", "km",
            "category", "source", "parking_zone",
            # สเปกรถ
            "generation", "variant", "engine_no", "engine_brand", "engine_size",
            "gas_tank_no", "weight", "transmission", "drivetrain", "fuel_type",
            "seat_type", "body_style",
            # ภาษี/จดทะเบียน
            "registered_date", "tax_due_date", "tax_per_year",
            # ผู้ขาย
            "seller_name", "seller_phone", "seller_id", "seller_address",
            # ไฟแนนซ์/เล่ม
            "finance_company", "finance_period", "book_status", "include_sales_tax",
            # การเงิน
            "cost_buy", "price_sell", "intake_cost", "price_final",
            "equip_spare_key", "equip_spare_tire", "equip_manual", "equip_jack",
            "doc_registration", "doc_contract",
            "status", "note",
        ]
        widgets = {
            "note": forms.Textarea(attrs={"rows": 3}),
            "seller_address": forms.Textarea(attrs={"rows": 2}),
            "km": MoneyInput(attrs={"placeholder": "เลขไมล์แรกเข้า"}),
            "cost_buy": MoneyInput(),
            "intake_cost": MoneyInput(),
            "price_sell": MoneyInput(),
            "price_final": MoneyInput(),
            "tax_per_year": MoneyInput(),
            "registered_date": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
            "tax_due_date": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
            "doc_registration": forms.FileInput,
            "doc_contract": forms.FileInput,
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance and self.instance.pk:
            self.fields["equipment"].initial = self.instance.equipment or []
        self.fields["branch"].choices = branch_pairs()
        # บริษัทไฟแนนซ์ดึงจาก master (เฉพาะที่เปิดใช้งาน)
        self.fields["finance_company"].queryset = FinanceCompany.objects.filter(active=True).order_by("name")
        self.fields["finance_company"].empty_label = "— เลือกบริษัท/ไฟแนนซ์ —"

    def save(self, commit=True):
        obj = super().save(commit=False)
        obj.equipment = self.cleaned_data.get("equipment", [])
        if commit:
            obj.save()
        return obj


class CostForm(forms.ModelForm):
    class Meta:
        model = Cost
        fields = ["type", "detail", "amount", "vendor", "approved_by"]


class CustomerForm(forms.ModelForm):
    class Meta:
        model = Customer
        fields = ["name", "phone", "address", "note"]


class SubletJobForm(forms.ModelForm):
    """งานส่งซ่อม — car เลือกเฉพาะรถที่ยังไม่ขาย, วันที่เป็น date picker"""
    class Meta:
        model = SubletJob
        fields = ["car", "shop", "job_type", "detail", "status", "cost",
                  "sent_date", "due_date", "returned_date", "note"]
        widgets = {
            "cost": MoneyInput(),
            "sent_date": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
            "due_date": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
            "returned_date": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["car"].queryset = Car.objects.exclude(status="sold").order_by("-date_in")


class PartForm(forms.ModelForm):
    """อะไหล่ — ไม่ให้แก้ stock ตรง ๆ (คำนวณจากการรับเข้า/เบิก)"""
    branch = forms.ChoiceField(label="สาขา", required=False)

    class Meta:
        model = Part
        fields = ["code", "name", "branch", "category", "unit",
                  "cost_price", "reorder_level", "note", "active"]
        widgets = {
            "cost_price": MoneyInput(),
            "reorder_level": MoneyInput(),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["category"].queryset = PartCategory.objects.filter(active=True).order_by("name")
        self.fields["category"].empty_label = "— เลือกหมวดหมู่ —"
        self.fields["branch"].choices = [("", "— ทุกสาขา —")] + list(branch_pairs())


class BranchForm(forms.ModelForm):
    class Meta:
        model = Branch
        fields = ["code", "name", "active"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["code"].widget.attrs.update({"placeholder": "เช่น CB, SP, BK", "style": "text-transform:uppercase"})
        # แก้ไขสาขาเดิม: ห้ามเปลี่ยน code (ผูกกับรหัสรถที่สร้างไปแล้ว)
        if self.instance and self.instance.pk:
            self.fields["code"].disabled = True
            self.fields["code"].help_text = "เปลี่ยนไม่ได้ — ผูกกับรหัสรถที่สร้างไปแล้ว"

    def clean_code(self):
        code = (self.cleaned_data.get("code") or "").strip().upper()
        if self.instance and self.instance.pk:
            return self.instance.code      # คงเดิม (disabled)
        if not code.isalnum():
            raise forms.ValidationError("รหัสสาขาใช้ได้เฉพาะตัวอักษร/ตัวเลข (ไม่มีเว้นวรรค)")
        if Branch.objects.filter(code=code).exists():
            raise forms.ValidationError("รหัสสาขานี้มีอยู่แล้ว")
        return code


class PartCategoryForm(forms.ModelForm):
    class Meta:
        model = PartCategory
        fields = ["name"]


class StockMovementForm(forms.ModelForm):
    """รับเข้า/เบิก — kind ตั้งจาก view, car เลือกเฉพาะตอนเบิก"""
    class Meta:
        model = StockMovement
        fields = ["qty", "car", "note"]
        widgets = {"qty": MoneyInput()}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["car"].queryset = Car.objects.exclude(status="sold").order_by("-date_in")
        self.fields["car"].required = False


class LedgerEntryForm(forms.ModelForm):
    """รายรับ-รายจ่ายเพิ่มเติม (kind ตั้งอัตโนมัติจากหมวดใน model.save)"""
    class Meta:
        model = LedgerEntry
        fields = ["category", "detail", "amount", "receipt"]
        widgets = {
            "amount": MoneyInput(),
            "receipt": forms.FileInput,
        }


class DebtForm(forms.ModelForm):
    """บัญชีหนี้: ยอดรวม / ชำระแล้ว -> คงค้างคำนวณเอง"""
    class Meta:
        model = Debt
        fields = ["topic", "total", "paid", "note"]
        widgets = {
            "total": MoneyInput(),
            "paid": MoneyInput(),
        }


class SaleForm(forms.ModelForm):
    """ฟอร์มจอง/ขาย — เซลล์ผู้ดูแลเลือกเฉพาะผู้ใช้ที่เปิดใช้งาน"""
    class Meta:
        model = Sale
        fields = ["customer_name", "customer_phone", "salesperson",
                  "status", "deposit", "price_final", "note"]
        widgets = {
            "deposit": MoneyInput(),
            "price_final": MoneyInput(),
            "note": forms.Textarea(attrs={"rows": 2}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["salesperson"].queryset = User.objects.filter(is_active=True).order_by("username")
        self.fields["salesperson"].required = False


class UserCreateForm(forms.ModelForm):
    """เพิ่มผู้ใช้ใหม่ + กำหนดบทบาท"""
    password = forms.CharField(label="รหัสผ่าน", widget=forms.PasswordInput)
    role = forms.ChoiceField(label="บทบาท", choices=ROLES)

    class Meta:
        model = User
        fields = ["username", "first_name"]
        labels = {"username": "ชื่อผู้ใช้ (login)", "first_name": "ชื่อ-แสดงผล"}

    def clean_username(self):
        u = self.cleaned_data["username"]
        if User.objects.filter(username=u).exists():
            raise forms.ValidationError("มีชื่อผู้ใช้นี้แล้ว")
        return u


class UserEditForm(forms.ModelForm):
    """แก้ไขผู้ใช้: บทบาท / สถานะ / (ออปชัน) ตั้งรหัสผ่านใหม่"""
    role = forms.ChoiceField(label="บทบาท", choices=ROLES)
    new_password = forms.CharField(label="ตั้งรหัสผ่านใหม่ (เว้นว่าง = ไม่เปลี่ยน)",
                                   required=False, widget=forms.PasswordInput)

    class Meta:
        model = User
        fields = ["first_name", "is_active"]
        labels = {"first_name": "ชื่อ-แสดงผล", "is_active": "เปิดใช้งาน"}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance and self.instance.pk:
            self.fields["role"].initial = get_role(self.instance)


class ProfileForm(forms.ModelForm):
    """แก้ไขโปรไฟล์ของตัวเอง: ชื่อ-แสดงผล / อีเมล / เบอร์ / ที่อยู่ / รูปโปรไฟล์
    (รวมฟิลด์จาก User + Profile ในฟอร์มเดียว)"""
    phone = forms.CharField(label="เบอร์โทร", max_length=30, required=False)
    address = forms.CharField(label="ที่อยู่", max_length=255, required=False)
    avatar = forms.ImageField(label="รูปโปรไฟล์", required=False)

    class Meta:
        model = User
        fields = ["first_name", "email"]
        labels = {"first_name": "ชื่อ-แสดงผล", "email": "อีเมล"}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        prof = getattr(self.instance, "profile", None)
        if prof:
            self.fields["phone"].initial = prof.phone
            self.fields["address"].initial = prof.address

    def save(self, commit=True):
        user = super().save(commit=commit)
        prof = user.profile
        prof.phone = self.cleaned_data.get("phone", "")
        prof.address = self.cleaned_data.get("address", "")
        avatar = self.cleaned_data.get("avatar")
        if avatar:
            prof.avatar = avatar
        if commit:
            prof.save()
        return user


class SiteSettingForm(forms.ModelForm):
    """ตั้งค่าเว็บ: โลโก้ / ชื่อ / คำโปรย / ข้อมูลบริษัทสำหรับเอกสาร"""
    class Meta:
        model = SiteSetting
        fields = ["site_name", "tagline", "logo", "company_name",
                  "address", "phone", "email", "tax_id", "doc_footer"]
        widgets = {
            "address": forms.Textarea(attrs={"rows": 2}),
            "doc_footer": forms.Textarea(attrs={"rows": 2}),
        }


class PasswordForm(forms.Form):
    """เปลี่ยนรหัสผ่านของตัวเอง (แท็บความปลอดภัย) — ต้องยืนยันรหัสปัจจุบัน"""
    current_password = forms.CharField(
        label="รหัสผ่านปัจจุบัน", widget=forms.PasswordInput)
    new_password = forms.CharField(
        label="รหัสผ่านใหม่", widget=forms.PasswordInput)
    confirm_password = forms.CharField(
        label="ยืนยันรหัสผ่านใหม่", widget=forms.PasswordInput)

    def __init__(self, user, *args, **kwargs):
        self.user = user
        super().__init__(*args, **kwargs)

    def clean_current_password(self):
        cur = self.cleaned_data["current_password"]
        if not self.user.check_password(cur):
            raise forms.ValidationError("รหัสผ่านปัจจุบันไม่ถูกต้อง")
        return cur

    def clean(self):
        cleaned = super().clean()
        new_pw = cleaned.get("new_password")
        confirm = cleaned.get("confirm_password")
        if new_pw:
            if len(new_pw) < 6:
                self.add_error("new_password", "รหัสผ่านอย่างน้อย 6 ตัวอักษร")
            elif new_pw != confirm:
                self.add_error("confirm_password", "รหัสผ่านใหม่ไม่ตรงกัน")
        return cleaned