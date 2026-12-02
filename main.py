import pygame
import random
import math
import array
import os
import sys
import json

# Tell Windows to render at true native monitor pixels (prevents blurry DPI upscaling)
if os.name == "nt":
    try:
        import ctypes
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except Exception:
        try:
            import ctypes
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass

# Configure audio before starting Pygame so retro sound effects have low lag
pygame.mixer.pre_init(22050, -16, 1, 512)
pygame.init()

# Detect true native desktop resolution before creating the window
display_info = pygame.display.Info()
DESKTOP_W = display_info.current_w or 1280
DESKTOP_H = display_info.current_h or 720
WINDOWED_SIZE = [min(1280, max(800, DESKTOP_W - 120)), min(720, max(500, DESKTOP_H - 120))]

# Launch in crisp native fullscreen (toggle anytime with F11 or Alt+Enter)
is_fullscreen = True
screen = pygame.display.set_mode((0, 0), pygame.FULLSCREEN)
pygame.display.set_caption("Asteroid Badger")
clock = pygame.time.Clock()

# Logical coordinate space for fair physics; rendered directly at native screen pixels
LOGICAL_H = 600
logical_w = 800
win_w, win_h = screen.get_size()
scale_x = 1.0
scale_y = 1.0
scale = 1.0

# Native-resolution fonts & overlays (rebuilt crisply whenever the screen resizes)
title_font = None
big_font = None
hud_font = None
small_font = None
overlay = None
fade_surface = None

# Leaderboard settings (change HIGH_SCORE_BENCHMARK anytime)
if getattr(sys, "frozen", False):
    BASE_DIR = os.path.dirname(sys.executable)
else:
    BASE_DIR = os.path.dirname(os.path.abspath(__file__))
LEADERBOARD_FILE = os.path.join(BASE_DIR, "highscores.json")
LEGACY_SCORE_FILE = os.path.join(BASE_DIR, "highscore.txt")
MAX_RECORDS = 5
HIGH_SCORE_BENCHMARK = 70

# Splash & Loading screen settings
SPLASH_DURATION = 165  # ~2.75 seconds at 60 FPS
LOADING_MESSAGES = [
    (0, "INITIALIZING HYPERDRIVE CORES..."),
    (22, "CALIBRATING PLASMA BLASTERS..."),
    (46, "IGNITING METEOR BELT..."),
    (70, "SCANNING FOR INFERNO TITANS..."),
    (92, "ALL SYSTEMS ONLINE — LAUNCHING!"),
]


def sx(x):
    return int(round(x * scale_x))


def sy(y):
    return int(round(y * scale_y))


def sc(val):
    return max(1, int(round(val * scale)))


def s_rect(rect):
    return pygame.Rect(
        sx(rect.x),
        sy(rect.y),
        max(1, int(round(rect.w * scale_x))),
        max(1, int(round(rect.h * scale_y))),
    )


def s_pts(points):
    return [(sx(px), sy(py)) for px, py in points]


