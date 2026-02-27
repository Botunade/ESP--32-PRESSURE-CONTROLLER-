from machine import ADC, Pin
import time

class PressureSensor:
    """
    Pressure Sensor Driver for 0-12 bar sensor.
    Output: 0.4V - 2.6V (Signal is within 0.4V - 0.8V window)
    Configured for ADC_0DB (0-1.1V range) to maximize resolution.
    Features: Oversampling, Moving Average, Exponential Smoothing.
    """
    def __init__(self, pin_num, oversample_count=16, alpha=0.2, window_size=10):
        self.adc = ADC(Pin(pin_num))
        # Use 0dB attenuation for 0-1.1V range to optimize for 0.4-0.8V window
        self.adc.atten(ADC.ATTN_0DB)
        self.adc.width(ADC.WIDTH_12BIT) # 0 - 4095

        self.oversample_count = oversample_count
        self.alpha = alpha  # Smoothing factor for Exponential Smoothing
        self.window_size = window_size
        self.history = []

        self.ema_value = None
        self.current_bar = 0.0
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

        # Convert ADC (0-4095) to Voltage at Pin.
        # At 0dB attenuation, Full Scale is approx 1.1V.
        self.current_voltage = (self.ema_value / 4095.0) * 1.1

        # Convert Voltage to Bar
        # Sensor Specs: 0.4V = 0 bar, 2.6V = 12 bar
        # bar = (voltage - 0.4) * (12 bar / (2.6V - 0.4V))
        # bar = (voltage - 0.4) * (12 / 2.2)
        bar = (self.current_voltage - 0.4) * (12.0 / 2.2)

        # Safety Clamping: Bar >= 0
        self.current_bar = max(0.0, bar)

        return self.current_bar

    def get_pressure(self):
        return self.current_bar

    def get_voltage(self):
        return self.current_voltage
