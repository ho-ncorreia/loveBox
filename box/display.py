"""Affichage de la LoveBox (pygame) : écran d'accueil et rendu des messages.

En mode headless (tests), définir display.headless=true pour utiliser le
driver SDL "dummy" ; le rendu est alors sauvegardé dans data/last_screen.png.
"""
import logging
import os
from datetime import datetime
from pathlib import Path

log = logging.getLogger("lovebox.display")

BG = (28, 12, 22)
PINK = (233, 69, 124)
PINK_SOFT = (244, 143, 177)
WHITE = (250, 244, 247)
GREY = (150, 135, 145)
GREEN = (76, 185, 99)
RED = (205, 70, 70)


def draw_heart(surface, cx, cy, size, color):
    import pygame
    r = max(2, size // 4)
    pygame.draw.circle(surface, color, (cx - r, cy - r), r)
    pygame.draw.circle(surface, color, (cx + r, cy - r), r)
    pygame.draw.polygon(surface, color, [
        (cx - 2 * r, cy - r),
        (cx + 2 * r, cy - r),
        (cx, cy + int(1.8 * r)),
    ])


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
        draw_heart(self.screen, self.w // 2, int(self.h * 0.38),
                   int(self.h * 0.45), PINK)
        title = self.font_big.render("LoveBox", True, WHITE)
        self.screen.blit(title, title.get_rect(center=(self.w // 2, int(self.h * 0.68))))
        clock = self.font_small.render(datetime.now().strftime("%H:%M"), True, GREY)
        self.screen.blit(clock, clock.get_rect(center=(self.w // 2, int(self.h * 0.78))))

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
