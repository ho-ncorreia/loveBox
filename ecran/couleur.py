import pygame
import os
import time

# Configuration de l'écran
os.environ["SDL_FBDEV"] = "/dev/fb1"

pygame.init()

# Résolution
WIDTH = 480
HEIGHT = 320

screen = pygame.display.set_mode((WIDTH, HEIGHT))

# Charger l'image
image = pygame.image.load("image.png")

# Adapter l'image à l'écran
image = pygame.transform.scale(
    image,
    (WIDTH, HEIGHT)
)

# Afficher
screen.blit(image, (0, 0))
pygame.display.flip()

print("Image affichée !")

# Maintenir l'affichage
try:
    while True:
        time.sleep(1)
except KeyboardInterrupt:
    pygame.quit()