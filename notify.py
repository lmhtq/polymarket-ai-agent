"""告警通知模块 — 通过 AWS SES 发邮件，带同类告警去重（1小时冷却）。"""

import logging
import time

import config

log = logging.getLogger(__name__)

# 内存去重：key → 上次发送时间戳
_last_sent: dict[str, float] = {}
_COOLDOWN_S = 3600  # 同一 key 1 小时内只发一次


def _escape_html(s: str) -> str:
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _should_send(key: str) -> bool:
    now = time.time()
    last = _last_sent.get(key, 0)
    if now - last >= _COOLDOWN_S:
        _last_sent[key] = now
        return True
    return False


def send_alert(subject: str, body_text: str, dedup_key: str = "") -> None:
    """发送告警邮件。dedup_key 相同的告警 1 小时内只发一次。"""
    if not config.ALERT_EMAIL:
        log.warning("PM_ALERT_EMAIL 未配置，跳过告警: %s", subject)
        return

    key = dedup_key or subject
    if not _should_send(key):
        log.debug("告警去重跳过: %s", key)
        return

    html = f"<pre style='font-family:monospace'>{_escape_html(body_text)}</pre>"

    try:
        import boto3
        if config.SES_AWS_ACCESS_KEY_ID and config.SES_AWS_SECRET_ACCESS_KEY:
            ses = boto3.client(
                "sesv2",
                region_name=config.SES_REGION,
                aws_access_key_id=config.SES_AWS_ACCESS_KEY_ID,
                aws_secret_access_key=config.SES_AWS_SECRET_ACCESS_KEY,
            )
        else:
            ses = boto3.client("sesv2", region_name=config.SES_REGION)

        ses.send_email(
            FromEmailAddress=config.SES_FROM,
            Destination={"ToAddresses": [config.ALERT_EMAIL]},
            Content={
                "Simple": {
                    "Subject": {"Data": f"[Polymarket Agent] {subject}"},
                    "Body": {
                        "Html": {"Data": html},
                        "Text": {"Data": body_text},
                    },
                }
            },
        )
        log.info("告警邮件已发送至 %s: %s", config.ALERT_EMAIL, subject)
    except Exception as e:
        log.error("告警邮件发送失败: %s", e)
