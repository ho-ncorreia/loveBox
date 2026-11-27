"""Abstraction matérielle : moteur (DRV8833/L298N) et capteur reed du couvercle.

En mode simulation (ou sans GPIO disponible) :
- le moteur est simplement journalisé ;
- l'état du couvercle est lu/écrit dans data/sim_lid.txt ("open"/"closed"),
  modifiable aussi avec la touche 'o' de la fenêtre pygame.
"""
import logging
from pathlib import Path

log = logging.getLogger("lovebox.hw")

try:
    from gpiozero import Motor as _GpioMotor, Button as _GpioButton
    HAS_GPIO = True
except Exception:  # pas sur un Raspberry Pi
    HAS_GPIO = False


class Motor:
    def __init__(self, cfg: dict, sim: bool):
        self.speed = float(cfg.get("speed", 0.6))
        self.running = False
        self._motor = None
        if not sim and HAS_GPIO:
            self._motor = _GpioMotor(
                forward=cfg.get("pin_forward", 17),
                backward=cfg.get("pin_backward", 27),
            )
        else:
            log.info("Moteur en mode simulation")

    def set(self, on: bool):
        if on == self.running:
            return
        self.running = on
        if self._motor:
            if on:
                self._motor.forward(self.speed)
            else:
                self._motor.stop()
        log.info("Moteur %s", "ON  <3 spin" if on else "OFF")

    def stop(self):
        self.set(False)


class LidSensor:
    """Couvercle : reed fermé (aimant présent) = boîte fermée."""

    def __init__(self, cfg: dict, sim: bool, data_dir: Path):
        self.invert = not cfg.get("closed_when_active", True)
        self._button = None
        self._sim_file = None
        if not sim and HAS_GPIO:
            self._button = _GpioButton(cfg.get("pin", 22), pull_up=True)
        else:
            self._sim_file = Path(data_dir) / "sim_lid.txt"
            self._sim_file.parent.mkdir(parents=True, exist_ok=True)
            if not self._sim_file.exists():
                self._sim_file.write_text("closed", encoding="utf-8")
            log.info("Couvercle en mode simulation (fichier %s, touche 'o')",
                     self._sim_file)

    def is_open(self) -> bool:
        if self._button is not None:
            active = self._button.is_pressed
            closed = active if not self.invert else not active
            return not closed
        try:
            return self._sim_file.read_text(encoding="utf-8").strip() == "open"
        except OSError:
            return False

    def sim_toggle(self):
        if self._sim_file is None:
            return
        new = "closed" if self.is_open() else "open"
        self._sim_file.write_text(new, encoding="utf-8")
        log.info("SIM couvercle -> %s", new)
