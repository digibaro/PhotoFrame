# Configuration

Settings that you change on the screen are kept in `data/state.json`. The rest is in two files that are not in git.
Restart PhotoFrame after changing them.

## .env

```sh
FRAME_SMB_USER=
FRAME_SMB_PASSWORD=
FRAME_TELEGRAM_TOKEN=
```

User and password for the shares. Leave both empty for a guest share. An account that can only read is enough.
The token is for [photos from family](telegram.md); leave it empty to do without. Keep the file private: `chmod 600 .env`.

## config.toml

Start from [config.example.toml](../config.example.toml). What you leave out keeps the value from that example.
A section such as `[internet.groups]` or `[news.feeds]` replaces the whole one from the example.

| Setting | Meaning |
|---|---|
| `seconds_per_picture` | Time per photo until you choose another on the screen; at least 5 |
| `captions` | Captions on or off until you choose on the screen |
| `width`, `height` | Size of the screen in pixels |
| `screens` | The screens from left to right; leave out what you do not want. `photos` is always there; the status is in the settings |
| `port` | Port of the web server, reachable only from the Pi |
| `[samba]` `port` | Port of the file server, normally 445 |
| `[samba]` `rescan_minutes` | How often folders are checked for new photos |

### Order of the screens

```toml
screens = ["tv", "radio", "clock", "photos", "space", "sky", "earth", "planes", "ships", "comics", "art", "games", "news"]
```

From left to right. Move the names to change the order, or leave one out. This line must be above the first `[...]`.

### Radio and TV

```toml
[radio.stations]
"NPO Radio 2" = ["https://icecast.omroep.nl/radio2-bb-mp3", "https://www.nporadio2.nl/apple-touch-icon.png"]
"My station" = "https://example.org/stream.mp3"

[tv.channels]
"RTV Utrecht" = "https://d18rwjdhpr8dcw.cloudfront.net/live/rtvutrecht/rtvutrecht/index.m3u8"
```

The name, the address of the stream and, if you like, that of a logo (PNG or JPEG). For radio MP3 or AAC, for TV a free HLS
stream (`.m3u8`). Your own list replaces the whole standard list of `config.example.toml`, so copy from there what you want
to keep. The streams are the broadcasters' own; when one changes its address, only this line has to be changed.

### When the next one comes

```toml
[change_minutes]         # when the next one comes by itself; 0 = never, only with the buttons
space = 2
art = 2
comics = 5
```

For the photos this is the button **Every ...** on the screen.

### Share folders

Each line becomes a button. **Choose folder** can open everything on the same shares.

```toml
[samba.folders]
Family = "//server/photos/Family"
Holiday = "//server/photos/Holiday"
```

### Towns for the weather

Your own towns come before the built-in ones: latitude, longitude.

```toml
[weather.places]
"My village" = [52.12, 5.34]
```

### Areas for the ships

Each line is a button on the ships screen: latitude and longitude of the middle, and the zoom. 10 shows about 75 km, 11 about 38 km and
12 about 19 km from left to right. At most 11; the area around the town of the weather is always there.

```toml
[ships.areas]
"Rotterdam" = [51.90, 4.17, 11]
```

### News

Any RSS or Atom feed on the internet. Several feeds are mixed, newest first. Addresses inside your home network are refused.

```toml
[news]
minutes = 15    # at least 5

[news.feeds]
"NU.nl" = "https://www.nu.nl/rss/Algemeen"
```

### Space and comics

RSS or Atom feeds with pictures.

```toml
[space.feeds]
"ESA/Hubble" = "https://esahubble.org/images/potw/feed/"

[comics.feeds]
"xkcd" = "https://xkcd.com/rss.xml"
```

### Photos from family

```toml
[telegram]
most = 500    # photos to keep on the Pi; the oldest makes room
```

### Internet pictures

Each line is a button with pages on commons.wikimedia.org. `/*` means the page and all pages below it, and `Category:...`
works too. Lists are kept for a week.

```toml
[internet.groups]
Landscape = ["Commons:Featured pictures/Places/Natural/*"]
Flowers = ["Category:Featured pictures of flowers"]
```

## What is sent to the internet

| To | What |
|---|---|
| EUMETSAT | Requests for satellite pictures, always the same area; day and night, about 10 MB a day. Not when you leave `earth` out |
| Update (GitHub, or where you cloned from) | A question for a newer version, only when you tap **Update** |
| Telegram | Requests for new messages and answers to the senders, only when a token is set |
| Wikimedia Commons | Requests for pictures, when an internet group is on |
| Open-Meteo.com | The coordinates of the chosen town, while the weather is shown, also over the photos; for the weather, air quality and pollen |
| adsb.fi | The coordinates of the chosen town, every 10 seconds while the planes are shown |
| adsbdb.com | The flight number of the plane in the box, while the planes are shown |
| Open Waters AIS | The edges of the area you look at, once a minute while the ships are shown, and the address of this program on GitHub: it asks every program who made it. That address comes from the git remote `origin`; without one on GitHub it is left out |
| OpenStreetMap, OpenSeaMap | Requests for the map around the chosen town or area, about 15 small pictures each once a month, only when the planes or ships are shown |
| The news feeds | Requests for headlines and pictures, while the news is shown |
| The space and comic feeds, The Space Devs, CelesTrak, Rijksmuseum, The Met, Wikiquote | Requests for pictures and texts, while such a screen is shown and every half hour in advance, so that it opens quickly. Not for screens you leave out |

The passes of the ISS and the stars are calculated on the Pi: your town is not sent for that.

Your photos, their positions and your server names are never sent.
