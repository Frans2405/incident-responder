"""
Main orchestrator — menyatukan semua komponen
dalam satu polling loop.
"""

import logging
import time
import signal
import sys
from pathlib import Path
import yaml

from .collector import MetricsCollector
from .alertmanager import AlertManager
from .remediator import AutoRemediator

# Setup logging ke terminal dengan format yang informatif
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S"
)

logger = logging.getLogger(__name__)


def load_config(config_path: str = "config.yaml") -> dict:
    """Load dan validasi config dari YAML file."""
    path = Path(config_path)

    if not path.exists():
        raise FileNotFoundError(
            f"Config file tidak ditemukan: {config_path}\n"
            f"Copy config.example.yaml ke config.yaml "
            f"dan isi dengan nilai yang benar."
        )

    with open(path) as f:
        config = yaml.safe_load(f)

    # Validasi field wajib
    required_fields = ["slack_webhook", "poll_interval",
                       "cooldown_minutes", "thresholds"]
    for field in required_fields:
        if field not in config:
            raise ValueError(f"Field wajib tidak ada di config: '{field}'")

    # Validasi webhook URL tidak masih placeholder
    if "YOUR/WEBHOOK/URL" in config["slack_webhook"]:
        raise ValueError(
            "Slack webhook URL belum diisi di config.yaml!\n"
            "Ganti 'YOUR/WEBHOOK/URL' dengan URL asli dari api.slack.com"
        )

    return config


class IncidentResponder:
    """
    Orchestrator utama yang menjalankan polling loop.
    """

    def __init__(self, config: dict):
        hostname = config.get("hostname_label", "unknown-host")

        self.collector = MetricsCollector(config, hostname)
        self.alert_manager = AlertManager(config)
        self.remediator = AutoRemediator(config)
        self.poll_interval = config["poll_interval"]
        self._running = True

        # Handle Ctrl+C dengan graceful shutdown
        signal.signal(signal.SIGINT, self._handle_shutdown)
        signal.signal(signal.SIGTERM, self._handle_shutdown)

    def _handle_shutdown(self, signum, frame):
        """Graceful shutdown ketika dapat SIGINT atau SIGTERM."""
        logger.info("Shutdown signal diterima — menghentikan polling loop...")
        self._running = False

    def run(self):
        """Jalankan polling loop utama."""
        logger.info(
            f"Incident Responder started | "
            f"Poll interval: {self.poll_interval}s | "
            f"Checking: CPU, Memory, Disk"
        )

        while self._running:
            try:
                # 1. Kumpulkan semua alerts
                alerts = self.collector.collect_all()

                if alerts:
                    logger.info(f"{len(alerts)} alert(s) ditemukan")

                    # 2. Kirim notifikasi (dengan cooldown check)
                    sent = self.alert_manager.send_all(alerts)
                    logger.info(f"{sent} alert(s) dikirim ke Slack")

                    # 3. Jalankan auto-remediation
                    for alert in alerts:
                        results = self.remediator.remediate(alert)
                        for result in results:
                            status = "✓" if result.success else "✗"
                            logger.info(
                                f"Remediation [{status}] "
                                f"{result.action_taken}: {result.details}"
                            )
                else:
                    logger.debug("Semua metrics dalam batas normal")

            except Exception as e:
                # Jangan biarkan satu error menghentikan seluruh loop
                logger.error(f"Error dalam polling cycle: {e}")

            # Tunggu sebelum polling berikutnya
            time.sleep(self.poll_interval)

        logger.info("Incident Responder berhenti. Goodbye.")


def main():
    config = load_config()
    responder = IncidentResponder(config)
    responder.run()


if __name__ == "__main__":
    main()
