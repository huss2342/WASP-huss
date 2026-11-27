from PyQt6.QtWidgets import QLabel


def hint(text):
    label = QLabel(text)
    label.setWordWrap(True)
    label.setObjectName("hint")
    return label
