"""
Tests untuk AlertManager — terutama cooldown logic.
"""

import pytest
from datetime import datetime, timedelta
from unittest.mock import patch, MagicMock
from src.alertmanager import AlertManager
from src.models import Alert


MOCK_CONFIG = {
    "slack_webhook": "https://hooks.slack.com/services/FAKE/URL",
    "cooldown_minutes": 15,
}


@pytest.fixture
def manager():
    return AlertManager(MOCK_CONFIG)


@pytest.fixture
def sample_alert():
    return Alert(
        severity="warning",
        metric="cpu",
        value=75.0,
        threshold=70.0,
        message="CPU tinggi: 75%",
        hostname="test-server"
    )


class TestCooldownLogic:

    def test_first_alert_not_in_cooldown(self, manager, sample_alert):
        """Alert pertama untuk metric baru tidak boleh kena cooldown."""
        assert manager._is_in_cooldown("cpu") is False

    def test_alert_in_cooldown_after_sent(self, manager, sample_alert):
        """Setelah alert dikirim, metric masuk cooldown."""
        # Simulasikan alert yang sudah dikirim
        manager._last_alerted["cpu"] = datetime.now()
        assert manager._is_in_cooldown("cpu") is True

    def test_alert_not_in_cooldown_after_period_expires(self, manager):
        """Setelah cooldown period habis, alert boleh dikirim lagi."""
        # Simulasikan alert yang dikirim 20 menit lalu
        # (cooldown 15 menit, jadi seharusnya sudah bisa alert lagi)
        manager._last_alerted["cpu"] = (
            datetime.now() - timedelta(minutes=20)
        )
        assert manager._is_in_cooldown("cpu") is False


class TestSlackSending:

    @patch("src.alertmanager.requests.post")
    def test_alert_sent_successfully(self, mock_post, manager, sample_alert):
        """Alert harus terkirim kalau tidak dalam cooldown."""
        mock_post.return_value = MagicMock(status_code=200)
        mock_post.return_value.raise_for_status = MagicMock()

        result = manager.send_alert(sample_alert)

        assert result is True
        mock_post.assert_called_once()

    @patch("src.alertmanager.requests.post")
    def test_alert_skipped_in_cooldown(self, mock_post, manager, sample_alert):
        """Alert tidak boleh dikirim kalau masih dalam cooldown."""
        manager._last_alerted["cpu"] = datetime.now()

        result = manager.send_alert(sample_alert)

        assert result is False
        mock_post.assert_not_called()  # Slack tidak boleh dihubungi

    @patch("src.alertmanager.requests.post",
           side_effect=Exception("Connection error"))
    def test_connection_error_returns_false(
        self, mock_post, manager, sample_alert
    ):
        """Error koneksi tidak boleh crash program — return False saja."""
        result = manager.send_alert(sample_alert)
        assert result is False
