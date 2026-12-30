# PhotoFrame under its own user

PhotoFrame opens pictures and news from the internet. When it runs under its own user, a mistake in it cannot reach your own files,
and it cannot use `sudo`. This is optional but recommended.

## Install, or bring a new version there

First make `config.toml` and `.env`; see [Installation](installation.md). Then, in the folder of the project:

```sh
sudo tools/install_service.sh
./start.sh
```

Run it again after you changed the program in your own folder. Settings, photos and choices of the installed copy stay.
Commit your changes first: **Update** on the screen refuses when the installed copy has changes that are not in git.

## What it makes

| What | Owner | Task |
|---|---|---|
| User `photoframe` | | No password, no login, no `sudo` |
| `/opt/photoframe` | photoframe | The copy that runs, with its own `config.toml`, `.env` and `data/` |
| `/etc/systemd/system/photoframe.service` | root | Starts it at boot, and lets it write only in its own folder |
| `/etc/polkit-1/rules.d/50-photoframe.rules` | root | It may restart and shut down the Pi; you may start and stop PhotoFrame without `sudo` |
| `/usr/local/bin/photoframe` | root | Copy of `frame/browser.py`: shows the browser on your desktop |

The browser runs under your own account, because only that can reach the desktop. It opens only the page of PhotoFrame.
PhotoFrame cannot change the program that starts the browser. **Update** on the screen renews `/opt/photoframe`, not the four files
that belong to root; run the install script again when `service/` or `frame/browser.py` changed.

## Every day

| To do | How |
|---|---|
| Start, stop | The icon on the desktop, **Close PhotoFrame**, `./start.sh`, `./stop.sh` |
| Change settings | `nano /opt/photoframe/config.toml`, then stop and start |
| Change the password or token | `sudoedit /opt/photoframe/.env`, then stop and start |
| Read the log | `journalctl -t photoframe -b` |
| See whether it runs | `systemctl status photoframe` |

`config.toml`, `.env` and `data/` in your own folder are no longer used.

## Undo

```sh
sudo tools/install_service.sh --remove
```

PhotoFrame then runs under your own account again, with the old settings in your own folder. `/opt/photoframe` stays; the script shows
how to delete it.
