# Photos from family

Family and friends send a photo to a Telegram bot, and it appears on the frame with their name. The Pi asks Telegram for new
photos itself, so nothing in your home network is opened.

## Make the bot (once, 5 minutes)

1. Open Telegram on your phone, search for **@BotFather** (with the blue check mark) and tap **Start**.
2. Send `/newbot`. Choose a name, for example *Our photo frame*, and a username that ends in `bot`.
3. BotFather answers with a token, such as `1234567890:AAF...`. Whoever has it controls the bot, so do not share it.
4. On the Pi, put it in the file `.env` in the PhotoFrame folder:

   ```sh
   FRAME_TELEGRAM_TOKEN=1234567890:AAF...
   ```

5. Restart PhotoFrame.

## Let people in

1. They search for the username of the bot in Telegram and tap **Start**.
2. The frame shows a notice. Tap it, or open **Settings**, **Receive photos**, and tap **Allow**.
3. They get a message and can send photos, with a short text if they like.

Check the name before you tap Allow: anybody can find a bot, and everybody chooses their own name. At most five people can wait at the same time.

- **Refuse** ignores somebody from then on. To undo that, close PhotoFrame and take the number out of `blocked` in `data/family/family.json`.
- **Remove** takes away somebody's permission and all their photos. They can ask again.

## For the senders

- Send a photo as a photo, or as a file for more detail; at most 20 MB. Videos do not work.
- `/undo` (or `/weg`) takes the last photo off the frame.

## Control with the phone

Tap **Control** (Bedienen) behind a name under **Settings**, **Receive photos**. That person gets buttons in the chat with the bot: back, pause, play, next, and every
screen. Tap it again to take the buttons away. Nobody can do this before you allow it, and closing PhotoFrame or shutting down the Pi is not possible with
the phone.

- Buttons gone, or a new screen missing? Send the bot any message, for example `menu`, and it sends them again.
- At most five people can wait for **Allow**. When the list is full, requests of more than a day old make room.
- A wish also wakes the screen at night.
- What was sent while the Pi was off, or more than a minute ago, is not done any more.

## Good to know

- The photos pass through Telegram, and stay in the chat of the sender. Bot chats are not end-to-end encrypted.
- Delete one photo with **Delete** in the menu while it is shown, or all with **Delete all** under **Receive photos**. They stay in the chat of the sender.
- The Pi keeps the last 500 photos in `data/family/`, not encrypted and without the place where they were taken. `most` under `[telegram]` in
  `config.toml` changes the number.
- When the Pi is off, Telegram keeps new messages for 24 hours.
- One bot works with one frame at a time.
