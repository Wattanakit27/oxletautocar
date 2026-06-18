"""
seed_demo — สร้างรถตัวอย่างไว้ทดสอบ dashboard/kanban
ใช้: python manage.py seed_demo [--reset]
"""
from datetime import timedelta

from django.core.management.base import BaseCommand
from django.utils import timezone

from cars.models import Car, Cost, ScanLog

DEMO = [
    # (branch, brand, model, year, color, plate, stage, days_ago_in, cost_buy, price_sell)
    ("CB", "Toyota", "Yaris Ativ", 2021, "ขาว", "1กก 1234", "intake",  1,  380000, 459000),
    ("CB", "Honda",  "City",       2020, "ดำ",  "2ขข 2345", "repair",  4,  420000, 489000),
    ("CB", "Mazda",  "2",          2019, "แดง", "3คค 3456", "qc",      6,  330000, 399000),
    ("SP", "Toyota", "Vios",       2018, "เทา", "4งง 4567", "show",    9,  290000, 359000),
    ("SP", "Nissan", "Almera",     2022, "น้ำเงิน", "5จจ 5678", "photo", 3, 360000, 429000),
]


class Command(BaseCommand):
    help = "สร้างข้อมูลรถตัวอย่างสำหรับทดสอบ"

    def add_arguments(self, parser):
        parser.add_argument("--reset", action="store_true", help="ลบรถเดิมทั้งหมดก่อน")

    def handle(self, *args, **opts):
        if opts["reset"]:
            n = Car.objects.count()
            Car.objects.all().delete()
            self.stdout.write(self.style.WARNING(f"ลบรถเดิม {n} คัน"))

        now = timezone.now()
        created = 0
        for (branch, brand, model, year, color, plate, stage,
             days_ago, cost_buy, price_sell) in DEMO:
            date_in = now - timedelta(days=days_ago)
            car = Car(
                branch=branch, brand=brand, model=model, year=year,
                color=color, plate=plate, cost_buy=cost_buy, price_sell=price_sell,
                date_in=date_in, stage="intake", stage_since=date_in,
            )
            car.save()

            # log รับเข้า
            ScanLog.objects.create(car=car, stage="intake", worker_name="ระบบ (seed)")

            # เลื่อนไปสเตปเป้าหมาย
            if stage != "intake":
                car.stage_since = now - timedelta(days=max(0, days_ago - 2))
                car.change_stage(stage, worker_name="ช่าง A")

            # ค่าใช้จ่ายตัวอย่าง
            Cost.objects.create(car=car, type="part", detail="อะไหล่ทั่วไป",
                                amount=12000, vendor="ร้านอะไหล่")
            if stage in ("paint", "detail", "qc", "photo", "show"):
                Cost.objects.create(car=car, type="paint", detail="เก็บสีรอบคัน",
                                    amount=18000, vendor="อู่สี")

            created += 1
            self.stdout.write(f"  + {car.code} {brand} {model} ({car.stage_name})")

        self.stdout.write(self.style.SUCCESS(f"เสร็จ: สร้างรถตัวอย่าง {created} คัน"))
