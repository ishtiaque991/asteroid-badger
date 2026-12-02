# Asteroid Badger

A fast-paced arcade space shooter built with Python and Pygame, featuring native-resolution fullscreen rendering, evolving ships, flaming meteors, synthesized 8-bit audio, and multi-hit boss battles.

## Features
* **4-Tier Ship Evolution:** Automatically evolves every 5 levels (Mk-I Scout to Mk-IV Apex Dreadnought) with upgraded speed and weapons.
* **Inferno Titan Bosses:** Multi-hit magma bosses every 5 levels with health bars, hit-flash effects, and shield drops.
* **Responsive Native Display:** DPI-aware fullscreen and resizable windowed support.
* **Persistent Hall of Fame:** Saves Top 5 runs scoring 70+ points locally in `highscores.json`.
* **Built-in Retro Audio:** Procedural 8-bit sound effects with in-game volume and mute controls.

## Controls

| Action | Key |
| :--- | :--- |
| Move | Arrow Keys / WASD |
| Fire Lasers | Space |
| Pause / Resume | P / Esc |
| Toggle Fullscreen | F11 / Alt + Enter |
| Toggle Ship Evolution | U |
| Volume Up / Down / Mute | + / - / V |
| Quit (Menu / Pause / Game Over) | Q |

## Run from Source
```bash
git clone [https://github.com/YOUR_USERNAME/asteroid-badger.git](https://github.com/YOUR_USERNAME/asteroid-badger.git)
cd asteroid-badger
python -m venv venv
.\venv\Scripts\activate
pip install -r requirements.txt
python main.py