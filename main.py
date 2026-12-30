import argparse
import json
import logging
import os
import re
import sys
import threading
import time
from enum import Enum
from pathlib import Path
import random
from typing import Dict, List, Optional, Set

import psutil
from pypresence import Presence

LOG_FORMAT = "%(asctime)s - %(levelname)s - %(message)s"
APP_NAME = "PathOfExile2DiscordRPC"


def app_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).parent
    return Path(__file__).parent


def setup_logging(to_file: bool) -> None:
    if to_file:
        from logging.handlers import RotatingFileHandler

        handler = RotatingFileHandler(
            app_dir() / f"{APP_NAME}.log", maxBytes=1_000_000, backupCount=1, encoding="utf-8"
        )
        logging.basicConfig(level=logging.INFO, format=LOG_FORMAT, handlers=[handler])
    else:
        logging.basicConfig(level=logging.INFO, format=LOG_FORMAT)


class Stopped(Exception):
    pass


STOP = threading.Event()


def wait(seconds: float) -> None:
    """Sleep, but return early (raising Stopped) when the app is quitting."""
    if STOP.wait(seconds):
        raise Stopped()


# Short text for the tray icon tooltip.
STATUS = {"text": "Starting..."}


def set_status(text: str) -> None:
    STATUS["text"] = text
    callback = STATUS.get("callback")
    if callback:
        callback(text)

# Discord's own "Path of Exile 2" application (from Discord's detectable games
# list). Using it shows the official name and icon, and merges with Discord's
# automatic game detection instead of showing a second activity.
OFFICIAL_CLIENT_ID = "1328876348361412619"
# The original community application, which holds the ascendancy artwork.
ART_CLIENT_ID = "1315800372207419504"
DEFAULT_CLIENT_ID = OFFICIAL_CLIENT_ID

# Executables for the Steam client and the standalone (official) client.
GAME_PROCESS_NAMES = {
    "PathOfExileSteam.exe",
    "PathOfExile_x64Steam.exe",
    "PathOfExile.exe",
    "PathOfExile_x64.exe",
}

# Image keys uploaded to the community Discord application, with their asset
# ids (used to build public CDN URLs). Anything not listed here would show a
# broken image, so it is left out of the presence instead.
ART_ASSET_IDS = {
    "acolyte_of_chayula": "1320503671716577300",
    "amazon": "1361142560063492126",
    "blood_mage": "1320503671922102332",
    "chronomancer": "1320503671892738210",
    "deadeye": "1320506025027305643",
    "gemling_legionnaire": "1320503813374873742",
    "huntress": "1360960906074390538",
    "infernalist": "1320503671997468763",
    "invoker": "1320503671754067990",
    "lich": "1360961860018376744",
    "pathfinder": "1320503672169435178",
    "ritualist": "1360962051266052097",
    "smith_of_kitava": "1360960468017217556",
    "stormweaver": "1320503672093806735",
    "tactician": "1360962559334682674",
    "titan": "1320503672232349726",
    "warbringer": "1320503672248991814",
    "witchhunter": "1320503892890357770",
}
KNOWN_IMAGE_KEYS = set(ART_ASSET_IDS)


def load_art_urls() -> Dict[str, str]:
    """Image key -> public CDN URL for the artwork on the community app.

    The official app has no Rich Presence images, but Discord accepts image
    URLs, so the community artwork can be shown under the official app. The
    list is refreshed from Discord in case images were added; the built-in
    list is used if that fails.
    """
    asset_ids = dict(ART_ASSET_IDS)
    url = f"https://discord.com/api/v10/oauth2/applications/{ART_CLIENT_ID}/assets"
    try:
        import urllib.request

        request = urllib.request.Request(url, headers={"User-Agent": "PoE2-Discord-RPC"})
        with urllib.request.urlopen(request, timeout=10) as response:
            asset_ids.update({a["name"]: a["id"] for a in json.load(response)})
    except Exception as e:
        logging.warning(f"Could not refresh class artwork list, using built-in list: {e!r}")
    return {
        name: f"https://cdn.discordapp.com/app-assets/{ART_CLIENT_ID}/{asset_id}.png"
        for name, asset_id in asset_ids.items()
    }


