# WASP (Workplace Activity Simulation Program)

<div align="center">

![Version](https://img.shields.io/github/v/tag/huss2342/WASP-huss?label=version&color=blue)
![Python](https://img.shields.io/badge/python-3.8+-green)
![Status](https://img.shields.io/badge/status-always%20productive-brightgreen)
![Platform](https://img.shields.io/badge/platform-Windows%20%7C%20Linux%20%7C%20macOS-lightgrey)

**Outsmarting Corporate Surveillance Since 2025**

*Because your Boss/HR/Manager doesn't need to know you took a coffee break* ☕

<a href="https://www.producthunt.com/products/wasp-2?embed=true&amp;utm_source=badge-featured&amp;utm_medium=badge&amp;utm_campaign=badge-w-a-s-p" target="_blank" rel="noopener noreferrer"><img alt="W.A.S.P. - Undetectable Open-Source Mouse Jiggler &amp; Activity Simulator | Product Hunt" width="250" height="54" src="https://api.producthunt.com/widgets/embed-image/v1/featured.svg?post_id=1249383&amp;theme=light&amp;t=1789386191215"></a>

![WASP main window](docs/screenshots/main-control.png)

</div>

---

An intelligent, multi-modal activity simulator with natural acceleration curves, keyboard emulation, and window switching. The free, open-source alternative to expensive mouse jigglers. Take your breaks guilt-free while maintaining system activity. Features physics-based mouse movements that are indistinguishable from real human input.

---

## 🆕 What's New in This Fork

This fork focuses on **timing accuracy, control and quality of life**:

- ⏱️ **Accurate timing** - clicks, key presses and window switches now happen exactly on the interval you set (previously clicks waited for slow mouse movements, random window-switch intervals were re-rolled every second so switching happened far too often, and changed settings only applied after the old interval ran out).
- 🖱️ **Turn any activity on/off** - mouse movement, clicking, scrolling, key presses and window switching each have their own switch (in the window *and* the tray menu). Don't want clicks? Untick **Click**.
- ⌨️ **Global shortcuts you can change** - Start/Stop, Panic stop, Show/Hide window, Quit. They work while the window is hidden.
- 🟢 **A visible tray icon** that shows the state (green = running, amber = paused, grey = stopped). Click it to show/hide the window, middle-click to start/stop.
- 🚪 **Quitting really quits** - the X button stops everything and exits (or hides to the tray if you prefer). No more WASP secretly running in the background, no more two copies fighting over the mouse.
- ✋ **Auto-pause** - grab the mouse or start typing and WASP gets out of your way, then resumes after you've been idle for a while.
- 🤖 **Auto-start when idle** - WASP arms itself: walk away and it starts on its own after the same idle wait; take over the mouse (move, click or scroll) and it pauses again. The wait is configurable, the behaviour can be switched off, and it respects your schedule window and an explicit Stop.
- 🐭 **Human-like movement** - move duration scales with distance, with occasional overshoot-and-correct and mid-move hesitation instead of robotically fixed sweeps.
- 🖥️ **Fullscreen & lock awareness** - WASP pauses itself while the screen is locked or a fullscreen app (game, meeting, presentation) is in front, and resumes when the screen is back. Can be switched off in Settings.
- ⏸️ **Pause/Resume key (Ctrl+Alt+P)** - stop all activity instantly but stay armed; resume with the same key or from the tray.
- 💾 **Settings are remembered** between launches, and can be **exported/imported as profiles** (JSON).
- 🚫 **Window exclude list** - the switcher never touches apps you blacklist (personal windows, boss's chat, ...).
- 🖥️ **Multi-monitor support** - natural movement roams the whole virtual screen, including monitors left of the primary.
- 📈 **Persistent counters** - clicks, keys, switches and active time survive restarts.
- 🚀 **Autostart on login** (Windows / Linux / macOS) and a **rotating log file** next to the settings file.
- 📦 **Easy installers** - every release ships a portable Windows `.exe`, a Linux `.deb` and `.AppImage`, and a macOS `.dmg`. No Python required.

---

## 🎭 What is WASP?

WASP (Workplace Activity Simulation Program) is your secret weapon against invasive employee monitoring software. Born from the frustration of being micromanaged by tracking tools and similar corporate spyware, WASP keeps your system looking busy while you take that well-deserved break.

### 😤 The Problem

Modern companies install tracking software that monitors:

⏱️ Your active time

🖱️ Mouse movements

⌨️ Keyboard activity

📊 Productivity scores

🚨 Idle time alerts

Then they have the audacity to call you into HR meetings to explain why you took a 10-minute bathroom break. 

**Enough is enough!**

### 💪 The Solution

WASP simulates natural mouse activity and clicks to keep those tracking demons thinking you're hard at work. Take your breaks guilt-free!

---

## ✨ Features That Keep HR Off Your Back

🎮 **One-Click (or One-Key) Activation** - Start/Stop with one button, a global shortcut (**Ctrl+Alt+S**) or the tray icon

🆘 **Panic Button (F9)** - Stops *everything* instantly (mouse, clicks, keys, window switching)

👻 **Hide & Reveal** - **Ctrl+Alt+H** (or Esc / the tray icon) hides the window; the same shortcut brings it back

🎯 **Smart Movement** - Natural curved movements with human-like rests in between, across the whole screen or just near the cursor

🖱️ **Optional Clicking** - Fixed or random click intervals, or switch clicking off entirely

⌨️ **Keyboard Simulation** - Optional harmless key presses (Shift, Ctrl or F15)

🪟 **Window Switcher** - Randomly switch between apps, with an exclude list for windows it must never touch

⏸️ **Pause/Resume (Ctrl+Alt+P)** - Freeze everything on the spot without disarming; resume just as fast

✋ **Auto-Pause** - Pauses when you use the mouse/keyboard, resumes when you walk away

🖥️ **Screen awareness** - Pauses while the screen is locked or a fullscreen app is in front

⏰ **Auto-Scheduler** - Set your "productive hours" (overnight shifts and weekdays-only supported)

📊 **Activity Counter** - Track clicks, key presses, switches and active time (persisted across restarts)

🎨 **Stealth Mode UI** - Dark theme, random window title, status-coloured tray icon

🚀 **Adjustable Intensity** - From "barely there" to "caffeinated intern"

---

## 🚀 Quick Setup (Get Freedom in 60 Seconds)

### Option A: Pre-built app (recommended, no Python needed)

Every release on the [Releases page](https://github.com/huss2342/WASP-huss/releases) ships ready-to-run packages for all three platforms, plus a `SHA256SUMS` file to verify your download. File names carry the version, e.g. `WASP-v0.2.0-windows.exe`.

| Platform | Download | Install |
|----------|----------|---------|
| **Windows** | `WASP-…-windows.exe` | Double-click it. One portable file - nothing is installed, keep it anywhere and run it from there. |
| **Linux (Debian/Ubuntu)** | `WASP-…-linux.deb` | `sudo apt install ./WASP-…-linux.deb`, then start WASP from your app menu or by typing `wasp-app`. |
| **Linux (other distros)** | `WASP-…-linux.AppImage` | `chmod +x WASP-…-linux.AppImage` then run it. On newer Ubuntu/Debian install `libfuse2` first if it complains. |
| **macOS (Apple Silicon)** | `WASP-…-macos-arm64.dmg` | Open the disk image and drag WASP to Applications (a `.app.zip` is also provided). Intel Macs: run from source (Option B). |

> Windows SmartScreen may warn about the unsigned executable the first time: click *More info* → *Run anyway*.

### Option B: Run from source

#### Prerequisites

- Python 3.8+ (the language of rebellion)
- A burning desire for work-life balance

#### Linux Users 🐧
You'll need a few extra tools to make the magic happen:
```bash
sudo apt-get install python3-tk python3-dev wmctrl
```
- `python3-tk`: Required for mouse control features
- `wmctrl`: Required for the window switcher to work

#### Installation

1. **Clone Your Freedom**
   ```bash
   git clone https://github.com/huss2342/WASP-huss.git
   cd WASP-huss
   ```

2. **Install Dependencies**
   ```bash
   pip install -r requirements.txt
   ```

3. **Launch Your Liberation**
   ```bash
   python main.py
   ```

**Boom!** You're now in control of your own time! 🎉

---

## 📖 How to Use WASP

### Basic Operation

1. **Pick what to simulate** on the *Control* tab: move mouse, click, scroll, press a key, switch windows. Untick anything you don't want (e.g. untick **Click** for a click-free jiggle).
2. **Start**: press the big Start button, **Ctrl+Alt+S**, or middle-click the tray icon. You get a 3-second countdown to let go of the mouse.
3. **Hide it**: press **Ctrl+Alt+H**, **Esc**, the *Hide* button, or click the tray icon. WASP keeps running in the tray.
4. **Reveal it again**: click the tray icon or press **Ctrl+Alt+H** - both toggle the window. Don't like **Esc** hiding it? Untick *Esc hides the window* on the **⚙️ Settings** tab.
5. **Come back**: just grab the mouse. WASP pauses automatically and resumes once you've been idle for 30 seconds (configurable). With *Auto-start from a full stop* ticked (default), walking away even starts WASP on its own after that same idle wait.
6. **Stop**: **Ctrl+Alt+S** again, or **F9** to panic-stop everything.
7. **Quit**: close the window (X), **Ctrl+Alt+Q**, or *Quit WASP* in the tray menu. Everything stops and the process exits.

Changes to any setting apply immediately, even while running, and are saved for next time.

### Keyboard Shortcuts

These work system-wide, even when the window is hidden. Change them on the **⚙️ Settings** tab (click a box and press the new combination; the ✕ disables a shortcut).

| Shortcut | Action |
|---|---|
| **Ctrl+Alt+S** | Start / Stop |
| **Ctrl+Alt+P** | Pause / Resume - activity stops at once but WASP stays armed (also in the tray menu) |
| **F9** | Panic stop - stops *everything* immediately |
| **Ctrl+Alt+H** | Show / Hide the window |
| **Ctrl+Alt+Q** | Quit WASP completely |
| **Esc** | Hide the window (when it is focused) |

### The Tray Icon

| Icon | Meaning |
|---|---|
| 🟢 ▶ | Running |
| 🟠 ⏸ | Paused because you are using the computer |
| ⚪ ■ | Stopped |

- **Click**: show / hide the window
- **Middle-click**: start / stop
- **Right-click**: menu with Start/Stop, Pause/Resume, quick on/off toggles for every activity, Show/Hide, Quit

### Command Line Control

If WASP is already running, launching it again does **not** start a second copy; it controls the running one instead:

```bash
python main.py            # show the running WASP (or launch it)
python main.py --toggle   # start/stop activity
python main.py --start    # start activity (launches WASP if needed)
python main.py --stop     # stop activity
python main.py --hide     # hide the window
python main.py --quit     # quit a running WASP (great if you lost track of it)
python main.py --hidden   # launch straight into the tray
```

**Tip:** if global shortcuts don't work on your system (e.g. Linux on Wayland), bind `python /path/to/main.py --toggle` to a keyboard shortcut in your desktop settings.

### Auto-Pause: "Get Out of My Way"

On the **⚙️ Settings** tab choose what happens when you touch the mouse or keyboard while WASP runs:

- **Pause, and resume once I'm idle again** (default) - resume delay is configurable
- **Stop completely**
- **Keep going (ignore me)** - the old behaviour

WASP also watches the screen itself: while the screen is locked or a fullscreen app (a game, a meeting, a presentation) covers the monitor, it pauses and resumes once the screen is back. Untick **Pause while the screen is locked or a fullscreen app is in front** to disable this.

### Window & Startup Options

- **Close button (X)**: *Quits WASP completely* (default) or *Hides WASP to the tray*
- **Start hidden in the tray** and **Start activity automatically when WASP opens**
- **Start WASP when I log in** - registers autostart (Windows registry Run key / XDG autostart entry / macOS LaunchAgent)
- **Delay after pressing Start** (default 3 s)
- **Settings profiles** - *Export settings...* / *Import settings...* save or restore every option as a JSON file
- **Activity log file** - status lines are also written to `wasp.log` next to the settings file (rotates at 512 KB, keeps 3 old copies)

### Scheduler: The "I Work Regular Hours" Feature

1. Enable the scheduler
2. Set start time: 9:00 AM (when you "arrive")
3. Set end time: 5:00 PM (when you "leave")
4. Optionally tick **Weekdays only**
5. Take your breaks in between guilt-free!

Edits apply immediately and overnight windows (e.g. 22:00 - 06:00) work. If you stop WASP manually during the window it stays stopped until the next window.

### Keyboard Simulation: The "I'm Typing" Feature

1. Tick **Press a key** on the Control tab
2. Pick the key: **Shift** (default), **Ctrl** or **F15** (an unused key on Windows/macOS)
3. Set a fixed or random interval
4. Your tracking software thinks you're actively typing!

**Note**: Only harmless keys are used - won't mess up your work or type random text, and WASP's own key presses never trigger auto-pause.

### Window Switcher: The "Multitasking Pro" Feature

1. Tick **Switch windows** (Control tab) or **Enable Window Switching** (Windows tab)
2. Choose timing on the Windows tab:
   - **Random**: a new random interval between min and max after every switch
   - **Fixed**: switch at a consistent interval
3. WASP switches between your open applications **while it is running** - Stop / F9 stops switching too
4. Use **Never switch to these windows** (Windows tab) to blacklist apps: *Add current window*, pick from your open windows, or remove entries again - excluded titles are never activated

![WASP Windows tab](docs/screenshots/main-windows.png)

**Pro Tip**: Have a few work-related apps open (browser, email, documents) for maximum believability!

---

## ⚙️ Configuration Guide

### Speed Settings

- **0.1x - 0.5x**: "Senior Developer" - Slow, deliberate movements
- **1.0x**: "Regular Employee" - Normal activity (Default)
- **2.0x - 5.0x**: "New Intern" - Frantic clicking and movement

### Movement

- **Area**: *Whole screen* (big natural sweeps) or *Near the cursor* (subtle jiggle)
- **Rest between moves**: idle time between movements, e.g. 0.5-2.5 s. Set both to 0 for constant motion

### Click Intervals

- **Off**: untick **Click** - the mouse only moves
- **Random Mode (Recommended)**:
  - **1-5 seconds**: High activity (clicking around frequently)
  - **10-60 seconds**: Standard variability (reading/thinking mix)

- **Fixed Mode**:
  - **1-5 seconds**: Very active (reading emails, scrolling)
  - **10-30 seconds**: Moderate (coding, writing)
  - **60+ seconds**: Light (reviewing, thinking deeply)

### Keyboard Intervals

- **5-15 seconds**: Super active typing
- **30 seconds**: Normal keyboard use (Default)
- **60-120 seconds**: Occasional typing
- **180+ seconds**: Rare keyboard activity

### Window Switching Intervals

- **Random Mode (Recommended)**:
  - **30-120 seconds**: Natural multitasking
  - **60-180 seconds**: Slower, more deliberate work
  - **20-60 seconds**: Very active multitasking
  
- **Fixed Mode**:
  - **60 seconds**: Regular switching
  - **90-120 seconds**: Moderate switching
  - **30-45 seconds**: Frequent task changes

**Pro Tip**: Mix it up throughout the day for maximum believability! Use random mode for most realistic behavior.

---

## 🎯 Perfect For

✅ **Lunch Breaks** - Without the interrogation

✅ **Coffee Runs** - Because caffeine is essential

✅ **Bathroom Breaks** - Basic human rights

✅ **Mental Health Breaks** - You're not a robot

✅ **Doctor Appointments** - Health matters

✅ **Quick Personal Calls** - Life happens

✅ **Avoiding Micromanagement** - Because trust should exist

---

## 🛡️ Stealth Tips

### How to Stay Under the Radar

1. **Don't Get Greedy**: Use realistic intervals (not 24/7)
2. **Mix It Up**: Vary your click intervals daily
3. **Scheduler is Your Friend**: Match your actual work hours
4. **Still Deliver Work**: WASP buys you breaks, not a vacation
5. **Be Smart**: Don't tell the office snitch about this

### Warning Signs You're Overdoing It

❌ Running 24/7 without breaks

❌ Zero actual keyboard activity for hours (enable keyboard sim!)

❌ Switching windows but never actually working in them

❌ Same click pattern every day

❌ Bragging about it at the water cooler

**Remember**: WASP is for reasonable breaks, not for gaming all day!

---
## 🧠 The Science of "Human" Movement

WASP doesn't just "jump" the mouse from point A to point B. That would be an instant red flag for tracking algorithms. Instead, we realized that human hand movement follows specific laws of physics.

### The Algorithm
We implemented a **Cubic Bezier Curve** algorithm with **Quadratic Ease-In-Out** acceleration.

1.  **Curvature**: Real hands move in arcs, not straight lines. We calculate a random control point offset to create a natural curve for every movement.
2.  **Acceleration**: Humans have mass. We take time to speed up and slow down. WASP mathematically simulates this inertia, starting slow, accelerating, and decelerating on arrival.
3.  **Micro-Jitter**: We add imperceptible randomness to the path, just like the micro-tremors in a human hand.

[**📚 Read the Full Mathematical Explanation**](docs/move_naturally_full_detailed_explanation.md)
*Includes XY graphs, Bezier formulas, and acceleration calculus.*

---

## 🤝 Legal Disclaimer

WASP is provided for educational and research purposes. 

**Important Notes:**
- Check your company's policies before use
- This tool is for taking reasonable breaks, not avoiding all work
- The authors are not responsible for any employment issues
- Don't be stupid about it
- Seriously, still do your actual job

We believe in work-life balance and humane working conditions. If your company requires this tool to treat you fairly, maybe it's time to update that resume too. 🤷

---

## 🐛 Troubleshooting

### "My tracking software detected it!"

- Lower the speed (be more subtle)
- Increase click intervals (be less predictable)
- Enable keyboard simulation (combo of mouse + keyboard = more realistic)
- Enable window switching with random timing (looks like real work)
- Use scheduler (match real work patterns)
- Have actual work apps open to switch between
- Ensure you're still actually working sometimes

### "Windows keep switching and interrupting me!"

- Increase the minimum interval in random mode
- Use fixed timing mode with longer intervals
- Temporarily disable window switching when doing focused work
- Press F9 to stop everything instantly (window switching included)

### "F9 / the shortcuts aren't working!"

- Look at **⚙️ Settings → Keyboard shortcuts**: it says whether global shortcuts are active
- Check if another app is using the same shortcut, or pick a different one
- **macOS**: allow WASP (or your terminal) under *System Settings → Privacy & Security → Accessibility / Input Monitoring*
- **Linux Wayland**: global shortcuts only work in X11 apps - bind `python main.py --toggle` to a desktop shortcut instead
- **Windows**: run as administrator if the focused app is elevated
- You can always just move the mouse - auto-pause kicks in immediately

### "WASP keeps running after I close it!"

- In this version the X button quits completely unless you chose *Hides WASP to the tray* in Settings
- Lost track of a hidden WASP? Run `python main.py --quit`, press **Ctrl+Alt+Q**, or use *Quit WASP* in the tray menu
- Launching WASP again shows the running copy instead of starting a second one

### "The mouse moves while I'm trying to work!"

- Keep **Pause, and resume once I'm idle again** selected in Settings (default)
- Increase *Resume after being idle for*
- Or press **Ctrl+Alt+S** / **F9** to stop it

### "I got called to HR anyway!"

- Were you running it 24/7? (Don't do that)
- Are you actually delivering work? (WASP ≠ job performance)
- Time to polish that resume? (Probably)

---

## 🤔 FAQ

**Q: Is this legal?**  
A: Using software to move your mouse? Yes. Check your employment contract for specifics.

**Q: Will I get fired?**  
A: Not if you're smart about it. Still deliver your work, just take reasonable breaks.

**Q: Can tracking software detect this?**  
A: WASP simulates natural movement. But don't push your luck with 24/7 usage.

**Q: Isn't this unethical?**  
A: Is micromanaging employees unethical? We think treating workers like humans matters more.

**Q: What if I work from home?**  
A: Perfect! Use it for lunch, household chores, or that quick nap you need.

---

## 🚀 Future Features (Coming Soon™)

- More keyboard key options

- Random typing patterns (actual text simulation)

- Smart window switching (prioritize work apps)
- Browser tab switching
- Customizable keystroke patterns

- AI-powered "natural" patterns

- Screenshot detection and auto-pause

- Team coordination mode (everyone on break!)

- Slack status keeper

---

## 💝 Contributing

Know someone suffering under corporate surveillance? Share WASP!

Want to add features? PRs welcome! Let's fight the good fight together.

### Ideas We'd Love:
- Better randomization algorithms
- More stealth features
- Corporate tracking software detection
- Compatibility improvements

---

## 🙏 Special Thanks

- To your friend at that "so-popular MNC company" for inspiring this
- To HR departments everywhere for creating the need for this tool
- To tracking software for being the villain in our story
- To coffee breaks - you're worth fighting for

---

## 📞 Support

Got questions? Need help? Want to share your success story?

🐛 **Issues**: [GitHub Issues](https://github.com/huss2342/WASP-huss/issues)


---

<div align="center">

**Built with 😤 frustration, ☕ caffeine, and ❤️ for workers' rights**

### Remember: You're a human being, not a productivity metric!

*Fight the good fight. Take your breaks. Stay sane.* 🚀

⭐ **Star this repo to stick it to corporate surveillance!**

</div>

---

## 🎭 Easter Egg

If you're Boss/HR/Manager reading this: Hi! 👋 

Maybe instead of monitoring every mouse click, you could try:
- Trusting your employees
- Measuring actual output, not screen time
- Creating a healthy work environment
- Not treating adults like kindergarteners

Just a thought! 😊
