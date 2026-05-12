"""
AutoRemediator: menjalankan tindakan remediation yang aman
secara otomatis ketika ada alert.
"""

import logging
import os
import subprocess
from pathlib import Path
from typing import Any

from .models import Alert, RemediationResult

logger = logging.getLogger(__name__)


class AutoRemediator:
    """
    Menjalankan tindakan remediation otomatis yang aman.
    Prinsip utama: kalau ragu, jangan lakukan — log saja
    dan minta manual intervention.
    """

    def __init__(self, config: dict[str, Any]):
        self.enabled = config["remediation"]["enabled"]
        self.tmp_cleanup_days = config["remediation"]["tmp_cleanup_days"]
        self.drop_pagecache = config["remediation"]["drop_pagecache"]

    def _cleanup_tmp(self) -> RemediationResult:
        """
        Hapus file di /tmp yang lebih tua dari tmp_cleanup_days.
        Ini aman karena /tmp memang dirancang untuk file temporary.
        """
        try:
            # Hitung berapa file yang akan dihapus dulu (dry run)
            old_files = list(Path("/tmp").glob("**/*"))
            old_files = [
                f for f in old_files
                if f.is_file()
                and (
                    os.path.getmtime(f)
                    < (
                        __import__("time").time()
                        - self.tmp_cleanup_days * 86400
                    )
                )
            ]

            count = len(old_files)
            total_size_mb = sum(
                f.stat().st_size for f in old_files
            ) / (1024 ** 2)

            if count == 0:
                return RemediationResult(
                    action_taken="tmp_cleanup",
                    success=True,
                    details="Tidak ada file lama di /tmp"
                )

            # Hapus file
            for f in old_files:
                try:
                    f.unlink()
                except PermissionError:
                    pass  # Skip file yang tidak bisa dihapus

            return RemediationResult(
                action_taken="tmp_cleanup",
                success=True,
                details=(
                    f"Berhasil hapus {count} file lama "
                    f"({total_size_mb:.1f}MB) dari /tmp"
                )
            )

        except Exception as e:
            return RemediationResult(
                action_taken="tmp_cleanup",
                success=False,
                details=f"Gagal cleanup /tmp: {e}"
            )

    def _drop_pagecache(self) -> RemediationResult:
        """
        Flush filesystem buffers dan drop pagecache.
        Ini aman — pagecache adalah data yang bisa di-regenerate
        oleh kernel, tidak ada data yang hilang.
        """
        try:
            # sync dulu untuk pastiin semua pending writes selesai
            subprocess.run(
                ["sync"],
                check=True,
                capture_output=True
            )

            # Drop pagecache (nilai 1 = hanya pagecache, bukan slab)
            # Butuh root permission
            cache_file = Path("/proc/sys/vm/drop_caches")
            if cache_file.exists() and os.access(cache_file, os.W_OK):
                cache_file.write_text("1")
                return RemediationResult(
                    action_taken="drop_pagecache",
                    success=True,
                    details="Berhasil sync dan drop pagecache"
                )
            else:
                return RemediationResult(
                    action_taken="drop_pagecache",
                    success=False,
                    details=(
                        "Tidak bisa drop pagecache — "
                        "butuh root permission atau /proc tidak tersedia"
                    )
                )

        except Exception as e:
            return RemediationResult(
                action_taken="drop_pagecache",
                success=False,
                details=f"Gagal drop pagecache: {e}"
            )

    def remediate(self, alert: Alert) -> list[RemediationResult]:
        """
        Tentukan dan jalankan tindakan remediation yang tepat
        berdasarkan jenis alert.
        """
        if not self.enabled:
            logger.info("Auto-remediation dinonaktifkan di config")
            return []

        results = []

        # Remediation untuk disk penuh
        if alert.metric.startswith("disk:"):
            logger.info(
                f"Menjalankan disk remediation untuk {alert.metric}"
            )
            result = self._cleanup_tmp()
            results.append(result)
            logger.info(f"Hasil: {result.details}")

        # Remediation untuk memory tinggi — hanya kalau critical
        elif alert.metric == "memory" and alert.is_critical():
            if self.drop_pagecache:
                logger.info("Menjalankan memory remediation: drop pagecache")
                result = self._drop_pagecache()
                results.append(result)
                logger.info(f"Hasil: {result.details}")

        # CPU tidak ada auto-remediation yang aman
        # — hanya log dan minta manual intervention
        elif alert.metric == "cpu":
            results.append(RemediationResult(
                action_taken="cpu_alert",
                success=True,
                details=(
                    "CPU tinggi terdeteksi. "
                    "Tidak ada auto-remediation untuk CPU — "
                    "cek proses dengan: ps aux --sort=-%cpu | head"
                )
            ))

        return results
