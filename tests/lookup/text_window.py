"""Another program for the selection tests: one window, never focused, off-screen and see-through.

Run as `python text_window.py text START END` (a text box with that part
selected) or `python text_window.py button` (a window with no text to read).
Prints the window's handle, then waits until the test ends it.
"""

import sys

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QTextCursor
from PySide6.QtWidgets import QApplication, QPlainTextEdit, QPushButton

TEXT = "Hello, 世界. Please look this up."
LIFETIME_MS = 60_000  # a test that dies leaves no window behind for long

app = QApplication([])
if sys.argv[1] == "text":
    window = QPlainTextEdit(TEXT)
    cursor = window.textCursor()
    cursor.setPosition(int(sys.argv[2]))
    cursor.setPosition(int(sys.argv[3]), QTextCursor.MoveMode.KeepAnchor)
    window.setTextCursor(cursor)
else:
    window = QPushButton("OK")
window.setWindowFlags(Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowDoesNotAcceptFocus)
window.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
window.setWindowOpacity(0.0)
window.setGeometry(-5000, -5000, 320, 80)
window.show()
print(int(window.winId()), flush=True)
QTimer.singleShot(LIFETIME_MS, app.quit)
app.exec()
