# PhotoFrame

A digital picture frame for a Raspberry Pi with a touchscreen. It shows your own photos from a
Samba share and free pictures from Wikimedia Commons, and has screens for the weather, the news,
space, the stars, the earth from a satellite, planes nearby, art, comics, games and the state of the Pi. Family can send photos to it. The screen texts are in Dutch (default) or English.

![A picture from Wikimedia Commons with the clock](docs/images/photo-clock.png)

| Clock and weather | Space |
|---|---|
| ![Clock and weather](docs/images/weather.png) | ![Space](docs/images/space.png) |

| Stars | Earth |
|---|---|
| ![Stars](docs/images/stars.png) | ![Earth](docs/images/earth.png) |

| Planes | Games |
|---|---|
| ![Planes](docs/images/planes.png) | ![Sliding puzzle](docs/images/games.png) |

| Comics | Art |
|---|---|
| ![Comics](docs/images/comics.png) | ![Art](docs/images/art.png) |

## What it does

- **Photos** from one or more share folders, shuffled, by name, by date taken or as on the share
- **Internet pictures**: landscape, nature, animals and art, with maker and licence
- **Captions** with description, date, place and folder; place names are looked up on the Pi itself
- **Photos from family**, optional: people you allow send them with [Telegram](docs/telegram.md), and they appear at once
- **Swipe** between weather, photos, space, stars, earth, planes, comics, art, games, news and status, in the order you choose
- **Weather** with a forecast, air quality and pollen
- **Space**: recent telescope pictures, the next rocket launch, and when the ISS can be seen above your town
- **Stars**: a map of the sky above your town tonight, with constellations, planets and the moon, calculated on the Pi
- **Earth**: a film of the past 12 hours from the Meteosat satellite, of Europe or the whole earth
- **Art**: every day a Dutch masterpiece and a work from the rest of the world, with the quote of the day; also of the past two weeks
- **Planes** above your town, live on a map, with where they come from and go to
- **Games** with your own photos: a quiz, a sliding puzzle and memory
- **Control with the phone**, optional: for people you allow, through Telegram
- **Update** from the screen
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
tools/add_icon.sh                       # optional: icon on the desktop and in the menu
./start.sh                              # stop with ./stop.sh
```

## Documentation

- [Installation](docs/installation.md): what you need, starting at boot, updating, solving problems
- [Use](docs/usage.md): every screen and setting
- [Photos from family](docs/telegram.md): making a Telegram bot
- [Configuration](docs/configuration.md): `config.toml` and `.env`
- [Touchscreen repair](touch-repair/README.md): separate, optional service for when touch does not work after a boot
- [Development](docs/development.md): how it is built, files, tests, versions

## Sources

- Pictures: [Wikimedia Commons](https://commons.wikimedia.org), licence shown with each picture
- Weather: [Open-Meteo.com](https://open-meteo.com), CC BY 4.0; air quality and pollen: CAMS ENSEMBLE data provider, through Open-Meteo
- Planes: [adsb.fi](https://adsb.fi), for personal use; routes: [adsbdb.com](https://www.adsbdb.com), route data by David Taylor and Jim Mason;
  map: © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright)
- Place names: [GeoNames.org](https://www.geonames.org), CC BY 4.0
- Space: [ESA/Hubble](https://esahubble.org), [ESA/Webb](https://esawebb.org) and [ESO](https://www.eso.org), CC BY 4.0;
  launches from [The Space Devs](https://thespacedevs.com), the orbit of the ISS from [CelesTrak](https://celestrak.org)
- Earth: Meteosat, © [EUMETSAT](https://www.eumetsat.int), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) by its [data policy](https://www.eumetsat.int/legal-framework/data-policy)
- Stars and constellations: [d3-celestial](https://github.com/ofrohn/d3-celestial) by Olaf Frohn, [BSD licence](frame/stars.LICENSE)
- Icons: [Material Design Icons](https://pictogrammers.com/library/mdi/) by Pictogrammers, [Apache License 2.0](web/icons.LICENSE)
- Art: [Rijksmuseum](https://www.rijksmuseum.nl) and [The Met](https://www.metmuseum.org), works in the public domain;
  quotes from [Wikiquote](https://en.wikiquote.org), CC BY-SA 4.0
- Comics: the feeds you choose; [Work Chronicles](https://workchronicles.com) and [xkcd](https://xkcd.com) (CC BY-NC 2.5) by default
- News: the feeds you choose; [NU.nl](https://www.nu.nl) by default

In the screenshots:

- "Grand canyon march 2013" by Tomascastelazo, [CC BY-SA 3.0](https://creativecommons.org/licenses/by-sa/3.0/)
- "Bringing hidden stars to light", ESA/Webb, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)
- The earth on 25 December 2026: contains modified EUMETSAT Meteosat data 2026, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)
- "Julian Alps from Vrsic Pass (3)" by Krzysztof Golik, cut into pieces, [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/)
- Planes on 30 December 2026, only airline flights: data from [adsb.fi](https://adsb.fi), map © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright)
- "Landing Rockets" by Randall Munroe, [xkcd.com](https://xkcd.com), [CC BY-NC 2.5](https://creativecommons.org/licenses/by-nc/2.5/)
- "Portret van een vrouw, waarschijnlijk Maria Trip" by Rembrandt van Rijn, 1639, Rijksmuseum, public domain
