import time
import board, busio
from adafruit_bme280 import basic as adafruit_bme280
from flask import Flask, jsonify

# ---------- BME280 SETUP ----------

# Create I2C bus
i2c = busio.I2C(board.SCL, board.SDA)

# Try common I2C addresses 0x76 then 0x77
bme280 = None
for addr in (0x76, 0x77):
    try:
        bme280 = adafruit_bme280.Adafruit_BME280_I2C(i2c, address=addr)
        print(f"Found BME280 at 0x{addr:02X}")
        break
    except Exception:
        bme280 = None

if bme280 is None:
    raise SystemExit("BME280 not found on I2C (tried 0x76 and 0x77). Check wiri>

# Optional: if you care about altitude calculations later
# bme280.sea_level_pressure = 1013.25

def read_bme280():
    return {
        "temp_c": float(bme280.temperature),
        "humidity": float(bme280.relative_humidity),
        "pressure_hpa": float(bme280.pressure),
        "timestamp": time.time(),
    }
# ---------- FLASK APP ----------

app = Flask(__name__)

@app.route("/latest")
def latest():
    """Return current BME280 reading as JSON."""
    data = read_bme280()
    return jsonify(data)

if __name__ == "__main__":
    # Run on all interfaces so your PC can reach it
    app.run(host="0.0.0.0", port=5000)
