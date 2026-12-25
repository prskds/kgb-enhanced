# Run by .github/workflows/android-try.yml with a simulated phone connected.
P=io.github.prskds.kgbenhanced
mkdir -p try
adb shell getprop ro.product.cpu.abilist | tee try/abis.txt
adb install --abi arm64-v8a apk/*.apk 2>&1 | tee try/install.txt
adb logcat -c
adb logcat -v time > try/logcat.txt &
adb shell am start -n $P/org.kivy.android.PythonActivity
for i in $(seq 1 24); do
    sleep 10
    adb exec-out screencap -p > try/screen_$(printf %02d $i).png
    echo "$i $(adb shell pidof $P)" | tee -a try/running.txt
done
adb shell input tap 1100 500                     # the first screen: opens the folder picker
sleep 8
adb exec-out screencap -p > try/screen_tapped.png
adb shell run-as $P ls -la files files/app files/kgb > try/files.txt 2>&1
adb shell run-as $P cat files/error.txt > try/error.txt 2>&1
true
