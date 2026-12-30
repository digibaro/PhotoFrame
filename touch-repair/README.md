# Touchscreen repair

A small service for the 7 inch Raspberry Pi touchscreen (DSI, driver `edt_ft5x06`). After every boot it checks whether touch is
stuck, and if so restarts the touch driver. It also keeps the system logs, so that a bad boot can be looked at afterwards.

It is separate from PhotoFrame: it runs as root, starts by itself, and also helps when PhotoFrame is not running.

- [The problem](#the-problem) · [What it does](#what-it-does) · [Setup](#setup) · [Configuration](#configuration)
- [Daily use](#daily-use) · [When touch does not work](#when-touch-does-not-work) · [Remove](#remove) · [For developers](#for-developers)

## The problem

After some boots the picture is fine, but touching does nothing. Seen on 29 December 2026 (Pi 4B, kernel 6.18.65):

1. The driver found the touch chip normally.
2. The chip reported one finger on the screen, at the right edge near the top (788, 83).
3. When a finger is reported at the start, the driver does not trust it. It ignores every touch with the same number of fingers until
   that number changes (`init_td_status` in `edt-ft5x06.c`). So one finger did nothing, for at least 6 minutes.
4. When the chip reported the finger as released, touch worked at once.

This was measured on one boot. That earlier bad boots had the same cause is likely, but not proven: their logs were not kept.
Why the chip reports that finger is not known. Something that presses on the edge of the screen can do it, or a finger on
the screen while it starts.

## What it does

At every boot:

1. Wait until the touchscreen is there (at most 30 seconds), then 3 seconds more.
2. Look for 3 seconds. The screen is fine when Linux has received a touch, or when the chip reports no finger.
3. When the chip keeps reporting a finger and Linux receives nothing: let go of the chip and take it again. The driver then resets the chip.
4. Check again, and repeat at most 3 times.
5. Write the result in the log, and stop. Nothing keeps running.

The picture stays on during a repair. Touch is away for about 5 seconds.

Until the first touch after its start the chip reports 15 fingers, which is impossible. That blocks nothing, because a real touch changes the
number. Versions before 30 December 2026 took it for a stuck finger: a log with `15 finger(s)` was a false alarm.

**Limits:** it checks once per boot, not later. It cannot repair a loose cable or something that keeps pressing on the screen; the
log then says where.

## Setup

Needs Raspberry Pi OS with systemd and Python 3, which are there already. In this folder:

```sh
sudo ./install.sh
```

A reboot is not needed. Run it again after changing a file here; your settings in `/etc/default/touch-repair` stay.

| Installed file | Task |
|---|---|
| `/usr/local/sbin/touch-repair` | The program (`touch_repair.py`) |
| `/etc/systemd/system/touch-repair.service` | Starts it at boot |
| `/etc/default/touch-repair` | Settings |
| `/etc/systemd/journald.conf.d/50-keep-logs.conf` | Keeps the logs |
| `/usr/local/share/doc/touch-repair/README.md` | This text |

Existing system files are not changed. When `/var/log/journal` already holds more than 90 MB, the installer first moves those logs to
`/var/log/journal-before-<date>`, because the limit would delete them.

## Configuration

### The service: /etc/default/touch-repair

```sh
sudo nano /etc/default/touch-repair
```

| Setting | Default | Allowed | Meaning |
|---|---|---|---|
| `TOUCH_WAIT` | 30 | 1-120 | Longest time to wait for the touchscreen at boot, in seconds |
| `TOUCH_SETTLE` | 3 | 1-60 | Rest before each check, in seconds |
| `TOUCH_TRIES` | 3 | 0-10 | How often the driver may be restarted; 0 = only write in the log |

Changes count from the next boot, or at once with `sudo systemctl start touch-repair`.

### The logs: /etc/systemd/journald.conf.d/50-keep-logs.conf

| Setting | Value | Meaning |
|---|---|---|
| `Storage` | `persistent` | Keep logs on the SD card. Raspberry Pi OS uses `volatile`: in memory, gone after a restart |
| `SystemMaxUse` | `100M` | Most space to use; the oldest logs go first |

After a change: `sudo systemctl restart systemd-journald`. This writes a little more to the SD card.

## Daily use

| Command | What it does |
|---|---|
| `touch-repair --check` | Only look. Without `sudo` when your user is in the groups `i2c` and `input`, as on Raspberry Pi OS |
| `sudo touch-repair --force` | Restart the touch driver now |
| `sudo systemctl start touch-repair` | The same check as at boot |
| `journalctl -u touch-repair -b` | Result of this boot |
| `journalctl -u touch-repair` | Results of all kept boots |

(`touch-repair` is in `/usr/local/sbin`. If it is not found, type the whole path.)

| In the log | Meaning |
|---|---|
| `ok: the chip reports no finger` | Fine |
| `ok: not touched since the start` | Fine; the chip has no position yet |
| `ok: Linux receives touches` | Fine, the screen was touched already |
| `stuck: the chip keeps reporting 1 finger(s) ...` | The problem was found; the repair follows |
| `repaired after 1 restart(s) of the driver` | Solved |
| `not repaired; does something press ...` | Look at that place on the screen |
| `no answer: the chip does not answer` | Connection problem; a driver restart is tried |
| `no touchscreen found within 30 s` | The driver did not find the chip: check the flat cable |

## When touch does not work

1. Do not cut the power yet. Log in over SSH or use a keyboard, and save what happened:

   ```sh
   touch-repair --check
   journalctl -u touch-repair -b
   journalctl -k -b | grep -iE "ft5x06|i2c|voltage"
   ```

2. Try `sudo touch-repair --force`.
3. Look whether a case, tape or cable presses on the place in the log. Positions count from the left and the top, 800 x 480.
4. If it stays: shut down, take the power off for 30 seconds, and check the flat cable at both ends.

To look back at an earlier boot: `journalctl --list-boots`, then `journalctl -k -b -1` for the one before this.
Logs that were moved aside: `sudo journalctl --directory=/var/log/journal-before-<date> --list-boots`.

## Remove

Only switch it off:

```sh
sudo systemctl disable touch-repair
```

Remove everything, including the log setting:

```sh
sudo ./install.sh --remove
```

Kept logs stay in `/var/log/journal`, and those moved aside in `/var/log/journal-before-<date>`. Delete them by hand when you do not need them.

## For developers

```sh
python3 test_touch_repair.py
```

The tests use a pretend chip. The chip is read through `/dev/i2c-10`, address 0x38, registers 0 to 6: register 2 is the number of
fingers. The service reads it only a few times, because the driver uses the same wires; many reads gave `Unable to fetch data, error: -5` in the
kernel log. Whether Linux felt a touch comes from the last position of the input device, which is 0, 0 until the first one.
