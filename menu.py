from machine import Pin, I2C
import time

# --- Minimal I2C LCD Driver (PCF8574 for HD44780) ---
class I2cLcd:
    MASK_RS = 0x01
    MASK_RW = 0x02
    MASK_E  = 0x04
    SHIFT_BACKLIGHT = 3
    SHIFT_DATA = 4

    def __init__(self, i2c, addr):
        self.i2c = i2c
        self.addr = addr
        self.backlight = True
        self.buf = bytearray(1)

        time.sleep_ms(50)
        self._write_init(0x30)
        time.sleep_ms(5)
        self._write_init(0x30)
        time.sleep_ms(1)
        self._write_init(0x30)
        self._write_init(0x20)

        self.cmd(0x28) # 4-bit, 2-line, 5x8
        self.cmd(0x0C) # Display on, cursor off
        self.cmd(0x06) # Entry mode
        self.clear()

    def _write_init(self, data):
        self._write_nibble(data >> 4)

    def _write_nibble(self, nibble):
        byte = (nibble << self.SHIFT_DATA) | (int(self.backlight) << self.SHIFT_BACKLIGHT)
        self.i2c.writeto(self.addr, bytes([byte | self.MASK_E]))
        time.sleep_us(500)
        self.i2c.writeto(self.addr, bytes([byte]))
        time.sleep_us(100)

    def cmd(self, cmd):
        self._write_four_bits(cmd, 0)

    def data(self, data):
        self._write_four_bits(data, self.MASK_RS)

    def _write_four_bits(self, value, mode):
        high = (value & 0xF0) >> 4
        low = value & 0x0F
        self._write_nibble_with_mode(high, mode)
        self._write_nibble_with_mode(low, mode)

    def _write_nibble_with_mode(self, nibble, mode):
        byte = (nibble << self.SHIFT_DATA) | (int(self.backlight) << self.SHIFT_BACKLIGHT) | mode
        self.i2c.writeto(self.addr, bytes([byte | self.MASK_E]))
        time.sleep_us(500)
        self.i2c.writeto(self.addr, bytes([byte]))
        time.sleep_us(100)

    def clear(self):
        self.cmd(0x01)
        time.sleep_ms(2)

    def move_to(self, cursor_x, cursor_y):
        addr = cursor_x & 0x3F
        if cursor_y & 1: addr += 0x40
        if cursor_y & 2: addr += 20
        self.cmd(0x80 | addr)

    def putstr(self, string):
        for char in string:
            self.data(ord(char))

# --- Keypad Matrix Driver ---
class Keypad:
    def __init__(self, row_pins, col_pins):
        self.rows = [Pin(p, Pin.OUT) for p in row_pins]
        self.cols = [Pin(p, Pin.IN, Pin.PULL_UP) for p in col_pins]
        self.keys = [
            ['1', '2', '3', 'A'],
            ['4', '5', '6', 'B'],
            ['7', '8', '9', 'C'],
            ['*', '0', '#', 'D']
        ]
        self.last_key = None
        self.last_press_time = 0

    def scan(self):
        now = time.ticks_ms()
        if time.ticks_diff(now, self.last_press_time) < 200:
            return None

        for r in range(4):
            self.rows[r].value(0)
            for c in range(4):
                if self.cols[c].value() == 0:
                    time.sleep_ms(20) # Debounce
                    if self.cols[c].value() == 0:
                        self.rows[r].value(1)
                        self.last_press_time = now
                        return self.keys[r][c]
            self.rows[r].value(1)
        return None

