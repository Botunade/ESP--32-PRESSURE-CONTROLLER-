from machine import Pin
import time

class WiFiStatusLED:
    """
    WiFi Status LED Controller for ESP32 (D2 Pin).

    States:
    1. WiFi Disabled: OFF
    2. WiFi Enabled but Not Connected: Blink (2Hz: 250ms ON / 250ms OFF)
    3. WiFi Connected: ON
    4. HTTP Data Activity (/data): Brief toggle (50ms OFF then ON)
    """
    def __init__(self, pin_num=2):
        self.led = Pin(pin_num, Pin.OUT)
        self.led.off()

        self.last_tick = time.ticks_ms()
        self.blink_state = False

        self.pulse_active = False
        self.pulse_start = 0
        self.pulse_duration = 50 # ms

    def trigger_pulse(self):
        """Triggers a brief pulse (OFF-then-ON) to indicate data activity."""
        self.pulse_active = True
        self.pulse_start = time.ticks_ms()
        self.led.off() # Start pulse by turning OFF

    def update(self, wlan):
        """
        Updates the LED state based on WiFi status and activity pulses.
        Non-blocking, uses ticks_ms().
        """
        now = time.ticks_ms()

        # 1. Handle Activity Pulse (Highest Priority)
        if self.pulse_active:
            if time.ticks_diff(now, self.pulse_start) >= self.pulse_duration:
                self.pulse_active = False
                # Pulse finished, will fall through to normal state handling
            else:
                return # Stay OFF during pulse

        # 2. Normal State Handling
        if not wlan or not wlan.active():
            self.led.off()
        elif not wlan.isconnected():
            # Blink at 2Hz (500ms period)
            if time.ticks_diff(now, self.last_tick) >= 250:
                self.blink_state = not self.blink_state
                self.led.value(1 if self.blink_state else 0)
                self.last_tick = now
        else:
            # Connected: Steady ON
            self.led.on()
