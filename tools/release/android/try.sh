# Run by .github/workflows/android-try.yml with a simulated phone connected.
P=io.github.prskds.kgbenhanced
mkdir -p try
shot() { adb exec-out screencap -p > try/$1.png; }
# tap TEXT : taps what shows that text (any case), if anything does (the dump is not kept in /sdcard:
# a new file there makes the picker load its list again, and the tap is lost)
tap() {
    adb shell uiautomator dump /data/local/tmp/ui.xml > /dev/null 2>&1
    adb shell cat /data/local/tmp/ui.xml > try/ui.xml
    XY=$(python3 - "$1" <<'PY'
import re, sys
for node in re.findall(r"<node [^>]*>", open("try/ui.xml", encoding="utf-8", errors="replace").read()):
    if re.search(r' text="%s"' % re.escape(sys.argv[1]), node, re.I):
        a, b, c, d = map(int, re.search(r'bounds="\[(\d+),(\d+)\]\[(\d+),(\d+)\]"', node).groups())
        if c > a and d > b:
            print((a + c) // 2, (b + d) // 2)
            break
PY
)
    echo "tap '$1': $XY" | tee -a try/taps.txt
    [ -n "$XY" ] || return 1
    case "$2" in                                 # the picker may ignore a tap that takes no time
        tap) adb shell input tap $XY ;;
        keys) adb shell input tap $XY; adb shell input keyevent KEYCODE_ENTER ;;
        *) adb shell input swipe $XY $XY ${2:-120} ;;
    esac
    sleep 4
}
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
for how in 120 60 250 tap keys; do
    tap Download $how
    shot picker_$how
    tap KGBTEST $how && break
done
shot picker_folder
tap "Use this folder"
tap Allow
for i in 1 2 3; do                               # back in the game: copied, then the error that it is no game
    sleep 5
    shot after_$i
    echo "after $i $(adb shell pidof $P)" | tee -a try/running.txt
done
adb shell run-as $P ls -laR files/kgb > try/files.txt 2>&1
adb shell run-as $P cat files/error.txt > try/error.txt 2>&1
true