# --- Menu System ---
class MenuSystem:
    HOME = 0
    VESSEL_SIZE = 1
    PID_PARAMS = 2
    SETPOINT_VOLTAGE = 3

    def __init__(self, lcd, keypad, settings, state):
        self.lcd = lcd
        self.keypad = keypad
        self.settings = settings
        self.state = state
        self.current_screen = self.HOME
        self.edit_index = 0
        self.last_update = 0
        self.refresh_needed = True

    def update(self):
        key = self.keypad.scan()
        if key:
            self._handle_key(key)
            self.refresh_needed = True

        now = time.ticks_ms()
        if self.refresh_needed or time.ticks_diff(now, self.last_update) > 1000:
            self._draw_screen()
            self.last_update = now
            self.refresh_needed = False

    def _handle_key(self, key):
        if key == 'A': # Cycle Screens
            self.current_screen = (self.current_screen + 1) % 4
            self.edit_index = 0
        elif key == 'B': # Back to Home
            self.current_screen = self.HOME
        elif key == 'C': # Next field in screen
            self._next_field()
        elif key == 'D': # Toggle system active (Safety)
            self.state['systemActive'] = not self.state['systemActive']
        elif '0' <= key <= '9':
            self._handle_numeric_input(int(key))
        elif key == '*': # Clear/Reset logic or Decr
             self._adjust_value(-1)
        elif key == '#': # Enter/Incr
             self._adjust_value(1)

    def _next_field(self):
        if self.current_screen == self.PID_PARAMS:
            self.edit_index = (self.edit_index + 1) % 3
        elif self.current_screen == self.SETPOINT_VOLTAGE:
            self.edit_index = (self.edit_index + 1) % 3

    def _adjust_value(self, dir):
        s = self.settings
        if self.current_screen == self.VESSEL_SIZE:
            # Enforce 0-8L clamping as per new requirements
            s['tankVolume'] = max(0.0, min(8.0, s['tankVolume'] + dir * 0.5))
        elif self.current_screen == self.PID_PARAMS:
            keys = ['kp', 'ki', 'kd']
            k = keys[self.edit_index]
            s[k] = max(0.0, min(100.0, s[k] + dir * 0.1))
        elif self.current_screen == self.SETPOINT_VOLTAGE:
            if self.edit_index == 0:
                # Setpoint adjustment for Bar (0.05 bar steps)
                s['setpoint'] = max(0.0, min(12.0, s['setpoint'] + dir * 0.05))
            elif self.edit_index == 1:
                s['minVoltage'] = max(0.0, min(s['maxVoltage'] - 0.1, s['minVoltage'] + dir * 0.1))
            elif self.edit_index == 2:
                s['maxVoltage'] = max(s['minVoltage'] + 0.1, min(5.0, s['maxVoltage'] + dir * 0.1))

    def _handle_numeric_input(self, val):
        # Multi-digit input is complex on a small LCD;
        # using * and # for fine adjustment is preferred.
        # This can be expanded to full numeric entry if needed.
        pass

    def _draw_screen(self):
        self.lcd.clear()
        if self.current_screen == self.HOME:
            self.lcd.move_to(0, 0)
            self.lcd.putstr("P: {:.2f} Bar".format(self.state['pressure']))
            self.lcd.move_to(0, 1)
            self.lcd.putstr("Out: {:.1f}V".format(self.state['controlVoltage']))
            self.lcd.move_to(0, 2)
            status = "ACTIVE" if self.state['systemActive'] else "IDLE"
            self.lcd.putstr("Status: {}".format(status))
            self.lcd.move_to(0, 3)
            self.lcd.putstr("SP: {:.2f} Bar".format(self.settings['setpoint']))

        elif self.current_screen == self.VESSEL_SIZE:
            self.lcd.move_to(0, 0)
            self.lcd.putstr("--- VESSEL SIZE ---")
            self.lcd.move_to(0, 1)
            self.lcd.putstr("Volume: {} L".format(self.settings['tankVolume']))
            self.lcd.move_to(0, 3)
            self.lcd.putstr("*/# to adjust")

        elif self.current_screen == self.PID_PARAMS:
            self.lcd.move_to(0, 0)
            self.lcd.putstr("--- PID PARAMS ---")
            self.lcd.move_to(0, 1)
            p_sel = ">" if self.edit_index == 0 else " "
            self.lcd.putstr("{}Kp: {:.2f}".format(p_sel, self.settings['kp']))
            self.lcd.move_to(0, 2)
            i_sel = ">" if self.edit_index == 1 else " "
            self.lcd.putstr("{}Ki: {:.2f}".format(i_sel, self.settings['ki']))
            self.lcd.move_to(11, 2)
            d_sel = ">" if self.edit_index == 2 else " "
            self.lcd.putstr("{}Kd: {:.2f}".format(d_sel, self.settings['kd']))

        elif self.current_screen == self.SETPOINT_VOLTAGE:
            self.lcd.move_to(0, 0)
            self.lcd.putstr("-- SETPOINT/VOLT --")
            self.lcd.move_to(0, 1)
            s_sel = ">" if self.edit_index == 0 else " "
            self.lcd.putstr("{}SP: {:.2f} Bar".format(s_sel, self.settings['setpoint']))
            self.lcd.move_to(0, 2)
            mi_sel = ">" if self.edit_index == 1 else " "
            self.lcd.putstr("{}MinV: {:.1f}V".format(mi_sel, self.settings['minVoltage']))
            self.lcd.move_to(0, 3)
            ma_sel = ">" if self.edit_index == 2 else " "
            self.lcd.putstr("{}MaxV: {:.1f}V".format(ma_sel, self.settings['maxVoltage']))