class CharacterClass(Enum):
    WARRIOR = "Warrior"
    HUNTRESS = "Huntress"
    SORCERESS = "Sorceress"
    MERCENARY = "Mercenary"
    MONK = "Monk"
    DRUID = "Druid"
    RANGER = "Ranger"
    WITCH = "Witch"
    DUELIST = "Duelist"
    SHADOW = "Shadow"
    MARAUDER = "Marauder"
    TEMPLAR = "Templar"

    def get_ascendencies(self) -> List["ClassAscendency"]:
        return [a for a in ClassAscendency if a.get_class() is self]


class ClassAscendency(Enum):
    WARBRINGER = "Warbringer"
    TITAN = "Titan"
    SMITH_OF_KITAVA = "Smith of Kitava"
    AMAZON = "Amazon"
    RITUALIST = "Ritualist"
    SPIRIT_WALKER = "Spirit Walker"
    STORMWEAVER = "Stormweaver"
    CHRONOMANCER = "Chronomancer"
    DISCIPLE_OF_VARASHTA = "Disciple of Varashta"
    WITCHHUNTER = "Witchhunter"
    GEMLING_LEGIONNAIRE = "Gemling Legionnaire"
    TACTICIAN = "Tactician"
    INVOKER = "Invoker"
    ACOLYTE_OF_CHAYULA = "Acolyte of Chayula"
    MARTIAL_ARTIST = "Martial Artist"
    SHAMAN = "Shaman"
    ORACLE = "Oracle"
    DEADEYE = "Deadeye"
    PATHFINDER = "Pathfinder"
    INFERNALIST = "Infernalist"
    BLOOD_MAGE = "Blood Mage"
    LICH = "Lich"
    ABYSSAL_LICH = "Abyssal Lich"
    MASTER_AT_ARMS = "Master at Arms"
    KNIGHT = "Knight"
    ASSASSIN = "Assassin"
    INFILTRATOR = "Infiltrator"

    def get_class(self) -> CharacterClass:
        return _ASCENDANCY_TO_CLASS[self]


_ASCENDANCY_TO_CLASS = {
    ClassAscendency.WARBRINGER: CharacterClass.WARRIOR,
    ClassAscendency.TITAN: CharacterClass.WARRIOR,
    ClassAscendency.SMITH_OF_KITAVA: CharacterClass.WARRIOR,
    ClassAscendency.AMAZON: CharacterClass.HUNTRESS,
    ClassAscendency.RITUALIST: CharacterClass.HUNTRESS,
    ClassAscendency.SPIRIT_WALKER: CharacterClass.HUNTRESS,
    ClassAscendency.STORMWEAVER: CharacterClass.SORCERESS,
    ClassAscendency.CHRONOMANCER: CharacterClass.SORCERESS,
    ClassAscendency.DISCIPLE_OF_VARASHTA: CharacterClass.SORCERESS,
    ClassAscendency.WITCHHUNTER: CharacterClass.MERCENARY,
    ClassAscendency.GEMLING_LEGIONNAIRE: CharacterClass.MERCENARY,
    ClassAscendency.TACTICIAN: CharacterClass.MERCENARY,
    ClassAscendency.INVOKER: CharacterClass.MONK,
    ClassAscendency.ACOLYTE_OF_CHAYULA: CharacterClass.MONK,
    ClassAscendency.MARTIAL_ARTIST: CharacterClass.MONK,
    ClassAscendency.SHAMAN: CharacterClass.DRUID,
    ClassAscendency.ORACLE: CharacterClass.DRUID,
    ClassAscendency.DEADEYE: CharacterClass.RANGER,
    ClassAscendency.PATHFINDER: CharacterClass.RANGER,
    ClassAscendency.INFERNALIST: CharacterClass.WITCH,
    ClassAscendency.BLOOD_MAGE: CharacterClass.WITCH,
    ClassAscendency.LICH: CharacterClass.WITCH,
    ClassAscendency.ABYSSAL_LICH: CharacterClass.WITCH,
    ClassAscendency.MASTER_AT_ARMS: CharacterClass.DUELIST,
    ClassAscendency.KNIGHT: CharacterClass.DUELIST,
    ClassAscendency.ASSASSIN: CharacterClass.SHADOW,
    ClassAscendency.INFILTRATOR: CharacterClass.SHADOW,
}


def image_key(name: str) -> str:
    return name.lower().replace(" ", "_")