def load_leaderboard():
    if os.path.exists(LEADERBOARD_FILE):
        try:
            with open(LEADERBOARD_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
            cleaned = []
            for entry in data:
                name = str(entry.get("name", "PILOT"))[:12].strip() or "PILOT"
                pts = max(0, int(entry.get("score", 0)))
                lvl = max(1, int(entry.get("level", 1)))
                cleaned.append({"name": name, "score": pts, "level": lvl})
            cleaned.sort(key=lambda item: item["score"], reverse=True)
            return cleaned[:MAX_RECORDS]
        except (ValueError, OSError, TypeError):
            return []

    if os.path.exists(LEGACY_SCORE_FILE):
        try:
            with open(LEGACY_SCORE_FILE, "r", encoding="utf-8") as f:
                old_best = max(0, int(f.read().strip()))
            if old_best >= HIGH_SCORE_BENCHMARK:
                migrated = [{"name": "PILOT", "score": old_best, "level": 1}]
                save_leaderboard(migrated)
                return migrated
        except (ValueError, OSError):
            pass
    return []


def save_leaderboard(records):
    try:
        with open(LEADERBOARD_FILE, "w", encoding="utf-8") as f:
            json.dump(records[:MAX_RECORDS], f, indent=2)
    except OSError:
        pass


def qualifies_for_leaderboard(current_score, records):
    if current_score < HIGH_SCORE_BENCHMARK:
        return False
    if len(records) < MAX_RECORDS:
        return True
    return current_score > records[-1]["score"]


# Ship evolution stats unlocked every 5 levels (Levels 1, 5, 10, 15)
SHIP_TIERS = {
    1: {"name": "MK-I SCOUT", "speed": 5, "cooldown": 12, "laser_color": (255, 240, 90)},
    2: {"name": "MK-II TWIN STRIKER", "speed": 6, "cooldown": 10, "laser_color": (100, 255, 180)},
    3: {"name": "MK-III NOVA INTERCEPTOR", "speed": 6, "cooldown": 9, "laser_color": (255, 190, 70)},
    4: {"name": "MK-IV APEX DREADNOUGHT", "speed": 7, "cooldown": 7, "laser_color": (255, 110, 255)},
}


# --- Retro Sound Synthesizer & Master Volume Control ---
def make_sound(start_freq, end_freq, duration, volume=0.2, noise=False):
    mixer_info = pygame.mixer.get_init()
    if not mixer_info:
        return None
    sample_rate, _, channels = mixer_info
    total_samples = int(sample_rate * duration)
    buf = array.array("h")
    phase = 0.0

    for i in range(total_samples):
        progress = i / max(1, total_samples)
        fade = 1.0 - progress
        if noise:
            wave = random.uniform(-1.0, 1.0)
        else:
            freq = start_freq + (end_freq - start_freq) * progress
            phase += 2.0 * math.pi * freq / sample_rate
            wave = 1.0 if math.sin(phase) >= 0 else -1.0
        sample = int(max(-1.0, min(1.0, wave * volume * fade)) * 32767)
        for _ in range(channels):
            buf.append(sample)

    return pygame.mixer.Sound(buffer=buf)


laser_sfx = make_sound(880, 220, 0.09, volume=0.14)
explode_sfx = make_sound(0, 0, 0.14, volume=0.18, noise=True)
shield_up_sfx = make_sound(440, 960, 0.18, volume=0.18)
shield_break_sfx = make_sound(340, 90, 0.24, volume=0.22)
upgrade_sfx = make_sound(520, 1320, 0.30, volume=0.20)
pause_sfx = make_sound(500, 620, 0.08, volume=0.14)
start_sfx = make_sound(380, 760, 0.16, volume=0.16)
intro_sfx = make_sound(220, 660, 0.42, volume=0.16)
boss_warn_sfx = make_sound(240, 140, 0.38, volume=0.22)
boss_hit_sfx = make_sound(180, 105, 0.05, volume=0.14)
boss_explode_sfx = make_sound(0, 0, 0.48, volume=0.26, noise=True)
game_over_sfx = make_sound(320, 70, 0.45, volume=0.22)
vol_sfx = make_sound(640, 760, 0.06, volume=0.16)

ALL_SFX = [
    laser_sfx,
    explode_sfx,
    shield_up_sfx,
    shield_break_sfx,
    upgrade_sfx,
    pause_sfx,
    start_sfx,
    intro_sfx,
    boss_warn_sfx,
    boss_hit_sfx,
    boss_explode_sfx,
    game_over_sfx,
    vol_sfx,
]

# Master volume stored as 0..100 integer so stepping by 10% stays exact
volume_level = 10
is_muted = False
volume_popup_timer = 0


def apply_volume():
    effective = 0.0 if is_muted else (volume_level / 100.0)
    for sound in ALL_SFX:
        if sound is not None:
            sound.set_volume(effective)


def play_sfx(sound):
    if sound is not None and not is_muted and volume_level > 0:
        sound.play()


def change_volume(delta):
    global volume_level, is_muted, volume_popup_timer

    if is_muted and delta > 0:
        is_muted = False
    volume_level = max(0, min(100, volume_level + delta))
    if volume_level == 0:
        is_muted = True
    apply_volume()
    volume_popup_timer = 90
    if not is_muted:
        play_sfx(vol_sfx)


def toggle_mute():
    global volume_level, is_muted, volume_popup_timer

    is_muted = not is_muted
    if not is_muted and volume_level == 0:
        volume_level = 30
    apply_volume()
    volume_popup_timer = 90
    if not is_muted:
        play_sfx(vol_sfx)


def volume_status_text():
    if is_muted or volume_level == 0:
        return "MUTED"
    return f"{volume_level}%"


apply_volume()

# Core game state: "SPLASH" -> "LOADING" -> "MENU" -> "PLAYING" / "PAUSED" / "ENTER_NAME" / "GAME_OVER"
game_state = "SPLASH"
splash_timer = 0
loading_progress = 0.0
loading_hold_timer = 0
play_sfx(intro_sfx)

upgrades_enabled = True
leaderboard = load_leaderboard()
best_score = leaderboard[0]["score"] if leaderboard else 0
starting_best = best_score
beat_best_this_run = False
player_name_input = ""
last_saved_entry = None

# Entities & starfield (all simulated in logical coordinates)
stars = []
player_size = 40
player_rect = pygame.Rect(380, 500, player_size, player_size)
current_tier = 1
upgrade_banner_text = ""
upgrade_banner_timer = 0
has_shield = False
invincible_timer = 0

lasers = []
shoot_cooldown = 0
powerups = []
shield_spawn_timer = 0
particles = []

asteroids = []
charred_colors = [(58, 28, 24), (72, 34, 24), (48, 24, 26)]
ember_colors = [(255, 80, 20), (255, 145, 30), (255, 225, 95)]
asteroid_speed = 4
spawn_timer = 0
spawn_delay = 30

boss = None
boss_shots = []
last_boss_tier = 0
boss_banner_text = ""
boss_banner_timer = 0

frames_survived = 0
bonus_points = 0
score = 0
level = 1

running = True


def update_viewport(new_w, new_h):
    """Recalculate native scaling and crisp fonts whenever the display size changes."""
    global win_w, win_h, logical_w, scale_x, scale_y, scale
    global title_font, big_font, hud_font, small_font, overlay, fade_surface

    win_w = max(480, new_w)
    win_h = max(360, new_h)
    old_w = logical_w
    logical_w = max(640, min(1440, int(round(LOGICAL_H * (win_w / win_h)))))

    scale_x = win_w / logical_w
    scale_y = win_h / LOGICAL_H
    scale = min(scale_x, scale_y)

    # Rebuild fonts natively at the monitor's real pixel scale so text is razor-sharp
    title_font = pygame.font.SysFont("consolas", max(24, int(round(52 * scale))), bold=True)
    big_font = pygame.font.SysFont("consolas", max(28, int(round(60 * scale))), bold=True)
    hud_font = pygame.font.SysFont("consolas", max(14, int(round(24 * scale))), bold=True)
    small_font = pygame.font.SysFont("consolas", max(12, int(round(18 * scale))), bold=True)

    overlay = pygame.Surface((win_w, win_h), pygame.SRCALPHA)
    overlay.fill((0, 0, 0, 165))

    fade_surface = pygame.Surface((win_w, win_h))
    fade_surface.fill((6, 8, 18))

    # Scale existing star positions and adjust star count for wider screens
    target_stars = int(logical_w * 0.09)
    if stars and old_w > 0:
        ratio = logical_w / old_w
        for star in stars:
            star[0] = (star[0] * ratio) % logical_w
    while len(stars) < target_stars:
        stars.append([
            random.uniform(0, logical_w),
            random.uniform(0, LOGICAL_H),
            random.choice([1, 2, 3]),
        ])
    if len(stars) > target_stars:
        del stars[target_stars:]

    # Keep the ship and boss safely inside the new playfield width
    player_rect.x = max(10, min(logical_w - 10 - player_size, player_rect.x))
    if boss is not None:
        boss["x"] = max(boss["radius"] + 25, min(logical_w - boss["radius"] - 25, boss["x"]))


def toggle_fullscreen():
    global is_fullscreen, screen

    if is_fullscreen:
        is_fullscreen = False
        screen = pygame.display.set_mode(tuple(WINDOWED_SIZE), pygame.RESIZABLE)
    else:
        WINDOWED_SIZE[0], WINDOWED_SIZE[1] = screen.get_size()
        is_fullscreen = True
        screen = pygame.display.set_mode((0, 0), pygame.FULLSCREEN)

    update_viewport(*screen.get_size())


# Initialize crisp native scaling for the current display
update_viewport(*screen.get_size())


def reset_game():
    global current_tier, upgrade_banner_text, upgrade_banner_timer
    global has_shield, invincible_timer, shoot_cooldown, shield_spawn_timer
    global asteroid_speed, spawn_timer, spawn_delay
    global boss, last_boss_tier, boss_banner_text, boss_banner_timer
    global frames_survived, bonus_points, score, level
    global starting_best, beat_best_this_run, player_name_input, last_saved_entry

    player_rect.topleft = (logical_w // 2 - player_size // 2, LOGICAL_H - 100)
    asteroids.clear()
    lasers.clear()
    powerups.clear()
    particles.clear()
    boss = None
    boss_shots.clear()

    current_tier = 1
    upgrade_banner_text = ""
    upgrade_banner_timer = 0
    has_shield = False
    invincible_timer = 0
    shoot_cooldown = 15
    shield_spawn_timer = 0

    asteroid_speed = 4
    spawn_delay = 30
    spawn_timer = 0

    last_boss_tier = 0
    boss_banner_text = ""
    boss_banner_timer = 0

    frames_survived = 0
    bonus_points = 0
    score = 0
    level = 1

    starting_best = leaderboard[0]["score"] if leaderboard else 0
    beat_best_this_run = False
    player_name_input = ""
    last_saved_entry = None


def spawn_sparks(x, y, color, count=12):
    for _ in range(count):
        if len(particles) < 240:
            particles.append([
                float(x),
                float(y),
                random.uniform(-4.5, 4.5),
                random.uniform(-4.5, 4.5),
                random.randint(14, 30),
                color,
            ])


def spawn_ember(x, y):
    if len(particles) < 240:
        particles.append([
            float(x),
            float(y),
            random.uniform(-1.0, 1.0),
            random.uniform(-2.8, -0.8),
            random.randint(10, 20),
            random.choice(ember_colors),
        ])


def spawn_asteroid():
    size = random.randint(26, 48)
    radius = size // 2
    asteroid_x = random.randint(10, max(10, logical_w - 10 - size))

    shape = []
    for i in range(8):
        angle = (2.0 * math.pi * i) / 8.0
        dist = radius * random.uniform(0.76, 1.08)
        shape.append((angle, dist))

    return {
        "rect": pygame.Rect(asteroid_x, -size - 20, size, size),
        "radius": radius,
        "speed_offset": random.choice([-1, 0, 1]),
        "color": random.choice(charred_colors),
        "shape": shape,
        "angle": random.uniform(0.0, math.tau),
        "spin": random.choice([-1, 1]) * random.uniform(0.03, 0.08),
    }


def spawn_boss(boss_tier):
    radius = 58
    max_hp = 15 + boss_tier * 25
    shape = []
    for i in range(12):
        angle = (2.0 * math.pi * i) / 12.0
        dist = radius * random.uniform(0.84, 1.15)
        shape.append((angle, dist))

    return {
        "x": logical_w / 2.0,
        "y": float(-radius - 30),
        "target_y": 145.0,
        "vx": 2.2 + boss_tier * 0.45,
        "radius": radius,
        "hp": max_hp,
        "max_hp": max_hp,
        "tier": boss_tier,
        "angle": 0.0,
        "hit_flash": 0,
        "attack_timer": 55,
        "shape": shape,
    }


def fire_lasers(tier, rect):
    color = SHIP_TIERS[tier]["laser_color"]
    if tier == 1:
        shots = [(rect.centerx, rect.top - 10, 0.0, -12.0)]
    elif tier == 2:
        shots = [
            (rect.left + 2, rect.top + 6, 0.0, -13.0),
            (rect.right - 2, rect.top + 6, 0.0, -13.0),
        ]
    elif tier == 3:
        shots = [
            (rect.centerx, rect.top - 12, 0.0, -14.0),
            (rect.left + 4, rect.top + 4, -2.4, -13.0),
            (rect.right - 4, rect.top + 4, 2.4, -13.0),
        ]
    else:
        shots = [
            (rect.centerx - 8, rect.top - 12, 0.0, -15.0),
            (rect.centerx + 8, rect.top - 12, 0.0, -15.0),
            (rect.left - 4, rect.top + 6, -3.2, -13.5),
            (rect.right + 4, rect.top + 6, 3.2, -13.5),
        ]

    for x, y, vx, vy in shots:
        lasers.append({"x": float(x), "y": float(y), "vx": vx, "vy": vy, "color": color})


def draw_ship(surface, rect, tier, thrusting_up):
    cx, cy = rect.centerx, rect.centery
    flame_len = random.randint(16, 26) if thrusting_up else random.randint(6, 14)

    if tier == 1:
        flame = s_pts([(cx - 6, rect.bottom - 6), (cx + 6, rect.bottom - 6), (cx, rect.bottom + flame_len)])
        pygame.draw.polygon(surface, (255, 160, 40), flame)
        hull = s_pts([(cx, rect.top), (rect.left, rect.bottom), (cx, rect.bottom - 10), (rect.right, rect.bottom)])
        pygame.draw.polygon(surface, (0, 220, 255), hull)
        pygame.draw.polygon(surface, (220, 255, 255), hull, sc(2))
        pygame.draw.circle(surface, (255, 255, 255), (sx(cx), sy(cy + 2)), sc(5))

    elif tier == 2:
        for offset in (-10, 10):
            flame = s_pts([
                (cx + offset - 4, rect.bottom - 4),
                (cx + offset + 4, rect.bottom - 4),
                (cx + offset, rect.bottom + flame_len),
            ])
            pygame.draw.polygon(surface, (120, 255, 180), flame)
        hull = s_pts([
            (cx, rect.top - 4),
            (rect.left - 5, rect.bottom - 4),
            (rect.left + 4, rect.bottom),
            (cx, rect.bottom - 10),
            (rect.right - 4, rect.bottom),
            (rect.right + 5, rect.bottom - 4),
        ])
        pygame.draw.polygon(surface, (40, 220, 140), hull)
        pygame.draw.polygon(surface, (200, 255, 230), hull, sc(2))
        pygame.draw.rect(surface, (180, 255, 210), s_rect(pygame.Rect(rect.left - 1, rect.top + 8, 4, 16)))
        pygame.draw.rect(surface, (180, 255, 210), s_rect(pygame.Rect(rect.right - 3, rect.top + 8, 4, 16)))
        pygame.draw.circle(surface, (255, 255, 255), (sx(cx), sy(cy)), sc(5))

    elif tier == 3:
        for offset in (-11, 11):
            flame = s_pts([
                (cx + offset - 5, rect.bottom - 2),
                (cx + offset + 5, rect.bottom - 2),
                (cx + offset, rect.bottom + flame_len + 3),
            ])
            pygame.draw.polygon(surface, (255, 140, 40), flame)
        wings = s_pts([
            (cx, rect.top - 6),
            (rect.left - 10, rect.bottom - 2),
            (rect.left - 2, rect.bottom + 4),
            (cx, rect.bottom - 8),
            (rect.right + 2, rect.bottom + 4),
            (rect.right + 10, rect.bottom - 2),
        ])
        inner = s_pts([(cx, rect.top + 2), (rect.left + 6, rect.bottom - 6), (rect.right - 6, rect.bottom - 6)])
        pygame.draw.polygon(surface, (255, 185, 45), wings)
        pygame.draw.polygon(surface, (255, 240, 170), wings, sc(2))
        pygame.draw.polygon(surface, (255, 110, 30), inner)
        pygame.draw.circle(surface, (255, 255, 255), (sx(cx), sy(cy)), sc(6))

    else:
        for offset in (-14, 0, 14):
            extra = 6 if offset == 0 else 0
            flame = s_pts([
                (cx + offset - 4, rect.bottom),
                (cx + offset + 4, rect.bottom),
                (cx + offset, rect.bottom + flame_len + extra),
            ])
            pygame.draw.polygon(surface, (255, 90, 255), flame)
        hull = s_pts([
            (cx, rect.top - 8),
            (rect.left - 6, rect.top + 12),
            (rect.left - 14, rect.bottom),
            (rect.left - 4, rect.bottom + 4),
            (cx, rect.bottom - 6),
            (rect.right + 4, rect.bottom + 4),
            (rect.right + 14, rect.bottom),
            (rect.right + 6, rect.top + 12),
        ])
        pygame.draw.polygon(surface, (190, 50, 230), hull)
        pygame.draw.polygon(surface, (255, 210, 255), hull, sc(2))
        pygame.draw.rect(surface, (255, 180, 255), s_rect(pygame.Rect(rect.left - 8, rect.top + 6, 5, 22)))
        pygame.draw.rect(surface, (255, 180, 255), s_rect(pygame.Rect(rect.right + 3, rect.top + 6, 5, 22)))
        pygame.draw.circle(surface, (140, 255, 255), (sx(cx), sy(cy - 2)), sc(6))
        pygame.draw.circle(surface, (255, 255, 255), (sx(cx), sy(cy - 2)), sc(3))


def draw_flaming_asteroid(surface, asteroid, animate=True):
    cx, cy = asteroid["rect"].center
    r = asteroid["radius"]
    flicker = random.randint(-4, 7) if animate else 0
    sway = random.randint(-4, 4) if animate else 0

    outer_flame = s_pts([
        (cx - r * 0.95, cy - r * 0.1),
        (cx + r * 0.95, cy - r * 0.1),
        (cx + sway, cy - r * 2.5 - flicker),
    ])
    mid_flame = s_pts([
        (cx - r * 0.68, cy - r * 0.15),
        (cx + r * 0.68, cy - r * 0.15),
        (cx - sway * 0.5, cy - r * 1.9 - flicker * 0.7),
    ])
    inner_flame = s_pts([
        (cx - r * 0.38, cy - r * 0.2),
        (cx + r * 0.38, cy - r * 0.2),
        (cx, cy - r * 1.35 - flicker * 0.4),
    ])
    pygame.draw.polygon(surface, (215, 40, 15), outer_flame)
    pygame.draw.polygon(surface, (255, 125, 20), mid_flame)
    pygame.draw.polygon(surface, (255, 235, 110), inner_flame)

    pygame.draw.circle(surface, (255, 95, 20), (sx(cx), sy(cy + 2)), sc(r + 3))

    points = []
    for angle, dist in asteroid["shape"]:
        px = cx + math.cos(angle + asteroid["angle"]) * dist
        py = cy + math.sin(angle + asteroid["angle"]) * dist
        points.append((sx(px), sy(py)))

    pygame.draw.polygon(surface, asteroid["color"], points)
    pygame.draw.polygon(surface, (255, 145, 45), points, sc(2))

    for i in range(0, 8, 3):
        angle, dist = asteroid["shape"][i]
        ex = cx + math.cos(angle + asteroid["angle"]) * (dist * 0.75)
        ey = cy + math.sin(angle + asteroid["angle"]) * (dist * 0.75)
        pygame.draw.line(surface, (255, 120, 25), (sx(cx), sy(cy)), (sx(ex), sy(ey)), sc(2))

    pygame.draw.circle(surface, (255, 185, 50), (sx(cx), sy(cy)), sc(max(3, r // 4)))
    pygame.draw.circle(surface, (255, 245, 175), (sx(cx), sy(cy)), sc(max(2, r // 7)))


def draw_boss(surface, b, animate=True):
    cx, cy = b["x"], b["y"]
    r = b["radius"]
    flicker = random.randint(-5, 9) if animate else 0

    for offset in (-26, 0, 26):
        extra = 20 if offset == 0 else 0
        plume = s_pts([
            (cx + offset - 22, cy - 10),
            (cx + offset + 22, cy - 10),
            (cx + offset + (random.randint(-5, 5) if animate else 0), cy - r - 34 - extra - flicker),
        ])
        pygame.draw.polygon(surface, (210, 35, 15), plume)
        inner_plume = s_pts([
            (cx + offset - 12, cy - 12),
            (cx + offset + 12, cy - 12),
            (cx + offset, cy - r - 16 - extra // 2 - flicker // 2),
        ])
        pygame.draw.polygon(surface, (255, 155, 30), inner_plume)

    pygame.draw.circle(surface, (255, 75, 20), (sx(cx), sy(cy)), sc(r + 7 + flicker // 2), sc(4))

    points = []
    for angle, dist in b["shape"]:
        px = cx + math.cos(angle + b["angle"]) * dist
        py = cy + math.sin(angle + b["angle"]) * dist
        points.append((sx(px), sy(py)))

    if b["hit_flash"] > 0:
        fill_color = (255, 245, 225)
        rim_color = (255, 255, 255)
        crack_color = (255, 220, 140)
    else:
        fill_color = (52, 22, 22)
        rim_color = (255, 130, 40)
        crack_color = (255, 105, 25)

    pygame.draw.polygon(surface, fill_color, points)
    pygame.draw.polygon(surface, rim_color, points, sc(3))

    for i in range(0, 12, 2):
        angle, dist = b["shape"][i]
        ex = cx + math.cos(angle + b["angle"]) * (dist * 0.82)
        ey = cy + math.sin(angle + b["angle"]) * (dist * 0.82)
        pygame.draw.line(surface, crack_color, (sx(cx), sy(cy)), (sx(ex), sy(ey)), sc(3))

    core_pulse = int(math.sin(pygame.time.get_ticks() * 0.015) * 3) if animate else 0
    pygame.draw.circle(surface, (255, 90, 20), (sx(cx), sy(cy)), sc(22 + core_pulse))
    pygame.draw.circle(surface, (255, 210, 75), (sx(cx), sy(cy)), sc(13 + core_pulse // 2))
    pygame.draw.circle(surface, (255, 255, 210), (sx(cx), sy(cy)), sc(6))


def draw_volume_bar(surface, center_x, y, width=200, height=12):
    """Draw a 10-step volume bar centered at (center_x, y)."""
    segments = 10
    gap = 4
    seg_w = (width - gap * (segments - 1)) / segments
    start_x = center_x - width / 2.0
    filled_count = 0 if is_muted else (volume_level // 10)

    for i in range(segments):
        rect = s_rect(pygame.Rect(
            int(round(start_x + i * (seg_w + gap))),
            int(round(y)),
            int(round(seg_w)),
            height,
        ))
        if i < filled_count:
            color = (100, 255, 160) if i < 7 else (255, 210, 80)
        else:
            color = (45, 55, 80)
        pygame.draw.rect(surface, color, rect, border_radius=sc(2))


def draw_volume_popup(surface, center_x):
    """Show a brief volume toast whenever the player changes volume or mutes."""
    box = s_rect(pygame.Rect(center_x - 135, 502, 270, 56))
    pygame.draw.rect(surface, (16, 22, 42), box, border_radius=sc(10))
    border_col = (255, 110, 110) if (is_muted or volume_level == 0) else (0, 225, 255)
    pygame.draw.rect(surface, border_col, box, sc(2), border_radius=sc(10))

    label = small_font.render(f"VOLUME: {volume_status_text()}", True, (240, 245, 255))
    surface.blit(label, label.get_rect(center=(sx(center_x), sy(518))))
    draw_volume_bar(surface, center_x, 535, width=210, height=11)


def draw_leaderboard(surface, center_x, start_y, records, highlight_entry=None):
    header = hud_font.render(f"HALL OF FAME  ({HIGH_SCORE_BENCHMARK}+ PTS)", True, (255, 215, 95))
    surface.blit(header, header.get_rect(center=(sx(center_x), sy(start_y))))

    if not records:
        empty = small_font.render(
            f"No records yet — score {HIGH_SCORE_BENCHMARK}+ to claim #1!",
            True,
            (155, 165, 190),
        )
        surface.blit(empty, empty.get_rect(center=(sx(center_x), sy(start_y + 42))))
        return

    for idx, entry in enumerate(records):
        rank = idx + 1
        is_new = highlight_entry is not None and entry is highlight_entry
        tag = "  < NEW!" if is_new else ""
        line = f"#{rank}  {entry['name']:<12}  {entry['score']:>5} PTS   LV {entry['level']:<2}{tag}"

        if is_new:
            color = (100, 255, 160)
        elif rank == 1:
            color = (255, 225, 100)
        else:
            color = (210, 220, 235)

        row_surf = small_font.render(line, True, color)
        surface.blit(row_surf, row_surf.get_rect(center=(sx(center_x), sy(start_y + 32 + idx * 24))))


def get_loading_message(progress):
    msg = LOADING_MESSAGES[0][1]
    for threshold, text in LOADING_MESSAGES:
        if progress >= threshold:
            msg = text
    return msg


def save_current_record(raw_name):
    global leaderboard, best_score, last_saved_entry, game_state

    clean_name = raw_name.strip().upper()[:12] or "PILOT"
    entry = {"name": clean_name, "score": score, "level": level}
    leaderboard.append(entry)
    leaderboard.sort(key=lambda item: item["score"], reverse=True)
    leaderboard = leaderboard[:MAX_RECORDS]
    best_score = leaderboard[0]["score"]
    last_saved_entry = entry
    save_leaderboard(leaderboard)
    play_sfx(upgrade_sfx)
    game_state = "GAME_OVER"


while running:
    # 1. Handle window close, responsive resize, fullscreen toggle, volume, and game input
    for event in pygame.event.get():
        if event.type == pygame.QUIT:
            running = False

        elif event.type == pygame.VIDEORESIZE and not is_fullscreen:
            WINDOWED_SIZE[0], WINDOWED_SIZE[1] = event.w, event.h
            update_viewport(event.w, event.h)

        elif event.type == pygame.KEYDOWN:
            if event.key == pygame.K_F11 or (event.key == pygame.K_RETURN and (event.mod & pygame.KMOD_ALT)):
                toggle_fullscreen()
                continue

            if game_state == "ENTER_NAME":
                if event.key == pygame.K_RETURN:
                    save_current_record(player_name_input)
                elif event.key == pygame.K_ESCAPE:
                    save_current_record(player_name_input or "PILOT")
                elif event.key == pygame.K_BACKSPACE:
                    player_name_input = player_name_input[:-1]
                elif len(player_name_input) < 12 and event.unicode.isprintable():
                    if event.unicode.isalnum() or event.unicode in " _-":
                        player_name_input += event.unicode.upper()
                continue

            # Global volume controls (- / + to step by 10%, V to mute/unmute)
            if event.key in (pygame.K_MINUS, pygame.K_KP_MINUS):
                change_volume(-10)
                continue
            elif event.key in (pygame.K_EQUALS, pygame.K_PLUS, pygame.K_KP_PLUS):
                change_volume(10)
                continue
            elif event.key == pygame.K_v:
                toggle_mute()
                continue

            # Allow skipping Splash or Loading screens with Space / Enter / Esc
            if game_state == "SPLASH":
                if event.key in (pygame.K_SPACE, pygame.K_RETURN, pygame.K_ESCAPE):
                    game_state = "LOADING"
                    loading_progress = 0.0
                    loading_hold_timer = 0
                continue

            if game_state == "LOADING":
                if event.key in (pygame.K_SPACE, pygame.K_RETURN, pygame.K_ESCAPE):
                    game_state = "MENU"
                continue

            if event.key == pygame.K_u:
                upgrades_enabled = not upgrades_enabled

            if game_state == "MENU":
                if event.key in (pygame.K_RETURN, pygame.K_SPACE):
                    reset_game()
                    game_state = "PLAYING"
                    play_sfx(start_sfx)
                elif event.key in (pygame.K_q, pygame.K_ESCAPE):
                    running = False

            elif game_state == "PLAYING":
                if event.key in (pygame.K_p, pygame.K_ESCAPE):
                    game_state = "PAUSED"
                    play_sfx(pause_sfx)

            elif game_state == "PAUSED":
                if event.key in (pygame.K_p, pygame.K_ESCAPE):
                    game_state = "PLAYING"
                    play_sfx(pause_sfx)
                elif event.key == pygame.K_r:
                    reset_game()
                    game_state = "PLAYING"
                    play_sfx(start_sfx)
                elif event.key == pygame.K_m:
                    game_state = "MENU"
                elif event.key == pygame.K_q:
                    running = False

            elif game_state == "GAME_OVER":
                if event.key == pygame.K_r:
                    reset_game()
                    game_state = "PLAYING"
                    play_sfx(start_sfx)
                elif event.key == pygame.K_m:
                    game_state = "MENU"
                elif event.key in (pygame.K_q, pygame.K_ESCAPE):
                    running = False

    if volume_popup_timer > 0:
        volume_popup_timer -= 1

    # 2. Scroll stars (hyperdrive speed on Splash, medium on Loading, normal elsewhere)
    if game_state != "PAUSED":
        star_mult = 5.5 if game_state == "SPLASH" else (2.2 if game_state == "LOADING" else 1.0)
        for star in stars:
            star[1] += star[2] * star_mult
            if star[1] > LOGICAL_H:
                star[0] = random.uniform(0, logical_w)
                star[1] = 0.0

        for p in particles[:]:
            p[0] += p[2]
            p[1] += p[3]
            p[4] -= 1
            if p[4] <= 0:
                particles.remove(p)

    # Advance Splash and Loading timers
    if game_state == "SPLASH":
        splash_timer += 1
        if splash_timer >= SPLASH_DURATION:
            game_state = "LOADING"
            loading_progress = 0.0
            loading_hold_timer = 0

    elif game_state == "LOADING":
        if loading_progress < 100.0:
            # Slight organic speed variation so the bar feels like real engine boot-up
            step = random.uniform(0.55, 1.35)
            loading_progress = min(100.0, loading_progress + step)
        else:
            loading_hold_timer += 1
            if loading_hold_timer >= 24:
                game_state = "MENU"
                play_sfx(start_sfx)

    thrusting_up = False

    # 3. Run active gameplay ONLY when game_state == "PLAYING"
    if game_state == "PLAYING":
        if upgrade_banner_timer > 0:
            upgrade_banner_timer -= 1
        if boss_banner_timer > 0:
            boss_banner_timer -= 1

        frames_survived += 1
        score = (frames_survived // 60) + bonus_points
        if score > best_score:
            best_score = score
        if score > starting_best:
            beat_best_this_run = True

        level = (frames_survived // 300) + 1
        asteroid_speed = min(4 + (level - 1), 12)
        base_delay = max(30 - (level - 1) * 3, 8)
        spawn_delay = max(6, int(round(base_delay * (800.0 / logical_w))))

        # Ship evolution every 5 levels
        target_tier = min(4, (level // 5) + 1) if upgrades_enabled else 1
        if target_tier > current_tier:
            current_tier = target_tier
            upgrade_banner_text = f"UPGRADED: {SHIP_TIERS[current_tier]['name']}!"
            upgrade_banner_timer = 150
            spawn_sparks(
                player_rect.centerx,
                player_rect.centery,
                SHIP_TIERS[current_tier]["laser_color"],
                24,
            )
            play_sfx(upgrade_sfx)
        else:
            current_tier = target_tier

        # Giant Inferno Titan boss every 5 levels
        boss_tier = level // 5
        if boss is None and boss_tier > last_boss_tier:
            boss = spawn_boss(boss_tier)
            last_boss_tier = boss_tier
            boss_banner_text = f"WARNING: LV {boss_tier * 5} INFERNO TITAN!"
            boss_banner_timer = 150
            play_sfx(boss_warn_sfx)

        ship_stats = SHIP_TIERS[current_tier]
        player_speed = ship_stats["speed"]

        if shoot_cooldown > 0:
            shoot_cooldown -= 1
        if invincible_timer > 0:
            invincible_timer -= 1

        # Move ship & fire lasers
        keys = pygame.key.get_pressed()
        if keys[pygame.K_LEFT] or keys[pygame.K_a]:
            player_rect.x -= player_speed
        if keys[pygame.K_RIGHT] or keys[pygame.K_d]:
            player_rect.x += player_speed
        if keys[pygame.K_UP] or keys[pygame.K_w]:
            player_rect.y -= player_speed
            thrusting_up = True
        if keys[pygame.K_DOWN] or keys[pygame.K_s]:
            player_rect.y += player_speed

        if keys[pygame.K_SPACE] and shoot_cooldown == 0:
            fire_lasers(current_tier, player_rect)
            shoot_cooldown = ship_stats["cooldown"]
            play_sfx(laser_sfx)

        # Keep ship inside the responsive playfield
        if player_rect.x < 10:
            player_rect.x = 10
        if player_rect.x > logical_w - 10 - player_size:
            player_rect.x = logical_w - 10 - player_size
        if player_rect.y < 10:
            player_rect.y = 10
        if player_rect.y > LOGICAL_H - player_size:
            player_rect.y = LOGICAL_H - player_size

        # Move player lasers
        for bolt in lasers[:]:
            bolt["x"] += bolt["vx"]
            bolt["y"] += bolt["vy"]
            if bolt["y"] < -20 or bolt["x"] < -20 or bolt["x"] > logical_w + 20:
                lasers.remove(bolt)

        # Update Boss Asteroid & shed fiery embers
        if boss is not None:
            boss["angle"] += 0.015
            if boss["hit_flash"] > 0:
                boss["hit_flash"] -= 1

            if random.random() < 0.45:
                spawn_ember(
                    boss["x"] + random.uniform(-boss["radius"], boss["radius"]),
                    boss["y"] - boss["radius"] * 0.5,
                )

            if boss["y"] < boss["target_y"]:
                boss["y"] += 2.5
            else:
                boss["x"] += boss["vx"]
                if boss["x"] < boss["radius"] + 25:
                    boss["x"] = boss["radius"] + 25
                    boss["vx"] = abs(boss["vx"])
                elif boss["x"] > logical_w - boss["radius"] - 25:
                    boss["x"] = logical_w - boss["radius"] - 25
                    boss["vx"] = -abs(boss["vx"])

                boss["attack_timer"] -= 1
                if boss["attack_timer"] <= 0:
                    shard_count = min(5, 2 + boss["tier"])
                    for i in range(shard_count):
                        spread = (i - (shard_count - 1) / 2.0) * 1.9
                        boss_shots.append({
                            "x": boss["x"],
                            "y": boss["y"] + boss["radius"] - 10,
                            "vx": spread,
                            "vy": 4.8 + boss["tier"] * 0.4,
                            "radius": 9,
                        })
                    boss["attack_timer"] = max(42, 78 - boss["tier"] * 8)

        # Move boss magma shards
        for shard in boss_shots[:]:
            shard["x"] += shard["vx"]
            shard["y"] += shard["vy"]
            if random.random() < 0.25:
                spawn_ember(shard["x"], shard["y"])
            if shard["y"] > LOGICAL_H + 20 or shard["x"] < -20 or shard["x"] > logical_w + 20:
                boss_shots.remove(shard)

        # Spawn and move Shield Orbs
        if not has_shield and len(powerups) == 0:
            shield_spawn_timer += 1
            if shield_spawn_timer >= 600:
                orb_x = random.randint(40, max(40, logical_w - 40))
                powerups.append(pygame.Rect(orb_x, -28, 28, 28))
                shield_spawn_timer = 0

        for orb in powerups[:]:
            orb.y += 3
            if player_rect.colliderect(orb):
                has_shield = True
                powerups.remove(orb)
                spawn_sparks(player_rect.centerx, player_rect.centery, (80, 220, 255), 14)
                play_sfx(shield_up_sfx)
            elif orb.top > LOGICAL_H:
                powerups.remove(orb)

        # Spawn, spin, and move flaming asteroids
        effective_delay = spawn_delay * 2 if boss is not None else spawn_delay
        spawn_timer += 1
        if spawn_timer >= effective_delay:
            asteroids.append(spawn_asteroid())
            spawn_timer = 0

        for asteroid in asteroids[:]:
            fall_speed = max(2, asteroid_speed + asteroid["speed_offset"])
            asteroid["rect"].y += fall_speed
            asteroid["angle"] += asteroid["spin"]
            if random.random() < 0.22:
                spawn_ember(
                    asteroid["rect"].centerx + random.randint(-asteroid["radius"] // 2, asteroid["radius"] // 2),
                    asteroid["rect"].top,
                )
            if asteroid["rect"].top > LOGICAL_H + 40:
                asteroids.remove(asteroid)

        # Check laser hits on Boss and flaming asteroids
        for bolt in lasers[:]:
            bolt_rect = pygame.Rect(int(bolt["x"]) - 2, int(bolt["y"]), 5, 16)
            hit_something = False

            if boss is not None:
                r = boss["radius"]
                boss_hitbox = pygame.Rect(int(boss["x"] - r), int(boss["y"] - r), r * 2, r * 2).inflate(-14, -14)
                if bolt_rect.colliderect(boss_hitbox):
                    lasers.remove(bolt)
                    hit_something = True
                    boss["hp"] -= 1
                    boss["hit_flash"] = 3
                    spawn_sparks(bolt["x"], bolt["y"], (255, 190, 80), 4)
                    play_sfx(boss_hit_sfx)

                    if boss["hp"] <= 0:
                        reward = 50 * boss["tier"]
                        bonus_points += reward
                        spawn_sparks(boss["x"], boss["y"], (255, 95, 25), 36)
                        spawn_sparks(boss["x"], boss["y"], (255, 235, 120), 22)
                        play_sfx(boss_explode_sfx)

                        for shard in boss_shots:
                            spawn_sparks(shard["x"], shard["y"], (255, 140, 60), 5)
                        boss_shots.clear()
                        if not has_shield:
                            powerups.append(pygame.Rect(int(boss["x"]) - 14, int(boss["y"]) - 14, 28, 28))

                        boss_banner_text = f"BOSS DESTROYED! +{reward} PTS"
                        boss_banner_timer = 150
                        boss = None

            if hit_something:
                continue

            for asteroid in asteroids[:]:
                if bolt_rect.colliderect(asteroid["rect"]):
                    lasers.remove(bolt)
                    asteroids.remove(asteroid)
                    bonus_points += 2
                    spawn_sparks(asteroid["rect"].centerx, asteroid["rect"].centery, (255, 110, 25), 8)
                    spawn_sparks(asteroid["rect"].centerx, asteroid["rect"].centery, (255, 225, 100), 5)
                    play_sfx(explode_sfx)
                    break

        # Check damage to player
        if invincible_timer == 0:
            player_hitbox = player_rect.inflate(-14, -14)
            took_hit = False

            for asteroid in asteroids[:]:
                if player_hitbox.colliderect(asteroid["rect"].inflate(-8, -8)):
                    if has_shield:
                        asteroids.remove(asteroid)
                    took_hit = True
                    break

            if not took_hit:
                for shard in boss_shots[:]:
                    shard_rect = pygame.Rect(
                        int(shard["x"] - shard["radius"]),
                        int(shard["y"] - shard["radius"]),
                        shard["radius"] * 2,
                        shard["radius"] * 2,
                    ).inflate(-4, -4)
                    if player_hitbox.colliderect(shard_rect):
                        boss_shots.remove(shard)
                        took_hit = True
                        break

            if not took_hit and boss is not None:
                r = boss["radius"]
                boss_hitbox = pygame.Rect(int(boss["x"] - r), int(boss["y"] - r), r * 2, r * 2).inflate(-20, -20)
                if player_hitbox.colliderect(boss_hitbox):
                    took_hit = True

            if took_hit:
                if has_shield:
                    has_shield = False
                    invincible_timer = 60
                    spawn_sparks(player_rect.centerx, player_rect.centery, (80, 220, 255), 18)
                    play_sfx(shield_break_sfx)
                else:
                    spawn_sparks(player_rect.centerx, player_rect.centery, (255, 160, 60), 24)
                    play_sfx(game_over_sfx)
                    if qualifies_for_leaderboard(score, leaderboard):
                        player_name_input = ""
                        game_state = "ENTER_NAME"
                    else:
                        game_state = "GAME_OVER"

    # 4. Draw directly to the native screen for maximum sharpness
    cx = logical_w // 2
    mode_label = "Windowed" if is_fullscreen else "Fullscreen"
    vol_color = (255, 110, 110) if (is_muted or volume_level == 0) else (150, 220, 255)

    screen.fill((10, 12, 24))
    for star in stars:
        brightness = 80 + star[2] * 55
        if game_state == "SPLASH":
            # Stretch stars into glowing hyperdrive streaks
            streak_len = star[2] * 11
            pygame.draw.line(
                screen,
                (min(255, brightness + 30), min(255, brightness + 30), 255),
                (sx(star[0]), sy(star[1] - streak_len)),
                (sx(star[0]), sy(star[1])),
                sc(1.3),
            )
        else:
            pygame.draw.circle(
                screen,
                (brightness, brightness, brightness),
                (sx(star[0]), sy(star[1])),
                sc(star[2] * 0.55 + 0.6),
            )

    # --- SPLASH INTRO SCREEN ---
    if game_state == "SPLASH":
        pulse = int(math.sin(splash_timer * 0.12) * 8)
        # Expanding cybernetic rings behind the emblem
        pygame.draw.circle(screen, (20, 60, 95), (sx(cx), sy(248)), sc(95 + pulse), sc(2))
        pygame.draw.circle(screen, (0, 175, 225), (sx(cx), sy(248)), sc(68 - pulse // 2), sc(2))

        # Showcase the Apex Dreadnought soaring in the center of the emblem
        emblem_rect = pygame.Rect(cx - 20, 226, 40, 40)
        draw_ship(screen, emblem_rect, 4, True)

        studio_text = big_font.render("SPACE BADGER ARCADE", True, (0, 230, 255))
        presents_text = hud_font.render("P R E S E N T S", True, (255, 190, 85))
        tagline_text = small_font.render("AN ORIGINAL PYTHON ARCADE EXPERIENCE", True, (150, 165, 195))
        skip_text = small_font.render("Press SPACE to Skip", True, (95, 108, 135))

        screen.blit(studio_text, studio_text.get_rect(center=(sx(cx), sy(378))))
        screen.blit(presents_text, presents_text.get_rect(center=(sx(cx), sy(432))))
        screen.blit(tagline_text, tagline_text.get_rect(center=(sx(cx), sy(474))))
        screen.blit(skip_text, skip_text.get_rect(center=(sx(cx), sy(560))))

        # Smooth fade-in at the start and fade-out at the end
        fade_alpha = 0
        if splash_timer < 30:
            fade_alpha = int(255 * (1.0 - splash_timer / 30.0))
        elif splash_timer > SPLASH_DURATION - 30:
            fade_alpha = int(255 * ((splash_timer - (SPLASH_DURATION - 30)) / 30.0))
        if fade_alpha > 0:
            fade_surface.set_alpha(max(0, min(255, fade_alpha)))
            screen.blit(fade_surface, (0, 0))

    # --- ANIMATED LOADING SCREEN ---
    elif game_state == "LOADING":
        title_text = title_font.render("ASTEROID BADGER", True, (0, 225, 255))
        subtitle_text = small_font.render("PREPARE FOR ORBITAL ENTRY", True, (255, 165, 70))
        screen.blit(title_text, title_text.get_rect(center=(sx(cx), sy(150))))
        screen.blit(subtitle_text, subtitle_text.get_rect(center=(sx(cx), sy(196))))

        # Progress bar frame
        bar_w = 460
        bar_h = 22
        bar_left = cx - bar_w // 2
        bar_top = 330
        outer_bar = s_rect(pygame.Rect(bar_left, bar_top, bar_w, bar_h))
        pygame.draw.rect(screen, (18, 26, 48), outer_bar, border_radius=sc(10))

        fill_w = int(bar_w * (loading_progress / 100.0))
        if fill_w > 4:
            fill_rect = s_rect(pygame.Rect(bar_left + 2, bar_top + 2, max(4, fill_w - 4), bar_h - 4))
            bar_color = (0, 225, 255) if loading_progress < 95 else (100, 255, 160)
            pygame.draw.rect(screen, bar_color, fill_rect, border_radius=sc(8))

        pygame.draw.rect(screen, (120, 220, 255), outer_bar, sc(2), border_radius=sc(10))

        # Mini ship gliding across the top of the progress bar as it charges up
        ship_x = bar_left + fill_w - 20
        loader_ship_rect = pygame.Rect(ship_x, bar_top - 52, 40, 40)
        preview_tier = min(4, int(loading_progress // 25) + 1)
        draw_ship(screen, loader_ship_rect, preview_tier, True)

        pct_text = hud_font.render(f"LOADING  {int(loading_progress)}%", True, (255, 255, 255))
        status_text = small_font.render(get_loading_message(loading_progress), True, (165, 215, 245))
        skip_text = small_font.render("Press SPACE to Skip", True, (95, 108, 135))

        screen.blit(pct_text, pct_text.get_rect(center=(sx(cx), sy(384))))
        screen.blit(status_text, status_text.get_rect(center=(sx(cx), sy(424))))
        screen.blit(skip_text, skip_text.get_rect(center=(sx(cx), sy(560))))

    # --- MENU SCREEN ---
    elif game_state == "MENU":
        bob = int(math.sin(pygame.time.get_ticks() * 0.005) * 6)
        title_text = title_font.render("ASTEROID BADGER", True, (0, 225, 255))
        subtitle_text = small_font.render("DODGE  •  BLAST  •  EVOLVE  •  DEFEAT TITANS", True, (255, 165, 70))
        screen.blit(title_text, title_text.get_rect(center=(sx(cx), sy(64))))
        screen.blit(subtitle_text, subtitle_text.get_rect(center=(sx(cx), sy(102))))

        preview_rect = pygame.Rect(cx - 20, 132 + bob, 40, 40)
        draw_ship(screen, preview_rect, 1, True)

        draw_leaderboard(screen, cx, 218, leaderboard)

        opt_state = "ON" if upgrades_enabled else "OFF"
        opt_color = (100, 255, 160) if upgrades_enabled else (255, 110, 110)
        opt_label = small_font.render(f"Ship Evolution Every 5 Levels [U]: {opt_state}", True, opt_color)
        vol_label = small_font.render(f"Volume [-/+]: {volume_status_text()}   •   Mute [V]", True, vol_color)
        screen.blit(opt_label, opt_label.get_rect(center=(sx(cx), sy(396))))
        screen.blit(vol_label, vol_label.get_rect(center=(sx(cx), sy(424))))

        if (pygame.time.get_ticks() // 450) % 2 == 0:
            start_label = hud_font.render("Press ENTER or SPACE to Launch", True, (255, 255, 255))
            screen.blit(start_label, start_label.get_rect(center=(sx(cx), sy(472))))

        controls_1 = small_font.render("Move: Arrows/WASD   •   Fire: Space   •   Pause: P", True, (150, 165, 195))
        controls_2 = small_font.render(
            f"{mode_label}: F11   •   Upgrades: U   •   Vol: -/+/V   •   Quit: Q",
            True,
            (125, 140, 170),
        )
        screen.blit(controls_1, controls_1.get_rect(center=(sx(cx), sy(536))))
        screen.blit(controls_2, controls_2.get_rect(center=(sx(cx), sy(564))))

    # --- GAMEPLAY / PAUSED / ENTER_NAME / GAME OVER SCENE ---
    else:
        animate_fire = game_state == "PLAYING"
        pulse = int(math.sin(pygame.time.get_ticks() * 0.01) * 3)

        for p in particles:
            pygame.draw.circle(screen, p[5], (sx(p[0]), sy(p[1])), sc(max(1, p[4] / 8.0)))

        for orb in powerups:
            ox, oy = sx(orb.centerx), sy(orb.centery)
            pygame.draw.circle(screen, (60, 200, 255), (ox, oy), sc(14 + pulse), sc(2))
            pygame.draw.circle(screen, (140, 240, 255), (ox, oy), sc(9))
            s_icon = small_font.render("S", True, (10, 20, 40))
            screen.blit(s_icon, s_icon.get_rect(center=(ox, oy)))

        for bolt in lasers:
            bolt_rect = s_rect(pygame.Rect(int(bolt["x"]) - 2, int(bolt["y"]), 5, 16))
            pygame.draw.rect(screen, bolt["color"], bolt_rect)
            inner_bolt = bolt_rect.inflate(-max(2, sc(2)), -max(4, sc(4)))
            if inner_bolt.width > 0 and inner_bolt.height > 0:
                pygame.draw.rect(screen, (255, 255, 255), inner_bolt)

        ship_visible = invincible_timer == 0 or (invincible_timer // 4) % 2 == 0
        if game_state in ("PLAYING", "PAUSED") and ship_visible:
            draw_ship(screen, player_rect, current_tier, thrusting_up)
            if has_shield:
                pygame.draw.circle(
                    screen,
                    (80, 220, 255),
                    (sx(player_rect.centerx), sy(player_rect.centery)),
                    sc(34 + pulse // 2),
                    sc(2),
                )

        for asteroid in asteroids:
            draw_flaming_asteroid(screen, asteroid, animate=animate_fire)

        if boss is not None:
            draw_boss(screen, boss, animate=animate_fire)

        for shard in boss_shots:
            shx, shy = sx(shard["x"]), sy(shard["y"])
            pygame.draw.circle(screen, (255, 60, 15), (shx, shy), sc(shard["radius"] + 2))
            pygame.draw.circle(screen, (255, 160, 35), (shx, shy), sc(shard["radius"] - 1))
            pygame.draw.circle(screen, (255, 245, 150), (shx, shy), sc(max(2, shard["radius"] - 5)))

        # Crisp native HUD anchored to screen edges
        score_text = hud_font.render(f"Score: {score}", True, (255, 255, 255))
        level_text = hud_font.render(f"Level: {level}", True, (255, 220, 100))
        tier_label = SHIP_TIERS[current_tier]["name"]
        tier_color = SHIP_TIERS[current_tier]["laser_color"]
        ship_text = small_font.render(f"Ship: {tier_label}", True, tier_color)

        best_text = hud_font.render(f"Best: {best_score}", True, (100, 255, 160))
        opt_state = "ON" if upgrades_enabled else "OFF"
        opt_color = (100, 255, 160) if upgrades_enabled else (255, 110, 110)
        opt_text = small_font.render(f"Upgrades [U]: {opt_state}", True, opt_color)
        vol_hud_text = small_font.render(f"Vol [-/+]: {volume_status_text()}", True, vol_color)

        screen.blit(score_text, (sx(15), sy(15)))
        screen.blit(level_text, (sx(15), sy(44)))
        screen.blit(ship_text, (sx(15), sy(74)))
        screen.blit(best_text, best_text.get_rect(topright=(win_w - sx(15), sy(15))))
        screen.blit(opt_text, opt_text.get_rect(topright=(win_w - sx(15), sy(46))))
        screen.blit(vol_hud_text, vol_hud_text.get_rect(topright=(win_w - sx(15), sy(70))))

        if has_shield:
            shield_text = small_font.render("SHIELD ACTIVE", True, (80, 220, 255))
            screen.blit(shield_text, shield_text.get_rect(topright=(win_w - sx(15), sy(94))))

        if boss is not None:
            bar_x = sx(cx - 140)
            bar_y = sy(38)
            bar_w = sx(280)
            bar_h = sy(14)
            hp_ratio = max(0.0, boss["hp"] / boss["max_hp"])
            boss_title = small_font.render(f"INFERNO TITAN  ({boss['hp']}/{boss['max_hp']})", True, (255, 130, 65))
            screen.blit(boss_title, boss_title.get_rect(center=(sx(cx), sy(22))))
            pygame.draw.rect(screen, (45, 18, 18), (bar_x, bar_y, bar_w, bar_h))
            pygame.draw.rect(screen, (255, 95, 25), (bar_x, bar_y, int(bar_w * hp_ratio), bar_h))
            pygame.draw.rect(screen, (255, 225, 180), (bar_x, bar_y, bar_w, bar_h), sc(2))

        if game_state == "PLAYING":
            if upgrade_banner_timer > 0:
                banner = hud_font.render(upgrade_banner_text, True, tier_color)
                screen.blit(banner, banner.get_rect(center=(sx(cx), sy(112))))

            if boss_banner_timer > 0:
                b_color = (255, 110, 50) if "WARNING" in boss_banner_text else (120, 255, 160)
                b_banner = hud_font.render(boss_banner_text, True, b_color)
                screen.blit(b_banner, b_banner.get_rect(center=(sx(cx), sy(148))))

        controls_text = small_font.render(
            f"Move: Arrows/WASD  •  Fire: Space  •  Pause: P  •  Vol: -/+/V  •  {mode_label}: F11",
            True,
            (120, 130, 155),
        )
        screen.blit(controls_text, controls_text.get_rect(midbottom=(sx(cx), win_h - sy(12))))

        # PAUSE OVERLAY (with interactive volume meter)
        if game_state == "PAUSED":
            screen.blit(overlay, (0, 0))
            pause_text = big_font.render("PAUSED", True, (255, 255, 255))
            resume_text = hud_font.render("Press P to Resume", True, (100, 255, 160))
            pause_vol_text = small_font.render(
                f"Volume [-/+]: {volume_status_text()}   •   Mute [V]",
                True,
                vol_color,
            )
            nav_text = small_font.render(
                f"R: Restart   •   M: Main Menu   •   F11: {mode_label}   •   Q: Quit",
                True,
                (200, 205, 220),
            )
            screen.blit(pause_text, pause_text.get_rect(center=(sx(cx), sy(205))))
            screen.blit(resume_text, resume_text.get_rect(center=(sx(cx), sy(270))))
            screen.blit(pause_vol_text, pause_vol_text.get_rect(center=(sx(cx), sy(322))))
            draw_volume_bar(screen, cx, 344, width=220, height=12)
            screen.blit(nav_text, nav_text.get_rect(center=(sx(cx), sy(396))))

        # HIGH SCORE NAME ENTRY OVERLAY (only shown for scores >= 70 that crack Top 5)
        elif game_state == "ENTER_NAME":
            screen.blit(overlay, (0, 0))
            if beat_best_this_run:
                headline = title_font.render("NEW #1 HIGH SCORE!", True, (100, 255, 160))
            else:
                headline = title_font.render("NEW TOP 5 RECORD!", True, (255, 220, 95))
            screen.blit(headline, headline.get_rect(center=(sx(cx), sy(155))))

            stat_line = hud_font.render(f"Score: {score}   •   Level: {level}", True, (255, 255, 255))
            screen.blit(stat_line, stat_line.get_rect(center=(sx(cx), sy(212))))

            prompt = hud_font.render("ENTER YOUR NAME:", True, (0, 225, 255))
            screen.blit(prompt, prompt.get_rect(center=(sx(cx), sy(272))))

            box_rect = pygame.Rect(sx(cx - 190), sy(302), sx(380), sy(56))
            pygame.draw.rect(screen, (18, 24, 44), box_rect, border_radius=sc(8))
            pygame.draw.rect(screen, (0, 225, 255), box_rect, sc(2), border_radius=sc(8))

            cursor = "_" if (pygame.time.get_ticks() // 350) % 2 == 0 else " "
            typed_surf = hud_font.render(player_name_input + cursor, True, (255, 255, 255))
            screen.blit(typed_surf, typed_surf.get_rect(center=box_rect.center))

            hint_1 = small_font.render("Type up to 12 characters, then press ENTER to save", True, (185, 195, 215))
            hint_2 = small_font.render("Press ESC to skip (saves as PILOT)", True, (130, 140, 165))
            screen.blit(hint_1, hint_1.get_rect(center=(sx(cx), sy(392))))
            screen.blit(hint_2, hint_2.get_rect(center=(sx(cx), sy(424))))

        # GAME OVER OVERLAY WITH HALL OF FAME
        elif game_state == "GAME_OVER":
            screen.blit(overlay, (0, 0))
            over_text = big_font.render("GAME OVER", True, (255, 255, 255))
            screen.blit(over_text, over_text.get_rect(center=(sx(cx), sy(88))))

            final_text = hud_font.render(f"Final Score: {score}   •   Level: {level}", True, (255, 220, 100))
            screen.blit(final_text, final_text.get_rect(center=(sx(cx), sy(142))))

            if last_saved_entry is None and score < HIGH_SCORE_BENCHMARK:
                bench_note = small_font.render(
                    f"Score {HIGH_SCORE_BENCHMARK}+ PTS to qualify for the Hall of Fame",
                    True,
                    (170, 180, 205),
                )
                screen.blit(bench_note, bench_note.get_rect(center=(sx(cx), sy(174))))

            draw_leaderboard(screen, cx, 214, leaderboard, highlight_entry=last_saved_entry)

            restart_text = hud_font.render("Press R to Restart", True, (235, 235, 235))
            nav_text = small_font.render(
                f"M: Main Menu   •   F11: {mode_label}   •   Q: Quit",
                True,
                (180, 190, 210),
            )
            screen.blit(restart_text, restart_text.get_rect(center=(sx(cx), sy(446))))
            screen.blit(nav_text, nav_text.get_rect(center=(sx(cx), sy(488))))

    # Brief volume toast whenever volume changes (hidden during Pause/Name Entry)
    if volume_popup_timer > 0 and game_state not in ("PAUSED", "ENTER_NAME"):
        draw_volume_popup(screen, cx)

    pygame.display.flip()
    clock.tick(60)

pygame.quit()