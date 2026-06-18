from django.db import migrations


def seed_branches(apps, schema_editor):
    Branch = apps.get_model("cars", "Branch")
    # ย้ายสาขาจาก constants เดิมเข้า DB (CB/SP) — รวมสาขาที่รถใช้อยู่จริงด้วย
    defaults = [("CB", "สาขาชลบุรี"), ("SP", "สาขาสมุทรปราการ")]
    for code, name in defaults:
        Branch.objects.get_or_create(code=code, defaults={"name": name})

    # เผื่อมีรถที่ branch ไม่อยู่ในรายการข้างบน -> สร้างสาขาให้ครบ (กันรถหลุดจากรายงาน)
    Car = apps.get_model("cars", "Car")
    used = Car.objects.exclude(branch="").values_list("branch", flat=True).distinct()
    for code in used:
        Branch.objects.get_or_create(code=code, defaults={"name": code})


def noop(apps, schema_editor):
    pass


class Migration(migrations.Migration):
    dependencies = [("cars", "0018_branch")]
    operations = [migrations.RunPython(seed_branches, noop)]
