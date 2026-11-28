from waveshare_epd import epd2in7
from PIL import Image, ImageDraw

epd = epd2in7.EPD()
epd.init()

image = Image.new('1', (epd.height, epd.width), 255)
draw = ImageDraw.Draw(image)

draw.text((20, 20), "LOVEBOX TEST", fill=0)

epd.display(epd.getbuffer(image))
epd.sleep()