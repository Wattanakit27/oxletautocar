from django.contrib.auth import views as auth_views
from django.urls import path

from . import views

urlpatterns = [
    # auth
    path("login/", auth_views.LoginView.as_view(template_name="login.html"), name="login"),
    path("logout/", auth_views.LogoutView.as_view(), name="logout"),

    # หน้าเว็บ
    path("", views.dashboard, name="dashboard"),
    path("kanban/", views.kanban, name="kanban"),
    path("accounting/", views.accounting_overview, name="accounting"),
    path("scan/<str:code>/", views.scan_page, name="scan"),
    path("scan/<str:code>/submit/", views.scan_submit, name="scan_submit"),
    path("qr/<str:code>.png", views.qr_png, name="qr_png"),
    path("cars/qr-print/", views.qr_print, name="qr_print"),
    path("cars/qr-print/sheet/", views.qr_print_sheet, name="qr_print_sheet"),

    # หน้าแรกบทบาททำงาน (เซลล์/ช่าง/อู่นอก)
    path("my-jobs/", views.my_jobs, name="my_jobs"),

    # จัดการรถ (custom CRUD)
    path("cars/", views.car_list, name="car_list"),
    path("cars/new/", views.car_create, name="car_create"),
    path("cars/<str:code>/edit/", views.car_edit, name="car_edit"),
    path("cars/<str:code>/delete/", views.car_delete, name="car_delete"),
    path("cars/<str:code>/stage/", views.car_stage, name="car_stage"),
    path("cars/<str:code>/costs/new/", views.cost_create, name="cost_create"),
    path("cars/<str:code>/sales/new/", views.sale_create, name="sale_create"),
    path("cars/<str:code>/", views.car_detail, name="car_detail"),

    # ค่าใช้จ่าย
    path("costs/<int:pk>/edit/", views.cost_edit, name="cost_edit"),
    path("costs/<int:pk>/delete/", views.cost_delete, name="cost_delete"),

    # บัญชี: รายรับ-รายจ่ายเพิ่มเติม (Ledger)
    path("cars/<str:code>/ledger/new/", views.ledger_create, name="ledger_create"),
    path("ledger/<int:pk>/edit/", views.ledger_edit, name="ledger_edit"),
    path("ledger/<int:pk>/delete/", views.ledger_delete, name="ledger_delete"),

    # บัญชีหนี้ (Debt)
    path("cars/<str:code>/debts/new/", views.debt_create, name="debt_create"),
    path("debts/<int:pk>/edit/", views.debt_edit, name="debt_edit"),
    path("debts/<int:pk>/delete/", views.debt_delete, name="debt_delete"),

    # การจอง/ขาย
    path("sales/<int:pk>/edit/", views.sale_edit, name="sale_edit"),
    path("sales/<int:pk>/delete/", views.sale_delete, name="sale_delete"),

    # ลูกค้า
    path("customers/", views.customer_list, name="customer_list"),
    path("customers/new/", views.customer_create, name="customer_create"),
    path("customers/<int:pk>/", views.customer_detail, name="customer_detail"),
    path("customers/<int:pk>/edit/", views.customer_edit, name="customer_edit"),
    path("customers/<int:pk>/delete/", views.customer_delete, name="customer_delete"),

    # งานส่งซ่อมอู่นอก
    path("sublet/", views.sublet_list, name="sublet_list"),
    path("sublet/new/", views.sublet_create, name="sublet_create"),
    path("sublet/<int:pk>/edit/", views.sublet_edit, name="sublet_edit"),
    path("sublet/<int:pk>/delete/", views.sublet_delete, name="sublet_delete"),

    # คลังอะไหล่
    path("parts/", views.part_list, name="part_list"),
    path("parts/categories/", views.part_cat_manage, name="part_cat_manage"),
    path("parts/categories/<int:pk>/delete/", views.part_cat_delete, name="part_cat_delete"),
    path("parts/new/", views.part_create, name="part_create"),
    path("parts/<int:pk>/", views.part_detail, name="part_detail"),
    path("parts/<int:pk>/edit/", views.part_edit, name="part_edit"),
    path("parts/<int:pk>/delete/", views.part_delete, name="part_delete"),
    path("parts/<int:pk>/move/<str:kind>/", views.stock_move, name="stock_move"),

    # ตั้งค่าหลังบ้าน (master-data)
    path("settings/", views.settings_hub, name="settings_hub"),
    path("settings/site/", views.site_settings, name="site_settings"),
    path("settings/branches/", views.branch_list, name="branch_list"),
    path("settings/branches/new/", views.branch_create, name="branch_create"),
    path("settings/branches/<int:pk>/edit/", views.branch_edit, name="branch_edit"),
    path("settings/branches/<int:pk>/delete/", views.branch_delete, name="branch_delete"),
    path("settings/ref/<slug:slug>/", views.settings_reference, name="settings_reference"),
    path("settings/<slug:slug>/", views.master_list, name="master_list"),
    path("settings/<slug:slug>/new/", views.master_create, name="master_create"),
    path("settings/<slug:slug>/<int:pk>/edit/", views.master_edit, name="master_edit"),
    path("settings/<slug:slug>/<int:pk>/delete/", views.master_delete, name="master_delete"),

    # โปรไฟล์ของตัวเอง
    path("profile/", views.my_profile, name="my_profile"),

    # จัดการผู้ใช้ + บทบาท
    path("users/", views.user_list, name="user_list"),
    path("users/new/", views.user_create, name="user_create"),
    path("users/<int:pk>/edit/", views.user_edit, name="user_edit"),
    path("users/<int:pk>/toggle/", views.user_toggle_active, name="user_toggle_active"),

    # API
    path("api/cars/", views.api_car_list, name="api_car_list"),
    path("api/cars/new/", views.api_car_new, name="api_car_new"),
    path("api/cars/<str:code>/", views.api_car_detail, name="api_car_detail"),
    path("api/cars/<str:code>/scan/", views.api_car_scan, name="api_car_scan"),
]
