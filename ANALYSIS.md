# Engineering Analysis: Precision Pressure Measurement (0-2 bar)

## 1. Resolution & Sensitivity Math

The ESP32 12-bit ADC provides 4,096 discrete levels (0-4095).

### ADC Attenuation & Step Size
| Attenuation | Voltage Range | Step Size (mV/LSB) |
|-------------|---------------|-------------------|
| ADC_0DB     | 0 - 1.1 V     | ~0.268 mV         |
| ADC_2_5DB   | 0 - 1.5 V     | ~0.366 mV         |
| ADC_6DB     | 0 - 2.2 V     | ~0.537 mV         |
| ADC_11DB    | 0 - 3.6 V*    | ~0.805 mV (at 3.3V)|

*Note: 11dB range is typically limited by VDD (3.3V).*

### Measurement Window Analysis
Target Signal: **0.400 V to 0.800 V (0 to 2 bar)**
Span: **0.400 V**

#### Case A: ADC_11DB (Common but Suboptimal)
- **Levels Used**: 0.400V / 0.000805V ≈ **496 LSBs**
- **Bit Utilization**: log2(496) ≈ **8.95 bits**
- **Resolution (Sensitivity)**: 2.0 bar / 496 ≈ **0.00403 bar/LSB**
- **Wasted Range**: ~88% of ADC dynamic range is unused.

#### Case B: ADC_0DB (Recommended)
- **Levels Used**: 0.400V / 0.000268V ≈ **1,492 LSBs**
- **Bit Utilization**: log2(1492) ≈ **10.54 bits**
- **Resolution (Sensitivity)**: 2.0 bar / 1492 ≈ **0.00134 bar/LSB**
- **Wasted Range**: ~64% unused, but 3x better resolution than 11dB.

## 2. ADC Configuration Recommendation
**Setting: `ADC_0DB` (1.1V Full Scale)**
Since your maximum signal is 0.800V, the 0dB attenuation provides the highest native resolution. Using 11dB (the default in many libraries) would discard nearly 2 bits of precision.

## 3. Oversampling Recommendation
**Setting: 16x to 64x**
Oversampling increases Signal-to-Noise Ratio (SNR) and Effective Number of Bits (ENOB).
- **16x oversampling**: Adds 2 bits of resolution. Theoretical resolution at 0dB becomes ~12.5 bits.
- **Sample Count**: I recommend **16x**. It provides a significant precision boost (0.0003 bar/step theoretical) while maintaining high loop frequency (approx 1-2ms per update).

## 4. Signal Conditioning (Op-Amp Discussion)
The current 0.4V window uses only 36% of the 1.1V range (at 0dB).
Adding a **Differential Op-Amp Stage**:
1. **Subtraction**: Remove 0.4V offset.
2. **Gain**: Apply ~7.5x gain to map 0.4V span to 3.0V.
3. **Result**: Using the full 3.3V ADC range (11dB) with 3.0V signal uses **3,726 LSBs** (11.8 bits).
4. **Improvement**: Analog amplification provides a **2.5x resolution increase** over the best digital configuration (0dB). If ±0.001 bar precision is critical, hardware amplification is required.

## 5. Filtering & Control Stability
We use **Exponential Moving Average (EMA)**. Unlike a simple Moving Average, EMA requires only one persistent variable and has lower phase lag, which is critical for PID stability.
- **Alpha (α)**: 0.1 to 0.3 is recommended for pressure control. Lower alpha = cleaner signal but more delay.
