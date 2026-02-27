import uasyncio as asyncio
from machine import Pin, I2C, PWM
import time

from sensor import PressureSensor
from pid import PIDController
from menu import I2cLcd, Keypad, MenuSystem
from webserver import PressureWebServer
from wifi_led import WiFiStatusLED

# --- Configuration & State ---
# SystemSettings: Holds configuration
settings = {
    'kp': 2.0,
    'ki': 0.5,
    'kd': 0.1,
    'setpoint': 1.5,      # Bar
    'minVoltage': 1.0,    # V (Sensor floor)
    'maxVoltage': 5.0,    # V (Sensor ceiling)
    'tankVolume': 8.0     # Liters (Clamped to max 8)
}

# SystemState: Holds runtime data
state = {
    'pressure': 0.0,
    'controlVoltage': 0.0,
    'isStatic': False,
    'systemActive': False,
    'pressurePercent': 0.0
}

# --- Hardware Setup ---
# I2C for LCD (Pins 22 SCL, 21 SDA)
i2c = I2C(0, scl=Pin(22), sda=Pin(21), freq=400000)
lcd = I2cLcd(i2c, 0x27)

# Keypad Pins
row_pins = [13, 12, 14, 27]
col_pins = [26, 25, 33, 32]
keypad = Keypad(row_pins, col_pins)

# Pressure Sensor (Pin 34)
sensor = PressureSensor(34)

# Control Output (PWM on Pin 18 to simulate DAC or drive actuator)
# Note: In production, this might drive an actual DAC or a motor driver.
# Here we use PWM at 1kHz.
output_pwm = PWM(Pin(18), freq=1000)

# PID Controller
# Output range 0-1023 (10-bit PWM)
pid = PIDController(settings['kp'], settings['ki'], settings['kd'],
                    sample_time_ms=100, out_min=0, out_max=1023)

# WiFi Status LED (Pin D2)
wifi_led = WiFiStatusLED(2)

# Web Server
server = PressureWebServer(settings, state)
server.activity_callback = wifi_led.trigger_pulse

# Menu System
menu = MenuSystem(lcd, keypad, settings, state)

# --- Tasks ---

async def control_loop():
    """
    Primary control task. Runs at fixed 100ms interval.
    Independent of web server and menu system.
    """
    while True:
        start_ticks = time.ticks_ms()

        # 1. Update Sensor
        state['pressure'] = sensor.update()
        # Scale percent to the 0-12 bar full range
        state['pressurePercent'] = (state['pressure'] / 12.0) * 100.0

        # 2. Run PID if active
        if state['systemActive']:
            # Synchronize PID gains with settings (in case updated via web/menu)
            pid.update_params(settings['kp'], settings['ki'], settings['kd'])

            # Compute output
            pwm_out = pid.compute(settings['setpoint'], state['pressure'])
            output_pwm.duty(int(pwm_out))

            # Map PWM back to Voltage for display (0-1023 -> 0-5V)
            state['controlVoltage'] = (pwm_out / 1023.0) * 5.0
            state['isStatic'] = pid.is_static
        else:
            output_pwm.duty(0)
            state['controlVoltage'] = 0.0
            pid.reset()

        # Maintain loop timing
        elapsed = time.ticks_diff(time.ticks_ms(), start_ticks)
        delay = max(1, 100 - elapsed)
        await asyncio.sleep_ms(delay)

async def menu_task():
    """Handles UI updates and keypad scanning."""
    while True:
        menu.update()
        await asyncio.sleep_ms(50)

async def wifi_led_task():
    """Updates the WiFi status LED."""
    while True:
        wifi_led.update(server.ap)
        await asyncio.sleep_ms(50)

async def main():
    print("Starting Pressure Control System...")

    # Setup Network
    server.setup_ap()

    # Start Tasks
    asyncio.create_task(control_loop())
    asyncio.create_task(menu_task())
    asyncio.create_task(wifi_led_task())

    # Start Web Server (This blocks the main coroutine)
    await server.start()

if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("System stopped.")
