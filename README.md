A clipboard history manager for macOS — a [Paste.app](https://pasteapp.io) clone opensource. Lives in the menu bar, remembers everything you copy, and brings it back with a keystroke.

- **Clipboard history** — text, links, images and files; search covers all of it (by text, file path or source app)
- **Boards** — organize snippets into pinboards (Prompts, Code, Useful Links, …)
- **Quick paste** — `⇧⌘V` opens the panel; type to search, `Enter` pastes straight into the app you were in
- **Multi-select** — `Shift`-click or `⇧←/→` a range, paste them all at once
- **Configurable retention** — keep history a day, week, month, year, or forever (up to 10,000 items; pinned items are always kept)
- **Launch at login**, rebindable shortcut, hidden dock icon

## Requirements

- macOS 14 (Sonoma) or later
- [Xcode Command Line Tools](https://developer.apple.com/xcode/resources/) (provides Swift 5.9) — `xcode-select --install`

## Install

No prebuilt binary yet — build it from source (takes ~30s):

```bash
git clone https://github.com/slooowshutter/copy-pasta.git
cd copy-pasta
./build.sh
open dist/Pastey.app
```

To install permanently, drag `dist/Pastey.app` into `/Applications`.

Pastey has no dock icon — it runs from the menu bar. Press `⇧⌘V` to open it.

The first time you paste (`Enter` or double-click), macOS asks to give Pastey **Accessibility** access. Pastey needs it to type `⌘V` into your app for you. Without it, `Enter` only copies the item and you paste it yourself. You can turn auto-paste off in Settings › General.

### Accessibility permission

macOS ties the permission to the app's code signature. `./build.sh` signs ad-hoc by default, and that signature changes on every build, so **each rebuild loses the permission**. System Settings still shows Pastey as enabled, but the permission no longer applies. To fix it, remove Pastey from the list with **−**, then grant access again.

To keep the permission across rebuilds, sign with a stable certificate once:

1. Open **Keychain Access** › menu **Keychain Access › Certificate Assistant › Create a Certificate…**
2. Name: `Pastey Dev`, Identity Type: **Self Signed Root**, Certificate Type: **Code Signing**, then **Create**
3. Build with `PASTEY_SIGN_IDENTITY="Pastey Dev" ./build.sh` (export it in your shell profile to make it stick)

> **Note:** the app is ad-hoc signed. Building it yourself (as above) is fine. If you instead download a prebuilt `.app`, macOS Gatekeeper will block it — right-click the app → **Open**, or run `xattr -dr com.apple.quarantine Pastey.app`.

## Usage

- **`⇧⌘V`** — open / close the panel (rebindable in Settings › Shortcuts)
- **Type** (or `⌘F`) — search everything in the current tab
- **`← →`** — move between cards; **`⌘← ⌘→`** — switch tabs
- **`Enter`** / double-click — paste the selection into the app you were in
- **`Shift`-click** / **`⇧← →`** — select a range to paste together
- **`⌘E`** — edit the selected text item; **`⌘⌫`** — delete the selection (outside search; asks first for several items or pinned ones)
- **Right-click a card** — paste, copy, pin to a board, delete
- **Click the open board** — rename it; **right-click a board** — rename, color, delete
- **Menu bar icon** — show the panel, Settings, pause capture, clear history, quit

## Settings

Open from the menu bar icon → Settings, or the panel's `•••` menu (the way in when the menu bar icon is hidden):

- **General** — launch at login, menu bar icon, sound effects, Liquid Glass background (macOS 26), auto-paste (and its Accessibility status), history retention
- **Shortcuts** — rebind the open/close hotkey (it needs `⌃`, or `⌘` plus another modifier). If another app (the real Paste, Maccy, …) already uses the shortcut, Pastey warns you here and at launch

## Importing from Paste.app

Migrating off the real Paste (Setapp)? `scripts/import_paste.py` pulls your text and link history across. Text/link items only — images and encrypted payloads are skipped, and items over 500 chars import truncated (Paste caps the cleartext preview). Set **Keep History** to **Forever** first, or Pastey deletes imported items older than your setting as soon as it next prunes, at launch or on the next copy (the script checks). History imports only fill the room left under the 10,000-item cap. The script header has the exact steps.

## Development

The `--toggle` / `--snapshot` / `--settings` hooks are off by default (any app could trigger them, and a snapshot is a picture of your history). Turn them on once, then relaunch Pastey:

```bash
defaults write com.marclamy.pastey devHooks -bool YES
```

```bash
./build.sh run                                   # build + relaunch
dist/Pastey.app/Contents/MacOS/Pastey --toggle   # open/close the running instance's panel
dist/Pastey.app/Contents/MacOS/Pastey --snapshot # render the panel to pastey-panel.png
dist/Pastey.app/Contents/MacOS/Pastey --settings # open Settings, render it to pastey-settings.png
```

History is stored in a SQLite database at `~/Library/Application Support/Pastey/pastey.db`. The snapshots go in the same folder (not `/tmp`, which every account on the Mac can read), and `--snapshot` / `--settings` print the path.
