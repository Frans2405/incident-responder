"""
Data models untuk Incident Responder.
Semua struktur data didefinisikan di sini supaya
konsisten dipakai di seluruh codebase.
"""

from dataclasses import dataclass, field
from datetime import datetime
from typing import Literal


# Type alias untuk severity — hanya boleh salah satu dari 3 nilai ini
SeverityLevel = Literal["info", "warning", "critical"]


@dataclass
class Alert:
    """
    Representasi sebuah alert yang dihasilkan ketika
    metric melewati threshold yang ditentukan.
    """
    severity: SeverityLevel
    metric: str          # contoh: "cpu", "memory", "disk:/"
    value: float         # nilai aktual saat ini, contoh: 87.3
    threshold: float     # batas yang dilewati, contoh: 85.0
    message: str         # pesan human-readable
    hostname: str        # dari server mana alert ini berasal
    timestamp: datetime = field(default_factory=datetime.now)

    def is_critical(self) -> bool:
        """Helper untuk cek apakah alert ini level critical."""
        return self.severity == "critical"

    def formatted_value(self) -> str:
        """Return value dalam format persentase yang rapi."""
        return f"{self.value:.1f}%"

    def __str__(self) -> str:
        return (
            f"[{self.severity.upper()}] {self.metric}: "
            f"{self.formatted_value()} (threshold: {self.threshold}%)"
        )


@dataclass
class RemediationResult:
    """
    Hasil dari tindakan auto-remediation.
    Dipakai untuk logging dan audit trail.
    """
    action_taken: str       # apa yang dilakukan
    success: bool           # berhasil atau tidak
    details: str            # detail hasil atau error message
    timestamp: datetime = field(default_factory=datetime.now)
