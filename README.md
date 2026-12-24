# Hassan's System – receiver server

The receiver reads its lists, packs and apps from here: `http://hassanfiras.me/tv`

| File | What it is on the receiver |
|---|---|
| `live.txt` | Live TV |
| `kids.txt` | Kids TV |
| `quran.txt` | Quran TV |
| `films.txt` | Cinema → Free Films |
| `cartoons.txt` | Cartoons |
| `radio.txt` | Radio |
| `mytv.txt` | Apps → My TV (your own channels) |
| `packs/*.txt` | every file becomes one app in the App Store |
| `my-apps/*.zip` | finished apps for this receiver |
| `icons/*.bmp` | store pictures, 120 x 90, 16-bit BMP |
| `wifi.txt` | channels inside the satellite list that play over Wi-Fi |
| `ch/*.m3u8` | made from `wifi.txt` by `make.py` |
| `channels.db` | satellite channel list for Updates → Online Channel List |

## Change a list
A list is a text file with one line for every entry:

    <Group><Name><http://address-of-the-stream/index.m3u8>

Lines that start with `#` are notes. Do not use `<` or `>` inside a name.
Change the file on GitHub and save it. After about ten minutes the receiver shows the new list the next time it is opened.

## Add a pack to the App Store
1. Put a list into `packs/`, for example `packs/football.txt`.
2. If you like, put a picture with the same name into `icons/`, for example `icons/football.bmp`.
3. Run `python make.py` and upload the changed files.

## Add an app
Put the finished zip into `my-apps/` (its id must start with `my-`), then run `python make.py`.

Only add channels, films and apps you are allowed to share.
