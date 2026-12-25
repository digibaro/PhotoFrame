# PhotoFrame

A digital picture frame for a Raspberry Pi with a touchscreen. It shows your own photos from a
Samba share and free pictures from Wikimedia Commons, and has screens for the weather, the news,
space, art, comics and the state of the Pi. The screen texts are in Dutch (default) or English.

![A picture from Wikimedia Commons with the clock](docs/images/photo-clock.png)

| Clock and weather | News |
|---|---|
| ![Clock and weather](docs/images/weather.png) | ![News](docs/images/news.png) |

| Space | Art |
|---|---|
| ![Space](docs/images/space.png) | ![Art](docs/images/art.png) |

## What it does

- **Photos** from one or more share folders, shuffled, by name, by date taken or as on the share
- **Internet pictures**: landscape, nature, animals and art, with maker and licence
- **Captions** with description, date, place and folder; place names are looked up on the Pi itself
- **Swipe** between weather, photos, space, comics, art, status and news, in the order you choose
- **Space**: recent telescope pictures, the next rocket launch, and when the ISS can be seen above your town
- **Art**: every day a Dutch masterpiece and a work from the rest of the world, with the quote of the day; also of the past two weeks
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
- Space: [ESA/Hubble](https://esahubble.org), [ESA/Webb](https://esawebb.org) and [ESO](https://www.eso.org), CC BY 4.0;
  launches from [The Space Devs](https://thespacedevs.com), the orbit of the ISS from [CelesTrak](https://celestrak.org)
- Art: [Rijksmuseum](https://www.rijksmuseum.nl) and [The Met](https://www.metmuseum.org), works in the public domain;
  quotes from [Wikiquote](https://en.wikiquote.org), CC BY-SA 4.0
- Comics: the feeds you choose; [Work Chronicles](https://workchronicles.com) and [xkcd](https://xkcd.com) (CC BY-NC 2.5) by default
- News: the feeds you choose; [NU.nl](https://www.nu.nl) by default

The photo above is "Cuernos del Paine in Torres del Paine National Park" by Pedro Szekely,
[CC BY-SA 2.0](https://creativecommons.org/licenses/by-sa/2.0/). The headlines and pictures in the
news screenshot belong to NU.nl and its photographers.
