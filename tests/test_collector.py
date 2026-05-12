"""
Tests untuk MetricsCollector.
Semua psutil calls di-mock supaya test tidak bergantung
pada kondisi mesin yang sedang dipakai.
"""

import pytest
from unittest.mock import patch, MagicMock
from src.collector import MetricsCollector


# Config dummy untuk testing
MOCK_CONFIG = {
    "thresholds": {
        "cpu":    {"warning": 70, "critical": 90},
        "memory": {"warning": 80, "critical": 95},
        "disk":   {"warning": 85, "critical": 95},
    }
}


@pytest.fixture
def collector():
    """Buat instance MetricsCollector untuk dipakai di tests."""
    return MetricsCollector(MOCK_CONFIG, hostname="test-server")


class TestCPUCheck:

    @patch("src.collector.psutil.cpu_percent", return_value=95.0)
    def test_critical_cpu_generates_alert(self, mock_cpu, collector):
        """CPU 95% harus generate alert critical."""
        alerts = collector.check_cpu()
        assert len(alerts) == 1
        assert alerts[0].severity == "critical"
        assert alerts[0].metric == "cpu"
        assert alerts[0].value == 95.0

    @patch("src.collector.psutil.cpu_percent", return_value=75.0)
    def test_warning_cpu_generates_alert(self, mock_cpu, collector):
        """CPU 75% harus generate alert warning."""
        alerts = collector.check_cpu()
        assert len(alerts) == 1
        assert alerts[0].severity == "warning"

    @patch("src.collector.psutil.cpu_percent", return_value=50.0)
    def test_normal_cpu_no_alert(self, mock_cpu, collector):
        """CPU 50% tidak boleh generate alert apapun."""
        alerts = collector.check_cpu()
        assert len(alerts) == 0

    @patch("src.collector.psutil.cpu_percent", return_value=95.0)
    def test_alert_hostname_is_correct(self, mock_cpu, collector):
        """Alert harus menyertakan hostname yang benar."""
        alerts = collector.check_cpu()
        assert alerts[0].hostname == "test-server"


class TestMemoryCheck:

    @patch("src.collector.psutil.virtual_memory")
    def test_critical_memory_generates_alert(self, mock_mem, collector):
        """Memory 96% harus generate alert critical."""
        mock_mem.return_value = MagicMock(
            percent=96.0,
            used=8 * 1024**3,   # 8GB
            total=8 * 1024**3   # 8GB total
        )
        alerts = collector.check_memory()
        assert len(alerts) == 1
        assert alerts[0].severity == "critical"

    @patch("src.collector.psutil.virtual_memory")
    def test_normal_memory_no_alert(self, mock_mem, collector):
        """Memory 60% tidak boleh generate alert."""
        mock_mem.return_value = MagicMock(
            percent=60.0,
            used=4 * 1024**3,
            total=8 * 1024**3
        )
        alerts = collector.check_memory()
        assert len(alerts) == 0


class TestDiskCheck:

    @patch("src.collector.psutil.disk_partitions")
    @patch("src.collector.psutil.disk_usage")
    def test_full_disk_generates_alert(
        self, mock_usage, mock_partitions, collector
    ):
        """Disk 90% harus generate alert warning."""
        mock_partitions.return_value = [
            MagicMock(mountpoint="/", fstype="ext4")
        ]
        mock_usage.return_value = MagicMock(
            percent=90.0,
            free=10 * 1024**3
        )
        alerts = collector.check_disk()
        assert len(alerts) == 1
        assert "disk:/" in alerts[0].metric

    @patch("src.collector.psutil.disk_partitions")
    def test_tmpfs_is_skipped(self, mock_partitions, collector):
        """tmpfs tidak boleh dicek karena bukan storage nyata."""
        mock_partitions.return_value = [
            MagicMock(mountpoint="/tmp", fstype="tmpfs")
        ]
        alerts = collector.check_disk()
        assert len(alerts) == 0
