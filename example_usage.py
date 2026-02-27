import uasyncio as asyncio
import time
from precision_sensor import PrecisionPressureSensor

# --- Example Integration ---

async def pressure_control_task():
    # Initialize on Pin 34
    # alpha=0.3 for faster response, 32x oversampling for high precision
    sensor = PrecisionPressureSensor(34, oversample_count=32, alpha=0.3)

    print("Resolution: {:.6f} bar/LSB".format(sensor.resolution_bar))

    while True:
        # Non-blocking update
        pressure = sensor.update()
        voltage = sensor.get_voltage()

        # Example: Log data
        # print(f"V: {voltage:.3f}V | P: {pressure:.3f} bar")

        # In a real system, you would pass 'pressure' to your PID compute() here
        # pid.compute(setpoint, pressure)

        # Control loop at 100Hz (10ms)
        await asyncio.sleep_ms(10)

def main():
    try:
        asyncio.run(pressure_control_task())
    except KeyboardInterrupt:
        print("Stopped")

if __name__ == "__main__":
    # main()
    pass
