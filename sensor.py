from machine import ADC, Pin
import time

class PressureSensor:
    """
    Pressure Sensor Driver for 0-5000 PSI sensor.
    Output: 1V - 5V (scaled to 0 - 3.3V for ESP32 ADC)
    Features: Oversampling, Moving Average, Exponential Smoothing.
    """
    def __init__(self, pin_num, oversample_count=16, alpha=0.2, window_size=10):
        self.adc = ADC(Pin(pin_num))
        self.adc.atten(ADC.ATTN_11DB)  # 0 - 3.3V range
        self.adc.width(ADC.WIDTH_12BIT) # 0 - 4095

        self.oversample_count = oversample_count
        self.alpha = alpha  # Smoothing factor for Exponential Smoothing
        self.window_size = window_size
        self.history = []

        self.ema_value = None
        self.current_psi = 0.0
        self.current_voltage = 0.0

    def read_raw(self):
        """Reads ADC with oversampling."""
        total = 0
        for _ in range(self.oversample_count):
            total += self.adc.read()
        return total / self.oversample_count

    def update(self):
        """
        Updates the sensor reading through the filtering pipeline.
        Pipeline: Raw -> Moving Average -> Exponential Smoothing -> Conversion
        """
        raw_val = self.read_raw()

        # Moving Average Filter
        self.history.append(raw_val)
        if len(self.history) > self.window_size:
            self.history.pop(0)
        avg_val = sum(self.history) / len(self.history)

        # Exponential Smoothing (EMA)
        if self.ema_value is None:
            self.ema_value = avg_val
        else:
            self.ema_value = (self.alpha * avg_val) + ((1 - self.alpha) * self.ema_value)

        # Convert ADC (0-4095) to Voltage at Pin (0-3.3V)
        # Then scale back to Sensor Voltage (0-5V)
        # Formula: sensor_v = (adc / 4095) * 3.3 * (5.0 / 3.3) = (adc / 4095) * 5.0
        self.current_voltage = (self.ema_value / 4095.0) * 5.0

        # Convert Voltage to PSI
        # 1V = 0 PSI, 5V = 5000 PSI
        psi = (self.current_voltage - 1.0) * (5000.0 / (5.0 - 1.0))

        # Safety Clamping: PSI >= 0
        self.current_psi = max(0.0, psi)

        return self.current_psi

    def get_pressure(self):
        return self.current_psi

    def get_voltage(self):
        return self.current_voltage
