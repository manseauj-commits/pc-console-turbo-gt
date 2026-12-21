# PC Console Turbo GT

A full-screen, controller-first launcher for PC games, built to feel like a console home screen on a TV.

- Finds installed **Steam**, **Epic**, **GOG** and **Xbox app** games automatically, plus anything you add yourself.
- **Add games** (Menu → Add games): find games anywhere on this PC, scan a folder, or browse to a single game file (.exe, .lnk, .url, .bat). Each option shows a list you can tick before adding.
- Box art, background art and logos are looked up in this order: your own images in `art/`, Steam's local cache, GOG's game database (including Battle.net games), the Steam store (including the newer hashed image paths), then the Microsoft Store. Each image must suit its slot: box art must be roughly 2:3 and sharp, backgrounds must be wide, and logos must be transparent. A small image is used only if nothing better turns up. Everything is cached in `ui/cache`.
- **Themes** (Menu → Theme): Turbo GT (the default), PS1 to PS5, Xbox, Xbox 360, Xbox One and Series X|S. Each theme has its own menu look, ambient music and boot screen, and these are original homages with no console logos or recorded sounds. The theme you choose stays until you change it.
- A short boot screen with a jingle. Any button skips it, and it can be turned off.
- Ambient menu music. It's generated live, needs no audio files, and pauses while a game runs. You can turn it on or off and set its volume.
- **Home**: the focused game's large box art next to its title, description, genres, developer, release year, Metacritic score, playtime and difficulty. Every game runs along the bottom row, and the genre chips above that row filter it: step through them with the triggers (LT/RT, L2/R2, or Z/C on a keyboard). Details come from the Steam store or GOG and are cached in `ui/cache/meta.json`.
- **Library**: a full grid with filters for show (all, favorites, played, never played), genre, players, difficulty, rating, controller support and release decade, plus sorting. Press X to clear the filters.
- **Difficulty**: no store publishes a difficulty, so you rate each game yourself (X → Difficulty: Easy, Normal, Hard or Brutal). Games that Steam lists with adjustable difficulty can be filtered too.
- **Display switching**: Menu → Display lists your monitors and TVs by name and moves the launcher to the one you pick. It opens there next time too, or on the default display if that one is off.
- Gets out of the way when a game opens: it minimises and hands the game focus. When the game closes, the launcher comes back to the front on its own. This works for every kind of game, including Store, Battle.net and shortcut games. If a game starts through a store launcher (such as Battle.net), the launcher waits behind it while you press Play there. It also tracks last-played time and playtime.
- Has a power menu for exit to desktop, sleep, restart and shut down.
- Light on resources: Python plus Windows' built-in WebView2, with no bundled browser.

## Setup

```
setup.bat                   # creates .venv, installs pywebview and makes the shortcuts
PC Console Turbo GT.bat     # start full screen (or use the shortcut, which has the app icon)
```

`setup.bat` puts a **PC Console Turbo GT** shortcut in this folder and in the Start menu. Pin it to the taskbar from there. To make or remove shortcuts yourself:

```
.venv\Scripts\python shortcuts.py             # this folder + Start menu
.venv\Scripts\python shortcuts.py --startup   # also start the launcher when you sign in
.venv\Scripts\python shortcuts.py --remove    # remove them all
```

For development, run `.venv\Scripts\python main.py --windowed --debug`. `--debug` opens devtools.

## Controls

| Action        | Xbox  | PlayStation | Keyboard           |
|---------------|-------|-------------|--------------------|
| Move          | D-pad / left stick | D-pad / left stick | Arrows |
| Play / select | A     | ✕           | Enter              |
| Back          | B     | ○           | Esc                |
| Game options / clear filters | X | □ | X               |
| Favorite      | Y     | △           | F                  |
| Switch page (Home / Library / Game Management) | LB/RB | L1/R1 | Q / E |
| Previous / next genre (Home) or store (Game Management) | LT/RT | L2/R2 | Z / C |
| Menu          | ☰ / View | Options  | Tab                |

The mouse also works. The cursor hides itself when idle. The button prompts change to match the last controller you used.

## Custom games in config.json

Games added from the menu are saved in `config.json`. You can also edit the file by hand and then choose **Refresh library**:

```json
{
  "custom_games": [
    { "name": "RetroArch", "exe": "C:\\RetroArch\\retroarch.exe", "args": "-f", "steam_appid": 1118310 },
    { "name": "Some Store App", "uri": "shell:AppsFolder\\Publisher.App_xxxx!App",
      "install_dir": "C:\\XboxGames\\SomeGame" }
  ],
  "hidden": []
}
```

- `steam_appid` (optional) borrows that game's Steam artwork and details.
- `install_dir` (optional) lets the launcher detect when the game is running and when it exits.
- Press X on a game to **Hide** it, or to **Remove from launcher** if you added it yourself. **Show hidden games** in the menu brings hidden games back.

