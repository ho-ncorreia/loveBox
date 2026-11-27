cd ~/loveBox/box
.venv/bin/python -c "
from gpiozero import Button
from time import sleep
reed = Button(22, pull_up=True)
while True:
    print('actif (niveau bas)' if reed.is_pressed else 'inactif (niveau haut)', end='\r')
    sleep(0.2)
"