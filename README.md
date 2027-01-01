![Rei](docs/images/01-cover.png)

# Rei

**A GNOME desktop you can talk to, for Arch Linux.**

Rei is three things that work together. You can also use each one alone.

| Part | What it does |
|---|---|
| **Rei**, the voice assistant | Plays music, opens apps and sites, manages tabs and windows, answers questions. Understands Turkish, Japanese and English |
| **Launcher** | A small menu sorted into games, chat, media, office and system. Opens with `Super+A` |
| **Vinyl player** | Turns the song in YouTube Music into a spinning record on your desktop |

There is also an optional **Claude window** (`Super+C`) that always returns to the same Claude Code chat.

![Desktop](docs/images/02-desktop.png)

## Before you start

- Arch Linux or a derivative, with **GNOME 50 or newer** (check with `gnome-shell --version`)
- About 3 GB of free disk space for the assistant, 6 GB with the large model
- A microphone. An NVIDIA card with 4 GB is recommended but not required
- For Rei's conversation: a free Gemini key from [Google AI Studio](https://aistudio.google.com/apikey)
- For the vinyl player and music commands: [YouTube Music desktop](https://github.com/pear-devs/pear-desktop), `pear-desktop-bin` in the AUR
- For opening sites by voice: [Zen browser](https://zen-browser.app), `zen-browser-bin` in the AUR

## Install, step by step

**1. Download it.** Press the green **Code** button on this page, then **Download ZIP**, and extract it. Or use `git clone` with the address shown there.

**2. Run the installer** in a terminal, inside the folder:

```bash
bash install.sh
```

It asks before every optional step and backs up your current look. If you only want the desktop parts, without the assistant:

```bash
bash install.sh --no-assistant
```

**3. Log out and back in.** GNOME loads new extensions only then.

**4. Add your Gemini key.** It is hidden while you paste:

```bash
rei key
```

**5. For music:** open YouTube Music, go to **Plugins**, and enable **API Server** with host `127.0.0.1`, port `26538` and no authorization.

**6. Say hello:** *"Rei, what time is it?"*

## First things to try

| Say | What happens |
|---|---|
| "Rei, play something calm" | Picks a song and plays it |
| "Rei, next song" | Skips the song |
| "Rei, open YouTube" | Opens it in Zen |
| "Rei, close this tab" | Closes the tab |
| "Rei, remember that I like jazz" | Saves a note about you |

For about 20 seconds after an answer you can keep talking without saying her name.

**Shortcuts:** `Super+A` app launcher, `Super+C` Claude window. The wave icon in the panel turns Rei on and off, and the small record brings the player to the front.

**Terminal:**

```text
rei key          set the Gemini key        rei on / rei off   turn on or off
rei voices       hear the five voices      rei voice F3       choose a voice
rei learn        teach her your voice      rei forget         delete your voice print
rei log          watch the log             rei "what time is it"  type a command instead
```

## What leaves your computer

Please read this before you use the assistant.

- **Your voice stays local.** Speech is turned into text on your computer. Recordings are not saved.
- **Text goes to Google Gemini:** what you said to Rei, her notes about you, your recent songs, and the names of open apps. On the free tier Google may use this to improve its products, so do not tell her secrets.
- **Screenshots go to Gemini only for screen tasks**, when Rei has to look at an app to click something. The titles of open windows are sent too.
- **Spoken web research uses Claude Code**, if you have it, and counts toward your own Claude plan.
- **Stored only on your computer:** notes and song history (`~/.local/share/rei/memory.json`), your voice print (`voice_print.npz`) and the key (`~/.config/rei/gemini.key`).

Rei can click and type on your desktop. She is told to ask before deleting, paying or changing system settings, but she can make mistakes. Keep an eye on her during screen tasks. Voice recognition is a convenience, not a lock.

## If something does not work

| Problem | Try |
|---|---|
| Nothing changed after installing | Log out and back in, then run `gnome-extensions list --enabled` |
| Rei does not answer | `rei log`, and check that the wave icon is coloured |
| "I hit Gemini's free limit" | Wait a minute |
| She ignores you | `rei forget`, then `rei learn` |
| The record does not appear | Check the API Server plugin in step 5 |
| Recognition is poor or slow | Without an NVIDIA card the small model is used. It is less accurate |

## Remove

```bash
bash uninstall.sh
```

It asks before deleting your data and can restore your previous look.

## More pictures

| | |
|---|---|
| ![Launcher](docs/images/03-launcher.png) | ![Search](docs/images/04-launcher-search.png) |
| ![Vinyl](docs/images/05-vinyl.png) | ![Vinyl on top](docs/images/06-vinyl-on-top.png) |
| ![Talk](docs/images/07-talk-to-rei.png) | ![How it works](docs/images/08-how-it-works.png) |
| ![Claude window](docs/images/09-claude-window.png) | ![Install](docs/images/10-install.png) |

Songs, covers and chats in the pictures are made up.

## Folders

```text
assistant/       Rei: listening, speaking, commands, memory
extensions/      GNOME extensions: voice, launcher, vinyl
claude-window/   the Claude window
look/            panel, theme and wallpaper settings
docs/images/     pictures
```

## License and credits

[GPL-3.0-or-later](LICENSE). The wallpaper was drawn for this project.

Rei uses [faster-whisper](https://github.com/SYSTRAN/faster-whisper), [Supertonic](https://github.com/supertone-inc/supertonic), [sherpa-onnx](https://github.com/k2-fsa/sherpa-onnx), [Dash to Panel](https://github.com/home-sweet-gnome/dash-to-panel) and the [Orchis theme](https://github.com/vinceliuice/Orchis-theme). They are downloaded separately and keep their own licenses.

This is an independent hobby project. It is not affiliated with Google, YouTube, Anthropic, GNOME or Zen.