## Stores

Nothing about stores is set up per PC. Each store's app registers a link type with Windows when it's installed (steam://, battlenet:// and so on), and the launcher looks for those, so it finds the same stores on any PC.

- **Steam, Epic, GOG and the Xbox app:** their installed games are listed automatically.
- **Battle.net, EA app, Ubisoft Connect and Rockstar Games Launcher:** these don't share their game lists. Their games are found by **Search this PC for games**, which looks in the usual game folders on every drive.

**Menu › Stores** shows every store and whether it's installed on this PC. It also shows how many of its games are in the library. Games added from a store's usual folder, such as `D:\Blizzard\...`, count towards that store. For each store you can:

- **Show its games:** turn this off to hide that store's games everywhere. Nothing is uninstalled.
- **Open** the store's app.
- **Find its games on this PC**, for stores that don't share their game list.

On a PC's first launch, a welcome screen says how many games were found and from which stores. It also names the stores that need a search and offers to run it.

## Game Management: owned games that aren't installed

The **Game Management** page, next to Library, lists the games you own in Steam, Epic and GOG but haven't installed, with box art and the store each one came from. Each row also has a one-line description and a line of facts: genre, release year, Metacritic score, single-player or multiplayer, co-op and controller support. These come from the same Steam and GOG lookups as the Home screen details. The first time, they fill in row by row in the background, about one game a second, because Steam limits how fast its store can be asked; after that they're cached. A game you own in more than one store appears once, with a badge per store. Press A to open the store's install page; if you own the game in several stores, you pick one first. The store filter at the top narrows the list; step through it with the triggers (LT/RT, L2/R2, or Z/C). Every other store app you have (Xbox, Battle.net, EA, Ubisoft, Rockstar) gets a filter too: those apps keep the list of games you own online and don't share it, so their filter shows a single row that opens the store's own library instead. Y refreshes the list. When you come back to the launcher after installing, the library refreshes on its own.

The bottom-left corner shows this PC's drives, so you can see where there's room before you install. Each drive has a ring showing how full it is, turning red past 90%, with an icon in the middle for the kind of storage: NVMe SSD, SSD, hard drive, USB drive or SD card. Next to it are the drive's name and its free space.

Where the lists come from, all read from files the stores keep on this PC:

- **Epic:** the Epic launcher's catalog cache. Both the classic launcher (in `ProgramData`) and the 2026 launcher (in `%LOCALAPPDATA%\com.epicgames.eglv2`) are read, for installed games too.
- **GOG:** GOG Galaxy's database. This needs GOG Galaxy installed.
- **Steam:** Steam keeps no readable list of owned games. The launcher takes the games Steam keeps library art for, then asks Steam's store which of them are games (not DLC, demos or tools) and what they're called. The first scan takes a few seconds; the answers are saved in `data/steam_apps.json`.

The Xbox app, Battle.net, EA app, Ubisoft Connect and the Rockstar launcher keep their owned-games lists online only (or encrypted), so their games can't be listed.

### Game installers

For games that don't come from a store, such as GOG offline installers, disc images or other downloads, you can point the launcher at the folders where you keep the installers: **Menu › Stores › Game installers › Add a folder**. Each subfolder counts as one game, named after the folder, and the best setup file inside it is its installer. An installer file sitting directly in the folder also counts as one game, named after the file (`setup_the_witcher_3_wild_hunt_4.04_(64bit).exe` becomes "The Witcher 3 Wild Hunt"). `.exe`, `.msi` and `.iso` files count; redistributables like `vcredist` or DirectX are skipped.

Games that aren't installed yet are listed on the Game Management page under **Installers**, with details and box art looked up by name. A game you also own in a store gets both badges. Press A to run the installer. When you come back to the launcher, it searches this PC for the newly installed game and offers to add it to your library. The launcher only runs installers it found in your folders.

## Steam account and friends

The launcher links itself to the Steam account signed in on this PC, read from Steam's own files, with no sign-in of its own. Your avatar and name show in the top right; click them to drop down your friends list.

**Menu > Stores > Steam account & friends** lists your Steam friends. To see who's online and what they're playing, open it, choose **Get a key** to create a free Steam Web API key for your account (any domain name works), and paste it in. The key is checked with Steam and kept only on this PC, in `data/state.json`. Your Steam profile's friends list must be public for Steam to share it. With a key, friends are sorted by playing, online, away and offline, the top right shows how many are online (or what you're playing), and everything refreshes every minute. Pick a friend to message them or open their profile in Steam. Without a key, the friends list shows the names and avatars Steam remembers locally.

