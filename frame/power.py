"""Restart the Pi or shut it down."""
import logging
import subprocess


def power(action):
    """Restart or shut down the Pi; action: reboot or poweroff."""
    logging.info("power: %s", action)
    command = ["systemctl", "--no-ask-password", action]
    # The first way works for the service (docs/service.md). The second is for your own account:
    # its service manager is allowed to do it, also when the frame was started over SSH.
    for way in (command, ["systemd-run", "--user", "--wait", "--quiet", "--collect", *command]):
        try:
            r = subprocess.run(way, capture_output=True, text=True, timeout=20)
        except (OSError, subprocess.TimeoutExpired) as exc:
            logging.warning("power: %s", exc)
            continue
        if r.returncode == 0:
            return True
        logging.warning("power: %s", r.stderr.strip()[:200])
    return False
