import sys
import time
from PIL import Image

sys.path.insert(
    0,
    "/home/nicolas/loveBox/e-Paper/RaspberryPi_JetsonNano/python/lib"
)

from waveshare_epd import epd2in7

# Initialisation
epd = epd2in7.EPD()
epd.init()

# Dimensions
width = epd.width
height = epd.height

print(f"Résolution : {width} x {height}")

# Charger l'image
image = Image.open("image.png")

# Conversion noir et blanc
image = image.convert("1")

# Adapter à l'écran
image = image.resize((width, height))

# Affichage
epd.display(epd.getbuffer(image))

print("Image affichée !")

# Mise en veille de l'écran
time.sleep(2)
epd.sleep()