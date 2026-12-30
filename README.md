<img width="800" height="500" alt="2" src="https://github.com/user-attachments/assets/30d06f66-797b-4c52-9895-344c42ecadff" />



> Fork of [ezbooz/Path-Of-Exile-2-RPC](https://github.com/ezbooz/Path-Of-Exile-2-RPC), updated for the current game (all 10 classes, new ascendancies and areas, party-safe character detection, official Path of Exile 2 Discord app, tray app).

## ⚙️ Install guide:
1. Install Python 3.8 or higher.
2. Install the required libraries using pip: `pip install -r requirements.txt`
3. Run the script: `python main.py`
4. Ensure that Discord is running.

**For convenience, a pre-compiled .exe is available in the releases section.  
Download the latest release here:**  
👉 https://github.com/Mitch2025/Path-Of-Exile-2-RPC/releases

## ✅ Features

- Rich Discord presence for **Path of Exile 2**
- Automatically detects character class, ascendancy, zone, and level
- Displays an image for each class
- Supports all 10 current classes and their ascendancies (Druid, Duelist, Shadow, Martial Artist, Disciple of Varashta, Spirit Walker, ...)
- Area names come from the game log, so new zones work without a data update (`locations.json` is a fallback)
- Ignores level-ups of party members; only your own character is shown
- Clears the presence when the game closes and waits for the next launch

## 🛠️ Options

- The .exe runs without a console window: it sits in the system tray (hover for status, right-click for **Open log** / **Quit**). Its log is `PathOfExile2DiscordRPC.log` next to the exe. Build it with `build.bat`.
- `--tray` / `--no-tray`: force the tray icon on or off when running the script with Python
- `--character NAME` (or env `POE2_RPC_CHARACTER`): always show this character instead of detecting it
- `--client-id ID` (or env `POE2_RPC_CLIENT_ID`): which Discord application the presence runs under. The default is Discord's official **Path of Exile 2** app (`1328876348361412619`), so your profile shows the official name and icon and merges with Discord's own game detection; class art is loaded by URL from the original community app. Use `1315800372207419504` for the original community app, or your own app's id to supply your own images (named like `martial_artist`)

**Troubleshooting:** if the log says `Access is denied` while connecting, Discord and this app are running at different privilege levels (usually Discord was started as administrator). Start both normally, or both as administrator. If Discord has to stay elevated, right-click the .exe → **Properties** → **Compatibility** → tick **Run this program as an administrator**.

---

## 🔧 To-Do

- [x] Support for custom images (all classes and ascendancies)
- [ ] Launch as background service when game starts
- [x] Add support for the official PoE2 client
- [x] Detect the player who started the script (avoid party conflicts)
- [ ] Show AFK status

---


## 🙏 Acknowledgements

- 💾 [adainrivers](https://github.com/adainrivers/poe2-data) — map data and resources  
- 💻 [Miksuu](https://github.com/Miksuu) — code contributions

---

## 📎 License

This project is open-source under the [MIT License](LICENSE).
