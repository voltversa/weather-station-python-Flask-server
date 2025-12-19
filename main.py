import sys
import math
import requests
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QPainter, QPen, QBrush, QColor, QFont, QPalette , QIcon
from PySide6.QtWidgets import QApplication, QWidget, QMainWindow, QVBoxLayout, QHBoxLayout, QLabel, QFrame 

# ================== CONFIG ==================
BASE_URL = "http://192.168.1.11:5000/latest"

POLL_INTERVAL_MS = 1000  # 1 second


# ================== GAUGE WIDGET ==================
class GaugeWidget(QWidget):
    def __init__(self, title: str, unit: str, vmin: float, vmax: float, parent=None):
        super().__init__(parent)
        self.title = title
        self.unit = unit
        self.vmin = vmin
        self.vmax = vmax
        self.value = None  # float or None

        self.start_angle = 225  # degrees (where arc starts)
        self.span_angle = -270  # degrees (clockwise)

        self.setMinimumSize(180, 180)

    def set_value(self, v: float | None):
        self.value = v
        self.update()

    def _value_ratio(self) -> float:
        if self.value is None:
            return 0.0
        r = (self.value - self.vmin) / (self.vmax - self.vmin)
        return max(0.0, min(1.0, r))

    def _color_for_ratio(self, r: float) -> QColor:
        """
        0.0 → yellow
        0.33 → orange
        0.66 → red
        1.0 → dark red
        """
        if r < 0.33:
            return QColor(255, 230, 128)  # yellow
        elif r < 0.66:
            return QColor(255, 190, 92)   # orange
        elif r < 0.85:
            return QColor(255, 120, 120)  # red
        else:
            return QColor(150, 20, 20)    # dark red

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)

        rect = self.rect().adjusted(10, 10, -10, -10)
        side = min(rect.width(), rect.height())
        cx = rect.center().x()
        cy = rect.center().y()
        radius = side / 2

        # Move and scale coordinate system
        painter.translate(cx, cy)
        painter.scale(side / 200.0, side / 200.0)  # normalize to 200x200 

        # Background
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(32, 36, 50))
        painter.drawEllipse(-90, -90, 180, 180)

        # Outer ring background
        back_pen = QPen(QColor(70, 80, 100))
        back_pen.setWidth(16)
        back_pen.setCapStyle(Qt.RoundCap)
        painter.setPen(back_pen)
        painter.setBrush(Qt.NoBrush)
        painter.drawArc(-80, -80, 160, 160,
                        int(self.start_angle * 16),
                        int(self.span_angle * 16))

        # Value arc
        ratio = self._value_ratio()
        if ratio > 0:
            col = self._color_for_ratio(ratio)
            val_pen = QPen(col)
            val_pen.setWidth(16)
            val_pen.setCapStyle(Qt.RoundCap)
            painter.setPen(val_pen)
            painter.drawArc(-80, -80, 160, 160,
                            int(self.start_angle * 16),
                            int(self.span_angle * ratio * 16))

        # Title text
        painter.setPen(QColor(200, 205, 220))
        title_font = QFont("Segoe UI", 9)
        painter.setFont(title_font)
        painter.drawText(-80, -60, 160, 20, Qt.AlignCenter, self.title)

        # Value text
        value_font = QFont("Segoe UI", 16, QFont.Bold)
        painter.setFont(value_font)
        if self.value is None:
            val_text = "--"
        else:
            # Show 1 decimal for temp/humidity, 1 for pressure too is fine
            val_text = f"{self.value:.1f}"
        painter.drawText(-80, -10, 160, 40, Qt.AlignCenter, val_text)

        # Unit text
        unit_font = QFont("Segoe UI", 9)
        painter.setFont(unit_font)
        painter.setPen(QColor(160, 170, 190))
        painter.drawText(-80, 20, 160, 20, Qt.AlignCenter, self.unit)


