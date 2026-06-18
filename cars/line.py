"""
LINE Messaging API — push แจ้งเตือนเมื่อเปลี่ยนสเตป
ถ้าไม่ได้ตั้ง token/group จะ log warning แล้วข้าม (ไม่ทำให้ flow ล้ม)
"""
import logging

import requests
from django.conf import settings

logger = logging.getLogger(__name__)

LINE_PUSH_URL = "https://api.line.me/v2/bot/message/push"


def _push_text(text):
    token = settings.LINE_CHANNEL_TOKEN
    group = settings.LINE_GROUP_ID
    if not token or not group:
        logger.warning("LINE ยังไม่ตั้งค่า (token/group) — ข้ามการแจ้งเตือน: %s", text)
        return False
    try:
        resp = requests.post(
            LINE_PUSH_URL,
            headers={
                "Authorization": f"Bearer {token}",
                "Content-Type": "application/json",
            },
            json={"to": group, "messages": [{"type": "text", "text": text}]},
            timeout=10,
        )
        if resp.status_code != 200:
            logger.error("LINE push ล้มเหลว %s: %s", resp.status_code, resp.text)
            return False
        return True
    except requests.RequestException as exc:
        logger.error("LINE push error: %s", exc)
        return False


def notify_stage_change(car, worker_name=""):
    """ส่งข้อความสรุปการเปลี่ยนสเตปไปยัง LINE group"""
    lines = [
        f"{car.stage_icon} {car.stage_name}",
        f"รถ: {car.code}  {car.brand} {car.model}".rstrip(),
    ]
    if car.plate:
        lines.append(f"ทะเบียน: {car.plate}")
    if worker_name:
        lines.append(f"โดย: {worker_name}")
    if car.t2l_done:
        lines.append(f"T2L: {car.t2l} วัน")
    lines.append(car.qr_url)
    return _push_text("\n".join(lines))
