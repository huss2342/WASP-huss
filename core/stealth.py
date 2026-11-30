"""Disguised process and window names shared by launcher, UI and switcher."""

DISGUISE_TITLES = [
    "System Configuration", "Display Settings", "Volume Control",
    "Network Diagnostics", "Power Options", "Device Manager",
    "Windows Update", "Security Center", "Performance Monitor",
    "Task Scheduler",
]

APP_NAMES = DISGUISE_TITLES[:4] + [
    "Canva", "Adobe Photoshop 2025", "Adobe Acrobat Reader",
    "Visual Studio Code", "ChatGPT",
]

ORG_NAMES = ["Microsoft", "Apple", "Google", "Amazon", "Adobe", "Canva", "OpenAI"]
ORG_DOMAINS = ["microsoft.com", "apple.com", "google.com", "amazon.com",
               "adobe.com", "canva.com", "openai.com"]
