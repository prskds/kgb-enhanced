# Run by .github/workflows/android-try.yml with a simulated phone connected.
P=io.github.prskds.kgbenhanced
mkdir -p try
shot() { adb exec-out screencap -p > try/$1.png; }
cat > pick.py <<'PY'
"""Works the folder picker with keys: the simulated phone loses taps on it, as it opens upright over
the game, which lies on its side. After every key: what has the focus, and which way is the goal?"""
import re, subprocess, sys, time


def adb(*args):
    return subprocess.run(("adb", "shell") + args, capture_output=True, text=True, errors="replace").stdout


def nodes():
    adb("uiautomator", "dump", "/data/local/tmp/ui.xml")     # (a file in /sdcard makes the picker load again)
    ui = adb("cat", "/data/local/tmp/ui.xml")
    open("try/ui.xml", "w", encoding="utf-8").write(ui)
    for node in re.findall(r"<node [^>]*>", ui):
        about = dict(re.findall(r'([\w-]+)="([^"]*)"', node))
        x0, y0, x1, y1 = map(int, re.findall(r"-?\d+", about["bounds"]))
        yield about, (x0, y0, x1, y1)


def go(name):
    before = None
    for step in range(24):
        every = list(nodes())
        # the picker's own button says it has no size: TAB until it has the focus
        flat = [about for about, b in every if about["text"].lower() == name.lower() and b[2] <= b[0]]
        if flat:
            key = "ENTER" if flat[0]["focused"] == "true" else "TAB"
            print(name, "has no size ->", key, [(about["resource-id"], b) for about, b in every
                                               if about["focused"] == "true"], flush=True)
            adb("input", "keyevent", "KEYCODE_" + key)
            time.sleep(4 if key == "ENTER" else 0.5)
            if key == "ENTER":
                return True
            continue
        seen = [(about, b) for about, b in every if b[2] > b[0] and b[3] > b[1]]
        goal = [b for about, b in seen if about["text"].lower() == name.lower()]
        button = [about for about, b in seen if about["text"].lower() == name.lower() and about["clickable"] == "true"]
        focus = [b for about, b in seen if about["focused"] == "true"]
        focus = min(focus, key=lambda b: (b[2] - b[0]) * (b[3] - b[1])) if focus else None
        if not goal:
            key = None
        else:
            x, y = (goal[-1][0] + goal[-1][2]) // 2, (goal[-1][1] + goal[-1][3]) // 2
            if not focus or (focus, goal) == before:
                key = "TAB"                                  # no focus yet, or it is stuck
            elif y >= focus[3]:
                key = "DPAD_DOWN"
            elif y < focus[1]:
                key = "DPAD_UP"
            elif x >= focus[2]:
                key = "DPAD_RIGHT"
            elif x < focus[0]:
                key = "DPAD_LEFT"
            elif button and button[-1]["focused"] != "true":
                key = "TAB"                                  # the box round the button has it
            else:
                key = "ENTER"
        print(name, "at", goal[-1:], "focus", focus, "->", key, flush=True)
        before = (focus, goal)
        if key:
            adb("input", "keyevent", "KEYCODE_" + key)
        time.sleep(4 if key in ("ENTER", None) else 0.5)
        if key == "ENTER":
            return True
        if not key and step > 1:
            return False
    return False


for name in sys.argv[1:]:
    if not go(name):
        print("could not reach", name)
        break
PY
adb shell getprop ro.product.cpu.abilist | tee try/abis.txt
adb install apk/*.apk 2>&1 | tee try/install.txt
# a folder that looks like a copy of the game by its names only: no game files are used here
adb shell "mkdir -p /sdcard/Download/KGBTEST; cd /sdcard/Download/KGBTEST; for n in KGBPRG.EXE SPRITES.ANC CHAP1.PAC; do echo none > \$n; done"
adb logcat -c
adb logcat -v time > try/logcat.txt &
adb shell am start -n $P/org.kivy.android.PythonActivity
for i in $(seq 1 6); do
    sleep 10
    shot screen_$(printf %02d $i)
    echo "$i $(adb shell pidof $P)" | tee -a try/running.txt
done
adb shell input tap 1100 500                     # the first screen: opens the folder picker
sleep 8
shot picker
python3 pick.py Download KGBTEST "Use this folder" Allow 2>&1 | tee try/taps.txt
shot picker_folder
for i in 1 2 3; do                               # back in the game: copied, then the error that it is no game
    sleep 5
    shot after_$i
    echo "after $i $(adb shell pidof $P)" | tee -a try/running.txt
done
adb shell run-as $P ls -laR files/kgb > try/files.txt 2>&1
adb shell run-as $P cat files/error.txt > try/error.txt 2>&1
if ls update/*.apk; then                         # an update over it: is what the player has still there?
    adb shell am force-stop $P
    adb shell run-as $P sh -c "'mkdir -p files/kgb/saves; echo mine > files/kgb/saves/test.txt'"
    adb install -r update/*.apk 2>&1 | tee try/update.txt
    adb shell run-as $P cat files/kgb/saves/test.txt 2>&1 | tee -a try/update.txt
    adb shell run-as $P ls files/kgb/game 2>&1 | tee -a try/update.txt
    adb shell am start -n $P/org.kivy.android.PythonActivity
    sleep 40
    shot updated
    adb shell run-as $P cat files/kgb/saves/test.txt 2>&1 | tee -a try/update.txt
fi
true
