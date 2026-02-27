import time

class PIDController:
    """
    PID Controller with Anti-Windup, Derivative Filtering, and Static Detection.
    """
    def __init__(self, kp, ki, kd, sample_time_ms=100, out_min=0, out_max=100, d_alpha=0.2):
        self.kp = kp
        self.ki = ki
        self.kd = kd
        self.sample_time = sample_time_ms
        self.out_min = out_min
        self.out_max = out_max
        self.d_alpha = d_alpha # Derivative filter smoothing factor

        self.integral = 0.0
        self.last_error = 0.0
        self.last_time = time.ticks_ms()
        self.last_d_term = 0.0

        self.output = 0.0
        self.is_static = False
        self._static_counter = 0

    def compute(self, setpoint, measurement):
        now = time.ticks_ms()
        time_change = time.ticks_diff(now, self.last_time)

        if time_change >= self.sample_time:
            error = setpoint - measurement

            # Proportional term
            p_term = self.kp * error

            # Integral term with Anti-Windup (clamping)
            self.integral += self.ki * error * (time_change / 1000.0)
            self.integral = max(self.out_min, min(self.out_max, self.integral))

            # Derivative term with Low-Pass Filter
            d_raw = (error - self.last_error) / (time_change / 1000.0)
            d_term = (self.d_alpha * self.kd * d_raw) + ((1 - self.d_alpha) * self.last_d_term)

            # Total Output
            output = p_term + self.integral + d_term

            # Clamp Output
            self.output = max(self.out_min, min(self.out_max, output))

            # Static Output Detection
            # If output is pinned at limits for too long, flag as static
            if self.output == self.out_min or self.output == self.out_max:
                self._static_counter += 1
            else:
                self._static_counter = 0

            self.is_static = (self._static_counter > 50) # Approx 5 seconds if sample_time=100ms

            # Save state for next iteration
            self.last_error = error
            self.last_time = now
            self.last_d_term = d_term

            return self.output

        return self.output

    def update_params(self, kp, ki, kd):
        self.kp = kp
        self.ki = ki
        self.kd = kd

    def reset(self):
        self.integral = 0.0
        self.last_error = 0.0
        self.last_d_term = 0.0
        self._static_counter = 0
        self.is_static = False
        self.last_time = time.ticks_ms()
