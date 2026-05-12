"""
MetricsCollector: membaca kondisi sistem menggunakan psutil
dan menghasilkan Alert kalau ada metric yang melewati threshold.
"""

import logging
import psutil
from typing import Any

from .models import Alert, SeverityLevel

logger = logging.getLogger(__name__)


class MetricsCollector:
    """
    Mengumpulkan metrics dari sistem dan membandingkan
    dengan threshold dari config.
    """

    def __init__(self, config: dict[str, Any], hostname: str):
        """
        Args:
            config: dictionary thresholds dari config.yaml
            hostname: nama server untuk ditampilkan di alert
        """
        self.thresholds = config["thresholds"]
        self.hostname = hostname

    def _determine_severity(
        self,
        value: float,
        warning_threshold: float,
        critical_threshold: float
    ) -> SeverityLevel | None:
        """
        Tentukan severity berdasarkan nilai dan threshold.
        Return None kalau nilai masih di bawah semua threshold.
        """
        if value >= critical_threshold:
            return "critical"
        elif value >= warning_threshold:
            return "warning"
        return None

    def check_cpu(self) -> list[Alert]:
        """
        Cek CPU usage.
        Pakai interval=1 supaya psutil sampling selama 1 detik
        untuk hasil yang akurat — tanpa interval, hasilnya bisa 0.0
        """
        alerts = []
        cpu_pct = psutil.cpu_percent(interval=1)

        cfg = self.thresholds["cpu"]
        severity = self._determine_severity(
            cpu_pct,
            cfg["warning"],
            cfg["critical"]
        )

        if severity:
            alerts.append(Alert(
                severity=severity,
                metric="cpu",
                value=cpu_pct,
                threshold=cfg[severity],
                message=f"CPU usage tinggi: {cpu_pct:.1f}%",
                hostname=self.hostname
            ))

        return alerts

    def check_memory(self) -> list[Alert]:
        """
        Cek memory usage.
        psutil.virtual_memory().percent sudah memperhitungkan
        cached memory dengan benar — lebih akurat dari hitung manual.
        """
        alerts = []
        mem = psutil.virtual_memory()
        mem_pct = mem.percent

        cfg = self.thresholds["memory"]
        severity = self._determine_severity(
            mem_pct,
            cfg["warning"],
            cfg["critical"]
        )

        if severity:
            # Konversi bytes ke GB untuk pesan yang lebih readable
            used_gb = mem.used / (1024 ** 3)
            total_gb = mem.total / (1024 ** 3)

            alerts.append(Alert(
                severity=severity,
                metric="memory",
                value=mem_pct,
                threshold=cfg[severity],
                message=(
                    f"Memory usage tinggi: {mem_pct:.1f}% "
                    f"({used_gb:.1f}GB / {total_gb:.1f}GB)"
                ),
                hostname=self.hostname
            ))

        return alerts

    def check_disk(self) -> list[Alert]:
        """
        Cek disk usage untuk semua partisi yang relevan.
        Skip pseudo-filesystems seperti tmpfs, devtmpfs, squashfs
        karena mereka bukan storage nyata.
        """
        alerts = []
        cfg = self.thresholds["disk"]

        # Filesystem yang di-skip karena bukan storage nyata
        SKIP_FSTYPES = {
            "tmpfs", "devtmpfs", "squashfs",
            "overlay", "proc", "sysfs", "cgroup"
        }

        for partition in psutil.disk_partitions():
            # Skip pseudo-filesystem
            if partition.fstype in SKIP_FSTYPES:
                continue

            try:
                usage = psutil.disk_usage(partition.mountpoint)
                disk_pct = usage.percent
            except PermissionError:
                # Beberapa mountpoint tidak bisa diakses tanpa sudo
                logger.warning(
                    f"Permission denied untuk mountpoint: "
                    f"{partition.mountpoint}"
                )
                continue

            severity = self._determine_severity(
                disk_pct,
                cfg["warning"],
                cfg["critical"]
            )

            if severity:
                free_gb = usage.free / (1024 ** 3)
                alerts.append(Alert(
                    severity=severity,
                    metric=f"disk:{partition.mountpoint}",
                    value=disk_pct,
                    threshold=cfg[severity],
                    message=(
                        f"Disk {partition.mountpoint} hampir penuh: "
                        f"{disk_pct:.1f}% (sisa {free_gb:.1f}GB)"
                    ),
                    hostname=self.hostname
                ))

        return alerts

    def collect_all(self) -> list[Alert]:
        """
        Jalankan semua checks dan gabungkan hasilnya.
        Ini satu-satunya method yang perlu dipanggil dari luar.
        """
        all_alerts = []

        # Jalankan semua check dan tangkap error per-check
        # supaya satu check yang gagal tidak menghentikan yang lain
        checks = [
            ("CPU", self.check_cpu),
            ("Memory", self.check_memory),
            ("Disk", self.check_disk),
        ]

        for check_name, check_fn in checks:
            try:
                alerts = check_fn()
                all_alerts.extend(alerts)
                logger.debug(
                    f"{check_name} check: {len(alerts)} alert(s)"
                )
            except Exception as e:
                logger.error(f"{check_name} check gagal: {e}")

        return all_alerts
