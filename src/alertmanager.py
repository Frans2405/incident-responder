"""
AlertManager: mengurus cooldown logic dan
pengiriman notifikasi ke Slack.
"""

import logging
import requests
from datetime import datetime, timedelta
from typing import Any

from .models import Alert

logger = logging.getLogger(__name__)


class AlertManager:
    """
    Mengelola pengiriman alert dengan cooldown supaya
    tidak terjadi alert spam untuk masalah yang sama.
    """

    # Emoji untuk tiap severity level
    SEVERITY_EMOJI = {
        "critical": "🔴",
        "warning":  "🟡",
        "info":     "🟢",
    }

    def __init__(self, config: dict[str, Any]):
        self.webhook_url = config["slack_webhook"]
        self.cooldown_minutes = config["cooldown_minutes"]

        # Dictionary untuk tracking kapan terakhir kali
        # setiap metric di-alert
        # key: metric name, value: datetime terakhir alert dikirim
        self._last_alerted: dict[str, datetime] = {}

    def _is_in_cooldown(self, metric: str) -> bool:
        """
        Cek apakah metric ini masih dalam periode cooldown.
        Return True kalau alert untuk metric ini sudah dikirim
        dalam cooldown_minutes terakhir.
        """
        if metric not in self._last_alerted:
            return False

        time_since_last = datetime.now() - self._last_alerted[metric]
        cooldown_period = timedelta(minutes=self.cooldown_minutes)

        return time_since_last < cooldown_period

    def _build_slack_payload(self, alert: Alert) -> dict:
        """
        Buat payload Slack Block Kit yang rapi dan informatif.
        Format ini lebih baik dari plain text karena ada struktur visual.
        """
        emoji = self.SEVERITY_EMOJI.get(alert.severity, "⚪")
        color = {
            "critical": "#FF0000",
            "warning":  "#FFA500",
            "info":     "#36A64F",
        }.get(alert.severity, "#808080")

        return {
            "attachments": [{
                "color": color,
                "blocks": [
                    {
                        "type": "header",
                        "text": {
                            "type": "plain_text",
                            "text": f"{emoji} [{alert.severity.upper()}] {alert.metric}"
                        }
                    },
                    {
                        "type": "section",
                        "fields": [
                            {
                                "type": "mrkdwn",
                                "text": f"*Server:*\n`{alert.hostname}`"
                            },
                            {
                                "type": "mrkdwn",
                                "text": f"*Metric:*\n`{alert.metric}`"
                            },
                            {
                                "type": "mrkdwn",
                                "text": f"*Current Value:*\n`{alert.formatted_value()}`"
                            },
                            {
                                "type": "mrkdwn",
                                "text": f"*Threshold:*\n`{alert.threshold}%`"
                            },
                        ]
                    },
                    {
                        "type": "section",
                        "text": {
                            "type": "mrkdwn",
                            "text": f"*Detail:* {alert.message}"
                        }
                    },
                    {
                        "type": "context",
                        "elements": [{
                            "type": "mrkdwn",
                            "text": (
                                f"🕐 {alert.timestamp.strftime('%Y-%m-%d %H:%M:%S')} | "
                                f"Cooldown: {self.cooldown_minutes} menit"
                            )
                        }]
                    }
                ]
            }]
        }

    def send_alert(self, alert: Alert) -> bool:
        """
        Kirim alert ke Slack kalau tidak dalam cooldown.

        Return:
            True kalau alert dikirim
            False kalau di-skip karena cooldown atau error
        """
        # Cek cooldown dulu sebelum apapun
        if self._is_in_cooldown(alert.metric):
            time_left = (
                self._last_alerted[alert.metric]
                + timedelta(minutes=self.cooldown_minutes)
                - datetime.now()
            )
            minutes_left = int(time_left.total_seconds() / 60)
            logger.info(
                f"Alert untuk '{alert.metric}' di-skip "
                f"(cooldown: {minutes_left} menit lagi)"
            )
            return False

        # Bangun payload dan kirim ke Slack
        payload = self._build_slack_payload(alert)

        try:
            response = requests.post(
                self.webhook_url,
                json=payload,
                timeout=10  # timeout 10 detik
            )
            response.raise_for_status()

            # Update waktu terakhir alert untuk metric ini
            self._last_alerted[alert.metric] = datetime.now()

            logger.info(
                f"Alert terkirim: [{alert.severity}] {alert.metric} "
                f"= {alert.formatted_value()}"
            )
            return True

        except requests.exceptions.Timeout:
            logger.error("Timeout saat menghubungi Slack webhook")
            return False

        except requests.exceptions.ConnectionError:
            logger.error("Tidak bisa terhubung ke Slack — cek koneksi internet")
            return False

        except requests.exceptions.HTTPError as e:
            logger.error(f"Slack menolak request: {e}")
            return False
        except Exception as e:
            logger.error(f"Unexpected error: {e}")
            return False


    def send_all(self, alerts: list[Alert]) -> int:
        """
        Kirim semua alert dalam list.
        Return jumlah alert yang berhasil dikirim.
        """
        sent_count = 0
        for alert in alerts:
            if self.send_alert(alert):
                sent_count += 1
        return sent_count