def find_game_process() -> psutil.Process:
    logging.info("Waiting for the game to start...")
    set_status("Waiting for Path of Exile 2")
    while True:
        try:
            for process in psutil.process_iter(["name", "exe"]):
                if process.info.get("name") in GAME_PROCESS_NAMES:
                    full_path = process.info.get("exe")
                    if full_path:
                        logging.info(f"Found game at {os.path.dirname(full_path)}")
                        return process
        except Exception as e:
            logging.error(f"Error accessing processes: {e}")
        wait(3)


def game_log_path(process: psutil.Process) -> Path:
    return Path(os.path.dirname(process.info["exe"])) / "logs" / "Client.txt"


def random_status():
    statuses = [
        "Exploring ancient ruins",
        "Leveling up your skills",
        "Defeating hordes of enemies",
        "Looting rare artifacts",
        "Crossing dark portals",
        "Enhancing powerful gear",
        "Learning forbidden magic",
        "Tracking down the next boss",
        "Joining the fight in the league",
        "Preparing for the final encounter",
    ]
    return random.choice(statuses)


def load_locations():
    """Area id -> display name. Only a fallback: the game log usually names the area itself."""
    # Next to the script/exe first, then the copy bundled inside the exe.
    candidates = [app_dir() / "locations.json"]
    if hasattr(sys, "_MEIPASS"):
        candidates.append(Path(sys._MEIPASS) / "locations.json")
    file_path = next((c for c in candidates if c.exists()), candidates[0])
    url = "https://raw.githubusercontent.com/ezbooz/Path-Of-Exile-2-RPC/refs/heads/main/locations.json"

    if file_path.exists():
        try:
            with file_path.open("r", encoding="utf-8") as f:
                data = json.load(f)
                logging.info("Loaded locations from local cache.")
                return data.get("areas", {})
        except Exception as e:
            logging.error(f"Error reading cached locations: {e}")
            return {}

    try:
        import urllib.request

        with urllib.request.urlopen(url, timeout=10) as response:
            data = json.load(response)
        with file_path.open("w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=4)
        logging.info("Downloaded and cached locations.")
        return data.get("areas", {})
    except Exception as e:
        logging.error(f"Failed to fetch locations from the server: {e}")
        return {}


def determine_location(area_name: str, locations: Dict[str, str]) -> str:
    if area_name in locations:
        return locations[area_name]

    normalized_area_name = area_name
    if area_name.startswith("Map"):
        normalized_area_name = area_name[3:].split("_")[0]

    if normalized_area_name in locations:
        return locations[normalized_area_name]
    return normalized_area_name


regex_level = re.compile(r"\] : (\w+) \(([\w\s]+)\) is now level (\d+)")
regex_instance = re.compile(r'Generating level (\d+) area "([^"]+)" with seed (\d+)')
regex_scene = re.compile(r"\[SCENE\] Set Source \[(.+)\]\s*$")
regex_other_player = re.compile(r"\] : (\w+) has (?:joined|left) the area\.")
regex_game_closing = re.compile(r"Closing game gracefully")
# Scene names that are not real areas (the world map, loading screens).
IGNORED_SCENES = re.compile(r"^(\(null\)|\(unknown\)|Act \d+|Interlude \d*)$")


def parse_level_up(line: str) -> Optional[Dict[str, str]]:
    match = regex_level.search(line)
    if not match:
        return None
    username, class_name, level = match.groups()
    class_name = class_name.strip()
    if class_name in ClassAscendency._value2member_map_:
        ascension_class = class_name
        base_class = ClassAscendency(class_name).get_class().value
    else:
        ascension_class = "Unknown"
        base_class = class_name
    return {
        "username": username,
        "ascension_class": ascension_class,
        "base_class": base_class,
        "level": level,
    }


class LogState:
    """Tracks what the log says about the player's own character and area."""

    def __init__(self, locations: Dict[str, str], character: Optional[str] = None):
        self.locations = locations
        self.character = character
        # The game only reports "X has joined/left the area" for other players,
        # so those names are never the player's own character.
        self.other_players: Set[str] = set()
        # Latest level-up per character name, in the order they were last seen.
        self.last_levels: Dict[str, Dict[str, str]] = {}
        self.level_info: Optional[Dict[str, str]] = None
        self.instance_info: Optional[Dict[str, str]] = None
        self._awaiting_scene = False
        self.game_closed = False

    def _pick_character(self) -> bool:
        if self.character:
            chosen = self.last_levels.get(self.character)
        else:
            own = [n for n in self.last_levels if n not in self.other_players]
            chosen = self.last_levels[own[-1]] if own else None
        if chosen != self.level_info:
            self.level_info = chosen
            return True
        return False

    def feed(self, line: str) -> bool:
        """Process one log line. Returns True when the presence should change."""
        if match := regex_other_player.search(line):
            name = match.group(1)
            if name in self.other_players:
                return False
            self.other_players.add(name)
            return self._pick_character()

        if level_info := parse_level_up(line):
            name = level_info["username"]
            self.last_levels.pop(name, None)
            self.last_levels[name] = level_info
            return self._pick_character()

        if match := regex_instance.search(line):
            level, area_id, _seed = match.groups()
            self.instance_info = {
                "location_name": determine_location(area_id, self.locations),
                "location_level": level,
            }
            self._awaiting_scene = True
            return True

        if self._awaiting_scene and (match := regex_scene.search(line)):
            scene = match.group(1).strip()
            if not IGNORED_SCENES.match(scene):
                self._awaiting_scene = False
                if self.instance_info and scene != self.instance_info["location_name"]:
                    self.instance_info = dict(self.instance_info, location_name=scene)
                    return True
            return False

        if regex_game_closing.search(line):
            self.game_closed = True
            return False

        return False


def read_history(log_file_path: Path, state: LogState) -> None:
    """Learn the character and other players from the existing log, without
    taking an area from a previous session."""
    try:
        with log_file_path.open("r", encoding="utf-8", errors="replace") as log_file:
            for line in log_file:
                state.feed(line)
    except OSError as e:
        logging.warning(f"Could not read existing log: {e}")
    state.instance_info = None
    state._awaiting_scene = False
    state.game_closed = False


def rpc_connect(client_id: str) -> Presence:
    retries = 0
    while True:
        try:
            rpc = Presence(client_id)
            rpc.connect()
            logging.info("Connected to Discord RPC.")
            return rpc
        except Exception as e:
            retries += 1
            delay = min(2**retries, 60)
            logging.warning(f"Error connecting to Discord RPC: {e!r}")
            if isinstance(e, PermissionError) or "Access is denied" in str(e):
                logging.warning(
                    "Discord refused the connection. This usually means Discord "
                    "is running as administrator and this script is not (or the "
                    "reverse). Run both the same way."
                )
            logging.info(f"Retrying in {delay}s (attempt {retries})...")
            set_status("Can't connect to Discord, retrying")
            wait(delay)


class Presenter:
    def __init__(self, client_id: str):
        self.client_id = client_id
        self.rpc: Optional[Presence] = None
        self.start = int(time.time())
        self.idle_status = random_status()
        self.art_urls = load_art_urls() if client_id == OFFICIAL_CLIENT_ID else {}

    def _image_for(self, key: str) -> Optional[str]:
        if self.client_id == OFFICIAL_CLIENT_ID:
            return self.art_urls.get(key)
        if self.client_id == ART_CLIENT_ID:
            return key if key in KNOWN_IMAGE_KEYS else None
        return key  # a custom app: assume its images use the same key names

    def ensure_connected(self):
        if self.rpc is None:
            self.rpc = rpc_connect(self.client_id)

    def update(self, state: LogState):
        self.ensure_connected()
        level_info = state.level_info
        instance_info = state.instance_info

        if instance_info:
            status = f"In: {instance_info['location_name']} (Lvl {instance_info['location_level']})"
        else:
            status = self.idle_status

        kwargs = {"state": status, "start": self.start}
        if level_info:
            ascendancy = level_info["ascension_class"]
            kwargs["details"] = (
                f"{level_info['username']} ({level_info['base_class']}"
                + (f" | {ascendancy}" if ascendancy != "Unknown" else "")
                + f" - Lvl {level_info['level']})"
            )
            name = ascendancy if ascendancy != "Unknown" else level_info["base_class"]
            image = self._image_for(image_key(name))
            if image:
                kwargs["small_image"] = image
                kwargs["small_text"] = name

        try:
            self.rpc.update(**kwargs)
            logging.info(f"Presence: {kwargs.get('details', '-')} | {status}")
            set_status(f"{kwargs.get('details', 'Path of Exile 2')}\n{status}")
        except Exception as e:
            logging.error(f"Failed to update RPC: {e!r}; reconnecting.")
            self._drop()

    def clear(self):
        if self.rpc is not None:
            try:
                self.rpc.clear()
            except Exception:
                pass
        self._drop()

    def _drop(self):
        if self.rpc is not None:
            try:
                self.rpc.close()
            except Exception:
                pass
        self.rpc = None


def monitor_game(presenter: Presenter, locations: Dict[str, str], character: Optional[str]):
    process = find_game_process()
    log_file_path = game_log_path(process)
    while not log_file_path.exists():
        if not process.is_running():
            return
        wait(2)

    state = LogState(locations, character)
    read_history(log_file_path, state)
    if state.level_info:
        logging.info(f"Character: {state.level_info['username']}")
    presenter.start = int(time.time())
    presenter.idle_status = random_status()
    presenter.update(state)

    with log_file_path.open("r", encoding="utf-8", errors="replace") as log_file:
        log_file.seek(0, os.SEEK_END)
        partial = ""
        while True:
            chunk = log_file.read()
            if chunk:
                lines = (partial + chunk).split("\n")
                partial = lines.pop()
                changed = False
                for line in lines:
                    changed |= state.feed(line)
                if changed:
                    presenter.update(state)
            elif presenter.rpc is None:
                presenter.update(state)

            if state.game_closed or not process.is_running():
                logging.info("Game closed.")
                presenter.clear()
                return
            wait(2)


def run_monitor(args) -> None:
    locations = load_locations()
    presenter = Presenter(args.client_id)
    try:
        while True:
            try:
                monitor_game(presenter, locations, args.character)
            except Stopped:
                raise
            except Exception:
                logging.exception("Unexpected error; restarting in 10s")
                presenter.clear()
                wait(10)
                continue
            wait(5)
    except Stopped:
        presenter.clear()
        logging.info("Stopped.")


def make_tray_image():
    from PIL import Image, ImageDraw

    size = 64
    image = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    draw.ellipse((2, 2, size - 2, size - 2), fill=(28, 22, 18, 255), outline=(200, 140, 60, 255), width=4)
    draw.polygon([(32, 12), (48, 32), (32, 52), (16, 32)], fill=(220, 90, 40, 255))
    return image


def run_with_tray(args) -> None:
    import pystray

    worker = threading.Thread(target=run_monitor, args=(args,), name="monitor", daemon=True)

    def on_quit(icon, _item):
        STOP.set()
        set_status("Quitting...")
        worker.join(timeout=10)
        icon.stop()

    def on_open_log(_icon, _item):
        log_file = app_dir() / f"{APP_NAME}.log"
        if log_file.exists():
            os.startfile(log_file)

    icon = pystray.Icon(
        APP_NAME,
        make_tray_image(),
        "PoE2 Discord RPC",
        menu=pystray.Menu(
            pystray.MenuItem(lambda _item: STATUS["text"].replace("\n", " | ")[:100], None, enabled=False),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("Open log", on_open_log),
            pystray.MenuItem("Quit", on_quit),
        ),
    )

    def on_status(text):
        icon.title = ("PoE2 Discord RPC\n" + text)[:127]

    STATUS["callback"] = on_status
    worker.start()
    icon.run()


def main():
    parser = argparse.ArgumentParser(description="Discord Rich Presence for Path of Exile 2")
    parser.add_argument(
        "--character",
        default=os.environ.get("POE2_RPC_CHARACTER"),
        help="Only show this character (otherwise it is detected from the log)",
    )
    parser.add_argument(
        "--client-id",
        default=os.environ.get("POE2_RPC_CLIENT_ID", DEFAULT_CLIENT_ID),
        help="Discord application id (to use your own app and images)",
    )
    # A windowed exe has no console: use the tray icon and a log file then.
    no_console = sys.stderr is None
    parser.add_argument(
        "--tray", action=argparse.BooleanOptionalAction, default=no_console,
        help="Show a system tray icon with a Quit item (default when there is no console)",
    )
    args = parser.parse_args()

    setup_logging(to_file=no_console or args.tray)
    if args.tray:
        run_with_tray(args)
    else:
        try:
            run_monitor_until_interrupt(args)
        except KeyboardInterrupt:
            pass


def run_monitor_until_interrupt(args) -> None:
    worker = threading.Thread(target=run_monitor, args=(args,), name="monitor", daemon=True)
    worker.start()
    try:
        while worker.is_alive():
            worker.join(0.5)
    except KeyboardInterrupt:
        STOP.set()
        worker.join(timeout=10)


if __name__ == "__main__":
    main()
