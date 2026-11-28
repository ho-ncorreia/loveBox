"""Affichage de la LoveBox (pygame) : écran d'accueil et rendu des messages.

En mode headless (tests), définir display.headless=true pour utiliser le
driver SDL "dummy" ; le rendu est alors sauvegardé dans data/last_screen.png.
"""
import logging
import math
import os
from datetime import datetime, timezone
from pathlib import Path

log = logging.getLogger("lovebox.display")

BG = (28, 12, 22)
PINK = (233, 69, 124)
PINK_SOFT = (244, 143, 177)
WHITE = (250, 244, 247)
GREY = (150, 135, 145)
GREEN = (76, 185, 99)
RED = (205, 70, 70)
SUN = (250, 200, 70)
CLOUD = (190, 190, 205)
RAIN = (110, 170, 235)
SEA_DAY = (38, 70, 102)
LAND_DAY = (82, 130, 92)


def draw_heart(surface, cx, cy, size, color):
    """Joli cœur lissé (courbe paramétrique classique) avec un léger reflet."""
    import pygame
    scale = size / 32.0  # la courbe s'étend sur ~32 unités de large
    points = []
    steps = 80
    for i in range(steps):
        t = 2 * math.pi * i / steps
        x = 16 * math.sin(t) ** 3
        y = (13 * math.cos(t) - 5 * math.cos(2 * t)
             - 2 * math.cos(3 * t) - math.cos(4 * t))
        points.append((cx + x * scale, cy - (y + 2.5) * scale))
    pygame.draw.polygon(surface, color, points)
    pygame.draw.aalines(surface, color, True, points)
    # Reflet brillant sur le lobe supérieur gauche
    hl_w, hl_h = max(3, int(size * 0.18)), max(2, int(size * 0.12))
    highlight = pygame.Surface((hl_w * 2, hl_h * 2), pygame.SRCALPHA)
    light = tuple(min(255, c + 90) for c in color)
    pygame.draw.ellipse(highlight, (*light, 170), (0, 0, hl_w * 2, hl_h * 2))
    surface.blit(highlight,
                 (int(cx - size * 0.32), int(cy - size * 0.34)))


def draw_weather_icon(surface, cx, cy, size, kind):
    """Petite icône météo dessinée en vectoriel (soleil, nuage, pluie...)."""
    import pygame
    s = size

    def sun(x, y, r):
        pygame.draw.circle(surface, SUN, (int(x), int(y)), int(r))
        for i in range(8):
            a = math.pi * i / 4
            x1 = x + math.cos(a) * r * 1.3
            y1 = y + math.sin(a) * r * 1.3
            x2 = x + math.cos(a) * r * 1.8
            y2 = y + math.sin(a) * r * 1.8
            pygame.draw.line(surface, SUN, (x1, y1), (x2, y2), 2)

    def cloud(x, y, sc, color=CLOUD):
        pygame.draw.circle(surface, color, (int(x - sc * 0.25), int(y)), int(sc * 0.20))
        pygame.draw.circle(surface, color, (int(x), int(y - sc * 0.12)), int(sc * 0.26))
        pygame.draw.circle(surface, color, (int(x + sc * 0.25), int(y)), int(sc * 0.18))
        pygame.draw.rect(surface, color,
                         (int(x - sc * 0.25), int(y - sc * 0.02),
                          int(sc * 0.5), int(sc * 0.2)))

    if kind == "sun":
        sun(cx, cy, s * 0.28)
    elif kind == "partly":
        sun(cx - s * 0.18, cy - s * 0.15, s * 0.2)
        cloud(cx + s * 0.08, cy + s * 0.1, s)
    elif kind == "cloud":
        cloud(cx, cy, s)
    elif kind == "rain":
        cloud(cx, cy - s * 0.12, s)
        for dx in (-0.2, 0, 0.2):
            x = cx + dx * s
            pygame.draw.line(surface, RAIN, (x, cy + s * 0.18),
                             (x - s * 0.08, cy + s * 0.38), 2)
    elif kind == "snow":
        cloud(cx, cy - s * 0.12, s)
        for dx in (-0.2, 0, 0.2):
            pygame.draw.circle(surface, WHITE,
                               (int(cx + dx * s), int(cy + s * 0.3)), max(2, int(s * 0.05)))
    elif kind == "storm":
        cloud(cx, cy - s * 0.15, s)
        pygame.draw.polygon(surface, SUN, [
            (cx + s * 0.05, cy + s * 0.02), (cx - s * 0.12, cy + s * 0.22),
            (cx - s * 0.01, cy + s * 0.22), (cx - s * 0.1, cy + s * 0.45),
            (cx + s * 0.14, cy + s * 0.18), (cx + s * 0.02, cy + s * 0.18),
            (cx + s * 0.14, cy + s * 0.02),
        ])
    elif kind == "fog":
        for dy in (-0.15, 0, 0.15):
            pygame.draw.line(surface, CLOUD, (cx - s * 0.35, cy + dy * s),
                             (cx + s * 0.35, cy + dy * s), 3)


