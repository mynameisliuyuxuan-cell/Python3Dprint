"""A numeric editor with a separate, non-editable unit and visible step buttons."""
from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import QAbstractSpinBox, QDoubleSpinBox, QHBoxLayout, QLabel, QToolButton, QWidget


class PlainSpin(QDoubleSpinBox):
    def resizeEvent(self, event):
        super().resizeEvent(event)
        # Windows style sheets may leave a 1px edit rect with NoButtons.
        self.lineEdit().setGeometry(self.rect().adjusted(6, 2, -6, -2))

    def wheelEvent(self, event):
        if self.hasFocus():
            super().wheelEvent(event)
        else:
            event.ignore()


class NumberField(QWidget):
    valueChanged = pyqtSignal(float)

    def __init__(self, value=0, minimum=-1e6, maximum=1e6, unit='mm', decimals=2):
        super().__init__()
        self.setObjectName('numberField')
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground,True)
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(0)
        self.spin = PlainSpin()
        self.spin.setButtonSymbols(QAbstractSpinBox.ButtonSymbols.NoButtons)
        self.spin.setRange(minimum, maximum)
        self.spin.setDecimals(decimals)
        self.spin.setKeyboardTracking(False)
        self.spin.setValue(value)
        self.spin.setMinimumWidth(76)
        self.spin.setStyleSheet('QDoubleSpinBox {border:0; background:transparent; padding:0;} '
                                'QLineEdit {border:0; background:transparent; padding:0;}')
        self.spin.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        row.addWidget(self.spin, 1)
        self.unit_label = QLabel(unit)
        self.unit_label.setObjectName('fixedUnit')
        self.unit_label.setMinimumWidth(24 if unit else 4)
        row.addWidget(self.unit_label)
        self.minus, self.plus = QToolButton(), QToolButton()
        for button, text, direction in ((self.minus, '−', -1), (self.plus, '+', 1)):
            button.setText(text)
            button.setObjectName('stepButton')
            button.setFixedSize(28, 30)
            button.setAutoRepeat(True)
            button.setToolTip('按当前步长调节；长按连续调节')
            button.clicked.connect(lambda checked=False, d=direction: self.spin.stepBy(d))
            row.addWidget(button)
        self.spin.valueChanged.connect(self.valueChanged.emit)
        self.setFocusProxy(self.spin)

    def value(self):
        return self.spin.value()

    def setValue(self, value):
        self.spin.setValue(value)

    def setSingleStep(self, step):
        self.spin.setSingleStep(step)

    def setRange(self, low, high):
        self.spin.setRange(low, high)
