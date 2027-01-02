# Use

Names are given as on the English screen, with the Dutch name in brackets.

## Screens

Swipe between thirteen screens. PhotoFrame always starts with the photos.

| TV | Radio | Clock and weather | **Photos** | Space | Stars | Earth | Planes | Ships | Comics | Art | Games | News |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| right 3x | right 2x | swipe right | start | swipe left | left 2x | left 3x | left 4x | left 5x | left 6x | left 7x | left 8x | left 9x |

Which screens there are, and their order, is set in [config.toml](configuration.md). Dots at the bottom show where you are. Tap a screen for the menu; the news has a
**Menu** button. The menu closes by itself after 15 seconds.

## Menu

![The menu on the photo screen](images/menu.png)

The other screens show only the buttons that do something there: always **Settings** and **Power**, **Back** and **Next** for space,
comics and art, **Zoom in** for comics, and **Picture groups** for the games, which take their photos from them. Swipe to go
back to the photos.

| Button | What it does |
|---|---|
| Picture groups (Fotogroepen) | Internet groups and share folders on or off. **Remove** takes a chosen folder off the list, never off the server; after that, **Remove all** (Alles weghalen) takes off all of them. Folders from `config.toml` stay |
| Choose folder (Map kiezen) | Browse the shares and show one folder or several |
| Every ... (Elke ...) | Time per photo, 5 seconds to 10 minutes |
| Back, Pause, Next | Steer the slideshow |
| Zoom in (Inzoomen) | See [Zoom in](#zoom-in) |
| Clock (Klok) | Time and date in the corner of the photos |
| Weather (Weer) | Weather icon and temperature in that corner, above the clock; also without the clock. For the town of the weather screen. Nothing is shown when the weather is more than 3 hours old |
| Caption (Bijschrift) | Description, date, place and folder; for internet pictures title, maker and licence |
| Delete (Verwijderen) | Only while a photo from Telegram is shown: deletes it from the Pi. Tap twice |
| Settings (Instellingen) | See [Settings](#settings) |
| Power (Aan / uit) | Close PhotoFrame, restart or shut down the Pi (tap twice to confirm), or [update](#update) PhotoFrame |

After a shutdown, unplug and replug the power to start the Pi again.

## Choose folders

- Tap a folder to open it. **Show this folder** shows it.
- Press a folder long to select it. The selection stays while you browse, so you can combine folders from
  different places, at most 8.
- **With subfolders** decides whether photos in folders below it count too.
- With several folders the photos are mixed; each folder keeps its own order.

## Zoom in

The slideshow pauses. Use **-** and **+** (up to 8 times) and drag the photo. PhotoFrame reads the original again for
more detail, which takes some seconds on slow Wi-Fi. **Done** continues; so do 3 minutes without a touch.

## Weather

Under the weather of now: the air quality by the European index, and today's pollen with the kind that is highest. Both turn
orange when they are poor or high. Pollen levels follow the thresholds of MeteoSwiss for the average of the day. The
forecast knows alder, birch, grass, mugwort and ragweed, only in Europe and in their season.

## News

Tap a headline for a larger picture and the summary. Drag up or down to scroll.

## Space

A picture from the Hubble, Webb or ESO telescopes, the newest first and another one every 2 minutes, with:

- **Next rocket launch**: your local time, the rocket, its load and the place
- **ISS**: the next time you can see the space station above the town of the weather. It looks like a bright star that
  moves steadily. Times count from 10 degrees above the horizon, and only when the sky is dark and the station is in
  sunlight. When there is no such moment in the next 5 days, the next pass is shown as not visible

## Stars

The whole sky above the town of the weather: straight up is in the middle, the horizon is the edge. Hold it above your head
with N to the north; that is why east is on the left. In the dark it shows this moment, by day the coming evening.
On the right: the moon and its phase, and where the planets are or when they rise.

## Earth

The past 12 hours from the Meteosat satellite, a picture every 20 minutes. The newest one stays for 3 seconds. The button switches
between Europe and the whole earth. The red circle is the town of the weather. At night you see city lights and
clouds; low clouds and fog are blue. The newest picture is 15 to 40 minutes old.

## Planes

The planes within about 75 km of the town of the weather, renewed every 10 seconds. Orange ones fly below 3000 metres. The box shows the
nearest plane, or for a minute the one you tap: airline, from and to, height and speed. The route belongs to the flight number
and comes from a list made by volunteers, so it can be missing or wrong. Planes on the ground are left out, and some
planes do not send their position.

## Ships

Ships that are moving now, renewed every minute, with buoys and shipping lanes. The colour shows the kind. The box shows the longest one, or for two
minutes the one you tap: kind, flag, destination, speed and length. The button at the bottom right chooses another area.

A position can be some minutes old, so a ship may seem to sail beside the water. The destination is typed by the crew and is often a code:
NLRTM is Rotterdam. Small boats are often missing, because they need not send their position. Not for navigation.

## Games

- **Photo quiz** (Fotoquiz): 10 questions about the year or the place of your own photos. It uses photos that have a date or a
  place in them, from the share folders that are on
- **Sliding puzzle** (Schuifpuzzel): with the photo that was on the screen. Tap a piece next to the hole; a piece further away in the same row or
  column moves the ones between along. **Example** shows the whole photo
- **Memory**: 6 pairs, or 10 on **Hard**. The puzzle has 9 or 16 fields

A game stays as it was when you swipe to another screen. The photos are read apart from the slideshow, which does not skip any.

## Update

**Power**, **Update** looks for a newer version and shows what is new. Tap **Install** to get it; PhotoFrame then starts again by itself.
The new version is tried first, and when it does not start the old one stays. Your settings and photos are not touched.
It works when PhotoFrame was cloned with git, and not when its own files were changed. See also [Installation](installation.md#update).

## Photos from family

A blue notice comes on every screen when somebody sends a photo; tap it to see that photo. It stays for a minute, and at night it waits until
you wake the screen. On the photo screen the photo also appears by itself. Later the photos
come back between the others, each at most every half hour. Under **Receive photos** in the settings you decide who can send.
How to set it up: [Photos from family](telegram.md).

## Art

Every day one painting by a Dutch master from the Rijksmuseum and one work from The Met in New York; with the quote of the
day from the English Wikiquote. Every 2 minutes the next one comes: first today's, then those of the 13 days before.
The date is at the top left.

## Comics

On the day a new comic comes out it is shown first; on other days you get another one from the list. **◀** and **▶** show
the others, and the next one comes by itself after 5 minutes, but not while you zoom in. A comic is always shown whole. **Zoom in** in the menu makes it as wide as the screen, to drag up and down.

For space and art, **Back** and **Next** in the menu do the same. The times are set in [config.toml](configuration.md).

## Radio and TV

Tap a station to hear or see it. Tap the same radio station again to stop it.

- **Radio** goes on while you look at the other screens. TV stops when you leave its screen; starting one stops the other.
- While something plays, the menu of every screen has a row with **Stop** and the volume.
- TV fills the screen. Tap it for the menu, with **Back** and **Next** for another channel. At night the screen stays on while
  you watch; after 4 hours without a touch TV stops.
- PhotoFrame picks the quality that fits the screen. NH and AT5 only send full HD with 50 pictures per second; that is heavy for a
  Pi 4, so those may run less smoothly.
- When a stream stops, PhotoFrame connects again by itself. After a restart radio and TV are off.

The sound goes to the output that is chosen on the desktop of the Pi: the headphone jack, HDMI or a Bluetooth speaker. The
7" touchscreen has no speaker. The volume on the screen comes on top of that of the desktop: turn the last one up when it stays
too soft.

NPO 1, 2 and 3, RTL and SBS are not there: they can only be watched with their own apps and sites. Other stations can be
added in [config.toml](configuration.md#radio-and-tv).

## Status

Open it with **Status** in the [settings](#settings). **Done** (Klaar) goes back to the settings; a swipe goes to the photos.

The Wi-Fi signal is **good** from -60 dBm, **average** from -70 dBm, **bad** below that, and **none** without Wi-Fi.
Closer to 0 is stronger. It is measured again every 10 seconds.

## Settings

| Setting | What it does |
|---|---|
| Screen (Scherm) | Brightness by day. At night: normal, dim (2 to 50%) or off, between two times. The first touch at night only wakes the screen, for 2 minutes |
| Order (Volgorde) | Shuffle, alphabetical, as on the share, or by date taken. The place in each folder is remembered |
| Fit (Passend maken) | Automatic, whole photo, or fill the screen |
| Transition (Overgang) | Fade, slide, slow zoom or none |
| Offline photos (Offline foto's) | Keep 0, 100, 300 or 1000 photos on the Pi for when the share is away. They are not encrypted |
| Follow the sun (Volg de zon) | Goes gradually to the evening brightness around sunset, and back around sunrise. The night hours go first |
| Receive photos (Foto's ontvangen) | Who can send photos with Telegram; allow, refuse or remove people, and let somebody [control the frame](telegram.md#control-with-the-phone) with the phone. **Delete all** (Alles wissen) deletes all received photos; the people can still send |
| Status | Connections, Wi-Fi channel and signal, temperature, power supply, free space and version |
| Language (Taal) | Dutch or English |

By date taken: the dates are read once, in the background. For a very large folder that can take hours; until then the
order is not exact.