def sanitize_text(text, font):
    """Supprime les caractères sans glyphe dans la police (emojis -> carrés).

    La police par défaut couvre le latin étendu ; on écarte emojis et
    symboles (>= U+2500) ainsi que les glyphes signalés manquants.
    """
    out = []
    for ch in text:
        if ch == "\n":
            out.append(ch)
            continue
        if ord(ch) >= 0x2500:
            continue
        try:
            metrics = font.metrics(ch)
        except Exception:
            continue
        if metrics and metrics[0] is not None:
            out.append(ch)
    # Nettoie les doubles espaces laissés par les emojis retirés
    return "\n".join(" ".join(line.split()) for line in "".join(out).split("\n"))


def wrap_text(text, font, max_width):
    lines = []
    for para in text.splitlines() or [""]:
        current = ""
        for word in para.split(" "):
            candidate = (current + " " + word).strip()
            if font.size(candidate)[0] <= max_width:
                current = candidate
            else:
                if current:
                    lines.append(current)
                current = word
        lines.append(current)
    return lines


class WorldMap:
    """Carte du monde équirectangulaire avec zone jour/nuit en temps réel.

    Le terminateur est calculé par astronomie simple : déclinaison solaire
    + angle horaire. Le soleil est dessiné au point subsolaire.
    """

    def __init__(self, pygame_mod, asset_path: Path, width: int,
                 home_lat=43.2965, home_lon=5.3698):
        self.pygame = pygame_mod
        self.w = int(width)
        self.h = self.w // 2
        self.home = (home_lat, home_lon)
        self.base = None
        try:
            mask = pygame_mod.image.load(str(asset_path)).convert()
            px = pygame_mod.PixelArray(mask)
            px.replace((255, 255, 255), LAND_DAY)
            px.replace((0, 0, 0), SEA_DAY)
            del px
            self.base = pygame_mod.transform.smoothscale(mask, (self.w, self.h))
        except Exception:
            log.exception("Fond de carte %s introuvable", asset_path)

    @staticmethod
    def _sun_position(now_utc):
        """(déclinaison, longitude subsolaire) en degrés."""
        day = now_utc.timetuple().tm_yday
        frac = now_utc.hour + now_utc.minute / 60 + now_utc.second / 3600
        decl = -23.44 * math.cos(math.radians(360.0 / 365.0 * (day + 10)))
        sun_lon = (12.0 - frac) * 15.0  # longitude où il est midi solaire
        return decl, ((sun_lon + 180) % 360) - 180

    def _to_xy(self, lat, lon):
        return (int((lon + 180) / 360 * self.w),
                int((90 - lat) / 180 * self.h))

    def render(self, surface, x0, y0):
        if self.base is None:
            return
        pygame = self.pygame
        surface.blit(self.base, (x0, y0))

        now = datetime.now(timezone.utc)
        decl, sun_lon = self._sun_position(now)
        a = math.sin(math.radians(decl))

        night = pygame.Surface((self.w, self.h), pygame.SRCALPHA)
        shade = (8, 10, 40, 150)
        for px in range(self.w):
            lon = -180 + 360 * (px + 0.5) / self.w
            hour_angle = math.radians(lon - sun_lon)
            b = math.cos(math.radians(decl)) * math.cos(hour_angle)
            if abs(a) < 1e-6:
                if b < 0:
                    pygame.draw.line(night, shade, (px, 0), (px, self.h))
                continue
            lat_t = math.degrees(math.atan(-b / a))
            y_t = int((90 - lat_t) / 180 * self.h)
            if a > 0:   # pôle Nord au soleil -> nuit au sud du terminateur
                pygame.draw.line(night, shade, (px, min(y_t, self.h)), (px, self.h))
            else:       # nuit au nord du terminateur
                pygame.draw.line(night, shade, (px, 0), (px, max(y_t, 0)))
        surface.blit(night, (x0, y0))

        # Soleil au point subsolaire
        sx, sy = self._to_xy(decl, sun_lon)
        sun_r = max(4, self.w // 70)
        pygame.draw.circle(surface, SUN, (x0 + sx, y0 + sy), sun_r)
        for i in range(8):
            ang = math.pi * i / 4
            pygame.draw.line(
                surface, SUN,
                (x0 + sx + math.cos(ang) * sun_r * 1.4,
                 y0 + sy + math.sin(ang) * sun_r * 1.4),
                (x0 + sx + math.cos(ang) * sun_r * 2.0,
                 y0 + sy + math.sin(ang) * sun_r * 2.0), 2)

        # Petit cœur sur la maison (Marseille)
        hx, hy = self._to_xy(*self.home)
        draw_heart(surface, x0 + hx, y0 + hy, max(8, self.w // 34), PINK)

        pygame.draw.rect(surface, (70, 55, 70),
                         (x0 - 1, y0 - 1, self.w + 2, self.h + 2), 1)


class Display:
    def __init__(self, cfg: dict, sim: bool, data_dir: Path):
        self.sim = sim
        self.data_dir = Path(data_dir)
        self.headless = cfg.get("headless", False)
        if self.headless:
            os.environ["SDL_VIDEODRIVER"] = "dummy"

        import pygame  # importé ici pour que headless soit pris en compte
        self.pygame = pygame
        pygame.init()

        size = (int(cfg.get("width", 800)), int(cfg.get("height", 480)))
        flags = pygame.FULLSCREEN if cfg.get("fullscreen", False) and not sim else 0
        self.screen = pygame.display.set_mode(size, flags)
        pygame.display.set_caption("LoveBox")
        if not sim:
            pygame.mouse.set_visible(False)

        self.w, self.h = self.screen.get_size()
        self.font_big = pygame.font.Font(None, max(40, self.h // 8))
        self.font_msg = pygame.font.Font(None, max(32, self.h // 10))
        self.font_small = pygame.font.Font(None, max(20, self.h // 20))

        self.worldmap = WorldMap(
            pygame, Path(__file__).resolve().parent / "assets" / "worldmap.png",
            width=int(self.w * 0.44))

    # ------------------------------------------------------------------ events
    def poll_events(self):
        """Retourne une liste d'actions : 'quit' | 'toggle_lid'."""
        pygame = self.pygame
        actions = []
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                actions.append("quit")
            elif event.type == pygame.KEYDOWN:
                if event.key == pygame.K_ESCAPE:
                    actions.append("quit")
                elif event.key == pygame.K_o and self.sim:
                    actions.append("toggle_lid")
        return actions

    # ------------------------------------------------------------------ render
    def render(self, view, status, image_path=None):
        kind, msg = view
        self.screen.fill(BG)
        if kind == "message" and msg:
            self._render_message(msg, image_path)
        else:
            self._render_idle(status)
        self._render_statusbar(status)
        self.pygame.display.flip()
        if self.sim:
            try:
                self.pygame.image.save(self.screen,
                                       str(self.data_dir / "last_screen.png"))
            except Exception:
                pass

    def _render_idle(self, status):
        # --- Colonne gauche : cœur, titre, horloge
        left_cx = int(self.w * 0.26)
        draw_heart(self.screen, left_cx, int(self.h * 0.30),
                   int(self.h * 0.36), PINK)
        title = self.font_big.render("LoveBox", True, WHITE)
        self.screen.blit(title, title.get_rect(center=(left_cx, int(self.h * 0.56))))
        dday = self.font_msg.render(status.get("dday", ""), True, PINK_SOFT)
        self.screen.blit(dday, dday.get_rect(center=(left_cx, int(self.h * 0.70))))
        clock = self.font_msg.render(status.get("clock", ""), True, PINK_SOFT)
        self.screen.blit(clock, clock.get_rect(center=(left_cx, int(self.h * 0.84))))

        # --- Colonne droite : carte du monde jour/nuit
        map_x = int(self.w * 0.52)
        map_y = int(self.h * 0.09)
        self.worldmap.render(self.screen, map_x, map_y)
        map_cx = map_x + self.worldmap.w // 2
        y = map_y + self.worldmap.h + int(self.h * 0.07)

        # --- Météo + éphéméride sous la carte
        weather = status.get("weather")
        if weather:
            text = f"{weather['city']}   {weather['temp']}°C   {weather['label']}"
            line = self.font_small.render(text, True, WHITE)
            icon_size = int(self.h * 0.08)
            total_w = icon_size + 12 + line.get_width()
            x0 = map_cx - total_w // 2
            draw_weather_icon(self.screen, x0 + icon_size // 2, y,
                              icon_size, weather["kind"])
            self.screen.blit(line, (x0 + icon_size + 12,
                                    y - line.get_height() // 2))
            y += int(self.h * 0.085)

            if weather.get("sunrise") and weather.get("sunset"):
                eph = (f"Lever {weather['sunrise']}   -   "
                       f"Coucher {weather['sunset']}")
                line = self.font_small.render(eph, True, GREY)
                self.screen.blit(line, line.get_rect(center=(map_cx, y)))
                y += int(self.h * 0.07)
            if weather.get("daylight"):
                line = self.font_small.render(
                    f"Durée du jour : {weather['daylight']}", True, GREY)
                self.screen.blit(line, line.get_rect(center=(map_cx, y)))

    def _render_message(self, msg, image_path):
        pygame = self.pygame
        margin = self.w // 20
        footer_h = int(self.h * 0.12)

        if msg.get("type") == "image" and image_path:
            caption = msg.get("text", "")
            caption_h = self.font_small.get_linesize() + 10 if caption else 0
            try:
                img = pygame.image.load(str(image_path))
                area_w = self.w - 2 * margin
                area_h = self.h - footer_h - caption_h - margin
                scale = min(area_w / img.get_width(), area_h / img.get_height())
                img = pygame.transform.smoothscale(
                    img, (int(img.get_width() * scale), int(img.get_height() * scale)))
                rect = img.get_rect(
                    center=(self.w // 2, (self.h - footer_h - caption_h) // 2))
                self.screen.blit(img, rect)
            except Exception:
                log.exception("Impossible d'afficher l'image")
            if caption:
                caption = sanitize_text(caption, self.font_small)
                line = self.font_small.render(caption[:80], True, PINK_SOFT)
                self.screen.blit(line, line.get_rect(
                    center=(self.w // 2, self.h - footer_h - caption_h // 2)))
        else:
            draw_heart(self.screen, self.w // 2, int(self.h * 0.14),
                       int(self.h * 0.14), PINK)
            lines = wrap_text(sanitize_text(msg.get("text", ""), self.font_msg),
                              self.font_msg, self.w - 2 * margin)[:8]
            line_h = self.font_msg.get_linesize()
            total = len(lines) * line_h
            y = max(int(self.h * 0.26),
                    (self.h - footer_h - total) // 2 + int(self.h * 0.08))
            for line in lines:
                surf = self.font_msg.render(line, True, WHITE)
                self.screen.blit(surf, surf.get_rect(center=(self.w // 2, y)))
                y += line_h

        sender = msg.get("sender") or "?"
        when = msg.get("received_at", "")[:16].replace("T", " ")
        footer_text = sanitize_text(f"De {sender}  -  {when}", self.font_small)
        footer = self.font_small.render(footer_text, True, GREY)
        self.screen.blit(footer, footer.get_rect(
            center=(self.w // 2, self.h - footer_h // 2)))

    def _render_statusbar(self, status):
        pygame = self.pygame
        color = GREEN if status.get("online") else RED
        pygame.draw.circle(self.screen, color, (self.w - 18, 18), 7)
        if status.get("unread"):
            draw_heart(self.screen, 22, 18, 22, PINK)
            badge = self.font_small.render(str(status["unread"]), True, PINK)
            self.screen.blit(badge, (40, 8))
        if status.get("spinning"):
            spin = self.font_small.render("moteur en marche", True, PINK_SOFT)
            self.screen.blit(spin, (12, self.h - spin.get_height() - 8))

    def quit(self):
        self.pygame.quit()