**Showing your games to friends.** Steam tells friends what you play only for games it started. Steam games always show. For any other game, turn on **Show in Steam when playing** in the game's options, or tick several at once in **Stores > Steam account & friends > Show non-Steam games in Steam**. Then the launcher starts that game through Steam, and your friends see "In non-Steam game" with its name.
- A game you already have a Steam shortcut for uses that shortcut, and nothing else changes.
- Any other game gets a Steam shortcut that runs `steamrun.py`. It starts the game the way the launcher does and stays open until the game closes, so Steam shows it for exactly as long as you play. The shortcut gets the game's box art in Steam too.
- Steam only reads its shortcuts when it starts, so adding one closes Steam for a moment and starts it again (the launcher asks first). Steam's shortcuts file is backed up to `data/steam/backups/` before every change.
- Shortcuts the launcher added are tagged, and only those are ever changed or removed. Your own shortcuts are left alone.

## Fixing a game's artwork and details

If a game shows no box art or description, or the wrong ones, open its options (X on the game, Square on PlayStation, or the Options button) and choose **Fix artwork & details**. The launcher searches Steam for the game's name and lists the matches, with the one it's using now marked *Current*. Pick the right one and its box art, background, logo, description and details are downloaded again. The launcher remembers your pick, so later refreshes keep it. If nothing matches, edit the name in the search box and choose **Search again**. Short forms in names are expanded when searching (FF7 becomes Final Fantasy VII). **Download again as it is** keeps the current match and fetches everything fresh.

## Uninstalling games

**Uninstall** in a game's options (X) removes it the way its store expects, after a confirmation that starts on Cancel:

- **Steam:** Steam's own uninstall prompt.
- **Epic:** opens the Epic launcher, which has no link that starts an uninstall; uninstall from the game's ⋯ menu there.
- **Xbox app:** opens Windows Settings at Installed apps.
- **Everything else** (GOG, Battle.net, EA, Ubisoft, Rockstar, games installed from an installer): the game's own uninstaller, found in the Windows list of installed programs by install folder, then by name. A launcher's uninstaller in a parent folder never counts, so uninstalling a Rockstar game can't remove the Rockstar launcher.
- Games with no uninstaller open their folder, to delete by hand.

When you come back, the library refreshes. A game you added by hand whose folder is gone is offered for removal from the launcher.

## Games that ask for admin rights

Some games show Windows' "Do you want to allow this app to make changes?" prompt every time they start. Windows doesn't let any program answer that prompt for you. Instead, press X on the game and turn on **Always allow admin rights**. Windows asks one last time; approve it with a mouse or Alt+Y. From then on the launcher starts that game through a Windows scheduled task set to run with full rights, so the prompt doesn't appear. The tasks are in Task Scheduler under **PC Console Turbo GT**, one per game, and they never run on their own. Turning the option off deletes the task.

This works for games the launcher starts from their own .exe: games you added and GOG games. Steam, Epic and Xbox app games start through their store app, which the launcher can't elevate.

## Custom artwork

Put images in an `art/` folder named `<name>_<kind>.<ext>`. `<name>` is the game's name in lowercase with dashes, such as `diablo` or `borderlands-3`. `<kind>` is one of:

- `portrait`: the 2:3 tile art
- `hero`: the wide background
- `logo`: a transparent PNG
- `header`: a fallback background

For example, `art/diablo_portrait.jpg`. These images take priority over downloaded art.

## Logo and icon

`ui/logo.svg` is the logo: a TV with a controller on screen and the PC tower beside it. It's drawn in one colour with see-through cutouts. The UI paints it white on dark themes and black on light ones, in the top bar and on every boot screen. `assets/icon.ico` is the window, taskbar and shortcut icon: the same mark in white with a black outline. After editing the logo, rebuild the icon with `tools\make_icon.py`. That script needs Pillow and Microsoft Edge.

## Layout

```
main.py               window + API used by the UI
launcher/scanners.py  Steam / Epic / GOG / Xbox app / custom game discovery
launcher/discover.py  finding games in folders and on every drive
launcher/owned.py     owned-but-not-installed games for the Game Management page
launcher/installers.py game installers in your own folders
launcher/drives.py    local drives: size, free space, SSD or hard drive
launcher/steamlink.py the Steam account: friends, Web API, Steam shortcuts
steamrun.py           started by Steam to run a shared non-Steam game
launcher/uninstall.py  uninstalling games through their store or their own uninstaller
launcher/stores.py    which store apps are installed, opening them
launcher/artwork.py   art lookup, download and cache
launcher/metadata.py  descriptions, genres, scores, features
launcher/monitors.py  display list with real monitor names
launcher/winsys.py    launching, process watching, focus, window icon, power actions
shortcuts.py          Start menu / folder / sign-in shortcuts
tools/make_icon.py    rebuilds assets/icon.ico from ui/logo.svg
ui/                   index.html, style.css, app.js (UI), input.js (gamepad/keyboard),
                      sfx.js (UI sounds), music.js (ambient music),
                      themes.js + themes.css (themes, boot screens, jingles)
```
