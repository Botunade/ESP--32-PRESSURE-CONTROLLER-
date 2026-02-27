from machine import ADC, Pin
import time

class PrecisionPressureSensor:
    """
    Optimized Pressure Sensor Driver for 0.4V - 0.8V Input (0 - 2 bar).
    Designed for ESP32 12-bit ADC with ADC_0DB attenuation for max precision.
    """

    # Constants for scaling (Math based on 0dB attenuation approx 1.1V FS)
    # Note: ESP32 ADC is non-linear at extremes; 0dB is linear-ish 0.1V - 0.95V.
    # We use a theoretical 1100mV FS for 4095 LSBs.
    V_REF = 1.1  # Volts
    ADC_MAX = 4095

    def __init__(self, pin_num, oversample_count=16, alpha=0.2):
        self.adc = ADC(Pin(pin_num))
        # Use 0dB for 0-1.1V range to maximize resolution for 0.4V-0.8V signal
        self.adc.atten(ADC.ATTN_0DB)
        self.adc.width(ADC.WIDTH_12BIT)

        self.oversample_count = oversample_count
        self.alpha = alpha  # Smoothing factor (0.0 - 1.0)

        self.ema_raw = None
        self.current_bar = 0.0
        self.current_voltage = 0.0
        self.last_update = time.ticks_ms()

    def update(self):
        """
        Non-blocking update. Returns current pressure in bar.
        Call this frequently in the main loop.
        """
        # 1. High-speed oversampling
        raw_sum = 0
        for _ in range(self.oversample_count):
            raw_sum += self.adc.read()
        raw_avg = raw_sum / self.oversample_count

        # 2. Exponential Smoothing (EMA)
        if self.ema_raw is None:
            self.ema_raw = raw_avg
        else:
            self.ema_raw = (self.alpha * raw_avg) + ((1.0 - self.alpha) * self.ema_raw)

        # 3. Conversion to Voltage
        # Volts = (ADC / 4095) * 1.1V
        self.current_voltage = (self.ema_raw / self.ADC_MAX) * self.V_REF

        # 4. Conversion to Pressure (bar)
        # Window: 0.400V = 0 bar, 0.800V = 2 bar
        # Span: 0.400V = 2 bar -> 5 bar/Volt
        pressure = (self.current_voltage - 0.400) * (2.0 / 0.400)

        # 5. Safety Clamping
        if pressure < 0:
            self.current_bar = 0.0
        elif pressure > 2.0:
            self.current_bar = 2.0
        else:
            self.current_bar = pressure

        self.last_update = time.ticks_ms()
        return self.current_bar

    def get_pressure(self):
        return self.current_bar

    def get_voltage(self):
        return self.current_voltage

    @property
    def resolution_bar(self):
        """Returns the theoretical bar per LSB resolution."""
        # bar_per_lsb = (V_REF / ADC_MAX) * (bar_span / V_span)
        return (self.V_REF / self.ADC_MAX) * (2.0 / 0.400)
