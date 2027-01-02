# PhotoFrame

A digital picture frame for a Raspberry Pi with a touchscreen. It shows your own photos from a
Samba share and free pictures from Wikimedia Commons, and has screens for radio, TV, the weather, the news,
space, the stars, the earth from a satellite, planes nearby, ships, art, comics, games and the state of the Pi. Family can send photos to it. The screen texts are in Dutch (default) or English.

![A picture from Wikimedia Commons with the weather and the clock](docs/images/photo-clock.png)

| Clock and weather | Space |
|---|---|
| ![Clock and weather](docs/images/weather.png) | ![Space](docs/images/space.png) |

| Radio | TV |
|---|---|
| ![Radio](docs/images/radio.png) | ![TV](docs/images/tv.png) |

| Stars | Earth |
|---|---|
| ![Stars](docs/images/stars.png) | ![Earth](docs/images/earth.png) |

| Planes | Ships |
|---|---|
| ![Planes](docs/images/planes.png) | ![Ships](docs/images/ships.png) |

| Comics | Art |
|---|---|
| ![Comics](docs/images/comics.png) | ![Art](docs/images/art.png) |

| Games | Menu |
|---|---|
| ![Sliding puzzle](docs/images/games.png) | ![Menu](docs/images/menu.png) |

## What it does

- **Photos** from one or more share folders, shuffled, by name, by date taken or as on the share
- **Internet pictures**: landscape, nature, animals and art, with maker and licence
- **Captions** with description, date, place and folder; place names are looked up on the Pi itself
- **Photos from family**, optional: people you allow send them with [Telegram](docs/telegram.md), and they appear at once
- **Swipe** between TV, radio, weather, photos, space, stars, earth, planes, ships, comics, art, games and news, in the order you choose
- **Radio and TV**: 28 Dutch radio stations and 31 free TV channels; the radio goes on behind the photos
- **Weather** with a forecast, air quality and pollen; the temperature and the clock can also be shown over the photos
- **Space**: recent telescope pictures, the next rocket launch, and when the ISS can be seen above your town
- **Stars**: a map of the sky above your town tonight, with constellations, planets and the moon, calculated on the Pi
- **Earth**: a film of the past 12 hours from the Meteosat satellite, of Europe or the whole earth
- **Art**: every day a Dutch masterpiece and a work from the rest of the world, with the quote of the day; also of the past two weeks
- **Planes** above your town, live on a map, with where they come from and go to
- **Ships** under way near Rotterdam, Amsterdam, the Westerschelde, the Waddenzee or your own choice, live on a map with buoys and shipping lanes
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
- [Own user](docs/service.md): run PhotoFrame apart from your own account
- [How do I change…](docs/changing.md): a text, a colour, a button, a new screen
- [Development](docs/development.md): how it is built, files, tests, versions

## Sources

- Pictures: [Wikimedia Commons](https://commons.wikimedia.org), licence shown with each picture
- Weather: [Open-Meteo.com](https://open-meteo.com), CC BY 4.0; air quality and pollen: CAMS ENSEMBLE data provider, through Open-Meteo
- Radio and TV: the free live streams of the broadcasters, straight from them; names and logos, also in the pictures above, belong to them
- Planes: [adsb.fi](https://adsb.fi), for personal use; routes: [adsbdb.com](https://www.adsbdb.com), route data by David Taylor and Jim Mason;
  map: © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright)
- Ships: [Open Waters AIS](https://openwaters.io/ais/), free for non-commercial use, with data of [AISHub](https://www.aishub.net) contributors;
  buoys and shipping lanes: [OpenSeaMap](https://www.openseamap.org), CC BY-SA 2.0. Not for navigation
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

In the screenshots, made on 30 December 2026:

- "Väimela Alajärv 2012 08" by Vaido Otsar, [CC BY-SA 3.0](https://creativecommons.org/licenses/by-sa/3.0/)
- "Cirque de Gavarnie, Haute-Pyrénées, France" by Benh LIEU SONG, cut into pieces, [CC BY-SA 2.0](https://creativecommons.org/licenses/by-sa/2.0/)
- "Bringing hidden stars to light", ESA/Webb, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)
- The earth: contains modified EUMETSAT Meteosat data 2026, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)
- Planes, only airline flights: data from [adsb.fi](https://adsb.fi). Ships: data from [Open Waters AIS](https://openwaters.io/ais/) and [AISHub](https://www.aishub.net) contributors.
  Maps: © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright); sea marks: [OpenSeaMap](https://www.openseamap.org), [CC BY-SA 2.0](https://creativecommons.org/licenses/by-sa/2.0/)
- "Leap Seconds" by Randall Munroe, [xkcd.com](https://xkcd.com), [CC BY-NC 2.5](https://creativecommons.org/licenses/by-nc/2.5/)
- "Riverbank with Trees" by Vincent van Gogh, 1887, Rijksmuseum, public domain; the quote by William Ewart Gladstone from
  [Wikiquote](https://en.wikiquote.org), [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/)
