# PhotoFrame

A digital picture frame for a Raspberry Pi with a touchscreen. It shows your own photos from a
Samba share and free pictures from Wikimedia Commons, and has screens for the weather, the news
and the state of the Pi. The screen texts are in Dutch (default) or English.

![A picture from Wikimedia Commons with the clock](docs/images/photo-clock.png)

| Clock and weather | News |
|---|---|
| ![Clock and weather](docs/images/weather.png) | ![News](docs/images/news.png) |

## What it does

- **Photos** from one or more share folders, shuffled, by name, by date taken or as on the share
- **Internet pictures**: landscape, nature, animals and art, with maker and licence
- **Captions** with description, date, place and folder; place names are looked up on the Pi itself
- **Swipe** between news, weather, photos and status
- **Zoom in** on a photo, in more detail than the slideshow shows
- **Screen** brightness by day, evening and night; it can follow the sun
- **Offline photos**, optional, for when the share is away
- Restarts its own browser when that hangs

It only reads from the share, and its web server can be reached only from the Pi itself.

## Quick start

```sh
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
cp config.example.toml config.toml      # add your share folders
cp .env.example .env && chmod 600 .env  # user and password of the share
.venv/bin/python tools/get_places.py    # optional: place names in captions
./start.sh
```

## Documentation

- [Installation](docs/installation.md): what you need, starting at boot, updating, solving problems
- [Use](docs/usage.md): every screen and setting
- [Configuration](docs/configuration.md): `config.toml` and `.env`
- [Development](docs/development.md): how it is built, files, tests, versions

## Sources

- Pictures: [Wikimedia Commons](https://commons.wikimedia.org), licence shown with each picture
- Weather: [Open-Meteo.com](https://open-meteo.com), CC BY 4.0
- Place names: [GeoNames.org](https://www.geonames.org), CC BY 4.0
- News: the feeds you choose; [NU.nl](https://www.nu.nl) by default

The photo above is "Cuernos del Paine in Torres del Paine National Park" by Pedro Szekely,
[CC BY-SA 2.0](https://creativecommons.org/licenses/by-sa/2.0/). The headlines and pictures in the
news screenshot belong to NU.nl and its photographers.
