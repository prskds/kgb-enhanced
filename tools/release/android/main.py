"""The Android app's entry point (python-for-android runs main.py)."""
import faulthandler
import os
import traceback

CRASH = os.path.join(os.environ["ANDROID_PRIVATE"], "crash.txt")     # a crash below Python: which lines ran


def show(title, text):
    """On the screen, for a photo of it, until a tap."""
    import pygame
    from kgb.phone import open_screen
    pygame.init()
    window = open_screen()                        # the game's own screen, if it got that far
    font = pygame.font.Font(None, max(18, window.get_height() // 28))
    pygame.time.wait(1000)
    pygame.event.clear()
    clock = pygame.time.Clock()
    while not any(ev.type in (pygame.MOUSEBUTTONDOWN, pygame.QUIT) for ev in pygame.event.get()):
        window.fill((0, 0, 0))
        for i, line in enumerate([title] + text.splitlines()[-22:]):
            window.blit(font.render(line, True, (240, 200, 140)), (20, 10 + i * font.get_linesize()))
        pygame.display.flip()
        clock.tick(20)


try:
    last = ""
    if os.path.exists(CRASH):
        with open(CRASH, errors="replace") as f:
            last = f.read().strip()
    crash = open(CRASH, "w")
    faulthandler.enable(crash)
    if last:
        show("KGB crashed the last time. A photo of this helps. Tap to go on.", last)
    from kgb.__main__ import main
    main(["play"])
except SystemExit:
    pass
except BaseException:
    report = traceback.format_exc()
    print(report)                                 # adb logcat -s python
    with open(os.path.join(os.environ["ANDROID_PRIVATE"], "error.txt"), "w") as f:
        f.write(report)
    try:
        show("KGB stopped with an error. Tap to close.", report)
    except BaseException:
        traceback.print_exc()
os._exit(0)
