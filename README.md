

# incident-responder

![CI](https://github.com/[Frans2405]/incident-responder/actions/workflows/test.yml/badge.svg)
![Python](https://img.shields.io/badge/python-3.8%2B-blue)
![License](https://img.shields.io/badge/license-MIT-green)

incident-responder merupakan lightweight incident response daemon berbasis Python yang dirancang untuk melakukan monitoring resource server secara terus-menerus. Sistem ini memantau penggunaan CPU, memory, dan disk dalam interval tertentu, lalu otomatis mengirim alert ke Slack ketika penggunaan resource melewati threshold yang sudah ditentukan.
Selain sekadar monitoring, project ini juga dilengkapi mekanisme cooldown suppression agar alert tidak spam ketika kondisi server sedang tidak stabil. Jadi, notifikasi tetap informatif tanpa bikin channel Slack penuh alert yang sama berulang kali.

---
> ![Slack Alert](docs/slack-alert.png)
> ![Slack Alert](docs/slack-alert2.png)

---

## Features

- **Real-time monitoring** — polls CPU, memory, and disk every N seconds (configurable)
- **Slack notifications** — structured Block Kit messages with severity levels (🔴 critical / 🟡 warning)
- **Cooldown suppression** — prevents duplicate alerts for the same metric within a configurable window
- **Auto-remediation** — safely cleans `/tmp` and drops pagecache when thresholds are exceeded
- **Config-driven** — all thresholds tunable via `config.yaml`, no code changes needed
- **Graceful shutdown** — handles `SIGINT` / `SIGTERM` cleanly
- **Full test coverage** — unit tests with mocked psutil and requests

---

## How It Works

```
┌─────────────────────────────────────────────────────┐
│                   Polling Loop (every 30s)           │
│                                                      │
│  MetricsCollector        AlertManager                │
│  ┌─────────────┐         ┌──────────────────┐        │
│  │ check_cpu   │──alert──▶ cooldown check   │        │
│  │ check_mem   │         │ send to Slack    │        │
│  │ check_disk  │         └──────────────────┘        │
│  └─────────────┘                                     │
│         │                AutoRemediator              │
│         │                ┌──────────────────┐        │
│         └────────alert───▶ cleanup /tmp     │        │
│                          │ drop pagecache   │        │
│                          └──────────────────┘        │
└─────────────────────────────────────────────────────┘
```

Ada beberapa keputusan desain yang sengaja dibuat supaya sistem tetap aman dan realistis dipakai di environment production:

1. Threshold dibuat configurable supaya lebih fleksibel dan tidak perlu ubah source code ketika ingin tuning alert.
2. Cooldown mechanism digunakan untuk menghindari spam alert dalam waktu singkat.
3. Auto-remediation dibatasi hanya untuk tindakan yang relatif aman dan reversible.
---

## Project Structure

```
incident-responder/
├── src/
│   ├── __init__.py
│   ├── models.py          # Alert and RemediationResult dataclasses
│   ├── collector.py       # Reads CPU/memory/disk via psutil
│   ├── alertmanager.py    # Cooldown logic + Slack webhook sender
│   ├── remediator.py      # Safe auto-remediation actions
│   └── main.py            # Orchestrator + polling loop
├── tests/
│   ├── __init__.py
│   ├── test_collector.py  # Unit tests with mocked psutil
│   ├── test_alertmanager.py  # Cooldown + Slack sending tests
│   └── test_remediator.py
├── .github/
│   └── workflows/
│       └── test.yml       # CI: runs pytest on every push
├── config.example.yaml    # Template config (safe to commit)
├── requirements.txt
└── README.md
```

---

## Installation

**1. Clone the repo**

```bash
git clone https://github.com/[username]/incident-responder.git
cd incident-responder
```

**2. Create and activate virtual environment**

```bash
python3 -m venv venv
source venv/bin/activate  # Linux/macOS
```

**3. Install dependencies**

```bash
pip install -r requirements.txt
```

**4. Setup Slack webhook**

- Buka [api.slack.com/apps](https://api.slack.com/apps)
- Buat slack App baru  → Enable **Incoming Webhooks**
- Tambahkan webhook ke workspace dan copy URL

**5. Configure**

```bash
cp config.example.yaml config.yaml
nano config.yaml  # paste your Slack webhook URL
```

---

## Configuration

Seluruh konfigurasi aplikasi dikontrol melalui config.yaml:

```yaml
# Slack webhook URL from api.slack.com/apps
slack_webhook: "https://hooks.slack.com/services/YOUR/WEBHOOK/URL"

# Display name in alert messages
hostname_label: "my-server"

# How often to check metrics (seconds)
poll_interval: 30

# How long before the same metric can alert again (minutes)
cooldown_minutes: 15

# Alert thresholds (percentage)
thresholds:
  cpu:
    warning: 70
    critical: 90
  memory:
    warning: 80
    critical: 95
  disk:
    warning: 85
    critical: 95

# Auto-remediation settings
remediation:
  enabled: true
  tmp_cleanup_days: 7      # delete /tmp files older than N days
  drop_pagecache: true     # drop pagecache on critical memory (requires root)
```

> config.yaml sebaiknya dimasukkan ke .gitignore karena berisi credential webhook Slack
---
## Usage

**Untuk menjalankan aplikasi:**

```bash
python -m src.main
```

**Contoh log ketika aplikasi berjalan**

```
2026-05-08 12:36:00 [INFO] src.main: Incident Responder started | Poll interval: 30s | Checking: CPU, Memory, Disk
2026-05-08 12:36:01 [INFO] src.alertmanager: Alert terkirim: [warning] cpu = 0.7%
2026-05-08 12:36:02 [INFO] src.main: 2 alert(s) dikirim ke Slack
2026-05-08 12:36:33 [INFO] src.alertmanager: Alert untuk 'cpu' di-skip (cooldown: 14 menit lagi)
```

**Untuk menghentikan aplikasi**

```
Ctrl+C
```

---

## Running Tests

```bash
pytest tests/ -v
```

Expected output:

```
tests/test_alertmanager.py::TestCooldownLogic::test_first_alert_not_in_cooldown PASSED
tests/test_alertmanager.py::TestCooldownLogic::test_alert_in_cooldown_after_sent PASSED
tests/test_alertmanager.py::TestCooldownLogic::test_alert_not_in_cooldown_after_period_expires PASSED
tests/test_alertmanager.py::TestSlackSending::test_alert_sent_successfully PASSED
tests/test_alertmanager.py::TestSlackSending::test_alert_skipped_in_cooldown PASSED
tests/test_alertmanager.py::TestSlackSending::test_connection_error_returns_false PASSED
tests/test_collector.py::TestCPUCheck::test_critical_cpu_generates_alert PASSED
tests/test_collector.py::TestCPUCheck::test_warning_cpu_generates_alert PASSED
tests/test_collector.py::TestCPUCheck::test_normal_cpu_no_alert PASSED
tests/test_collector.py::TestCPUCheck::test_alert_hostname_is_correct PASSED
tests/test_collector.py::TestMemoryCheck::test_critical_memory_generates_alert PASSED
tests/test_collector.py::TestMemoryCheck::test_normal_memory_no_alert PASSED
tests/test_collector.py::TestDiskCheck::test_full_disk_generates_alert PASSED
tests/test_collector.py::TestDiskCheck::test_tmpfs_is_skipped PASSED

14 passed in 0.27s
```

---

## Slack Alert Format

Ketika threshold terlewati, sistem akan mengirim alert dengan format seperti berikut:

```
🔴 [CRITICAL] memory
────────────────────────────────
Server:         my-server
Metric:         memory
Current Value:  21.2%
Threshold:      15%

Detail: Memory usage tinggi: 21.2% (0.8GB / 3.8GB)
🕐 2026-05-08 12:36:01 | Cooldown: 15 menit

```
>![Slack Alert](docs/slack-alert.png)
>![Slack Alert](docs/slack-alert2.png)

---

## Auto-Remediation Behavior

| Metric | Condition | Action |
|--------|-----------|--------|
| Disk | warning or critical | Delete files in `/tmp` older than `tmp_cleanup_days` |
| Memory | critical only | Sync buffers + drop pagecache (requires root) |
| CPU | any | Log only — no safe automated action for CPU spikes |

> **Kenapa dibuat cukup konservatif?**Karena automated action yang terlalu agresif justru berpotensi menimbulkan masalah baru. Oleh sebab itu, remediation di project ini sengaja dibatasi hanya untuk tindakan yang relatif aman dan masih bisa diaudit.

---

## Tech Stack

| Tool | Purpose |
|------|---------|
| Python 3.8+ | Core language |
| psutil | System metrics (CPU, memory, disk) |
| requests | HTTP POST to Slack webhook |
| PyYAML | Config file parsing |
| pytest + pytest-mock | Unit testing with mocked dependencies |
| GitHub Actions | CI on every push |

---

## Author

**Frans Nikolas Pakpahan**


---

## License

MIT