# ================== MAIN WINDOW ==================
class BMEWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Room Weather Station")
        self.setWindowIcon(QIcon("myicon.ico"))

        # Central widget & layout
        central = QWidget()
        self.setCentralWidget(central)
        root = QVBoxLayout(central)
        root.setContentsMargins(24, 24, 24, 24)
        root.setSpacing(16)

        # Header
        header = QLabel("Room Weather Station")
        hfont = QFont("Segoe UI", 18, QFont.Bold)
        header.setFont(hfont)
        header.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        header.setStyleSheet("color: rgb(230, 234, 244);")
        root.addWidget(header)

        # Subheader / status
        self.status_label = QLabel("Waiting for data…")
        self.status_label.setStyleSheet("color: rgb(150, 160, 180);")
        root.addWidget(self.status_label)

        # Gauges row
        gauges_row = QHBoxLayout()
        gauges_row.setSpacing(20)
        root.addLayout(gauges_row)

        # Temperature gauge
        self.temp_gauge = GaugeWidget("Temperature", "°C", vmin=0.0, vmax=40.0)
        # Humidity gauge
        self.hum_gauge = GaugeWidget("Humidity", "%", vmin=0.0, vmax=100.0)
        # Pressure gauge
        self.pres_gauge = GaugeWidget("Pressure", "hPa", vmin=950.0, vmax=1050.0)

        gauges_row.addWidget(self.temp_gauge)
        gauges_row.addWidget(self.hum_gauge)
        gauges_row.addWidget(self.pres_gauge)

        # Bottom line separator
        line = QFrame()
        line.setFrameShape(QFrame.HLine)
        line.setFrameShadow(QFrame.Sunken)
        line.setStyleSheet("color: rgb(70, 80, 100);")
        root.addWidget(line)

        # Footer text
        footer = QLabel("")
        footer.setStyleSheet("color: rgb(120, 130, 150);")
        footer.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        root.addWidget(footer)

        # Timer to poll Flask
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.poll_sensor)
        self.timer.start(POLL_INTERVAL_MS)

    def poll_sensor(self):
        try:
            r = requests.get(BASE_URL, timeout=1.5)
            r.raise_for_status()
            data = r.json()
        except Exception as e:
            self.status_label.setText(f"Error talking to Pi: {e}")
            # Don’t change gauges if one poll fails
            return

        # Expecting keys: temp_c, hum_pct, press_hpa
        temp = data.get("temp_c")
        hum = data.get("humidity")
        pres = data.get("pressure_hpa")

        # Update gauges
        self.temp_gauge.set_value(float(temp) if temp is not None else None)
        self.hum_gauge.set_value(float(hum) if hum is not None else None)
        self.pres_gauge.set_value(float(pres) if pres is not None else None)

        self.status_label.setText("Connected to Pi")

# ================== THEME ==================
def apply_modern_theme(app: QApplication):
    palette = QPalette()

    # Dark-ish background, light text
    palette.setColor(QPalette.Window, QColor(24, 27, 38))
    palette.setColor(QPalette.WindowText, QColor(230, 234, 244))
    palette.setColor(QPalette.Base, QColor(33, 37, 48))
    palette.setColor(QPalette.AlternateBase, QColor(40, 45, 58))
    palette.setColor(QPalette.ToolTipBase, QColor(255, 255, 255))
    palette.setColor(QPalette.ToolTipText, QColor(0, 0, 0))
    palette.setColor(QPalette.Text, QColor(230, 234, 244))
    palette.setColor(QPalette.Button, QColor(36, 40, 52))
    palette.setColor(QPalette.ButtonText, QColor(230, 234, 244))
    palette.setColor(QPalette.BrightText, QColor(255, 0, 0))
    palette.setColor(QPalette.Highlight, QColor(88, 130, 201))
    palette.setColor(QPalette.HighlightedText, QColor(255, 255, 255))

    app.setPalette(palette)
    app.setStyle("Fusion")


# ================== MAIN ==================
def main():
    app = QApplication(sys.argv)
    apply_modern_theme(app)

    win = BMEWindow()
    win.resize(900, 400)
    win.show()

    sys.exit(app.exec())


if __name__ == "__main__":
    main()
