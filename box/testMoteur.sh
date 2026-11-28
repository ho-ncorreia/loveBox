.venv/bin/python -c "
from gpiozero import Motor
from time import sleep
m = Motor(forward=17, backward=27)
print('moteur ON 3 s...'); m.forward(0.3); sleep(3)
m.stop(); print('stop')
"
