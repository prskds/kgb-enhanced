"""The Android app's entry point (python-for-android runs main.py)."""
import os
import traceback

try:
    from kgb.__main__ import main
    main(["play"])
except SystemExit:
    pass
except BaseException:
    text = traceback.format_exc()
    print(text)                                   # adb logcat -s python
    with open(os.path.join(os.environ["ANDROID_PRIVATE"], "error.txt"), "w") as f:
        f.write(text)
    import pygame                                 # and on the screen, for a photo of it
    pygame.init()
    window = pygame.display.set_mode((0, 0), pygame.FULLSCREEN)
    font = pygame.font.Font(None, max(18, window.get_height() // 28))
    lines = ["KGB stopped with an error. Tap to close."] + text.splitlines()[-22:]
    for i, line in enumerate(lines):
        window.blit(font.render(line, True, (240, 200, 140)), (20, 10 + i * font.get_linesize()))
    pygame.display.flip()
    pygame.time.wait(1000)
    pygame.event.clear()
    while pygame.event.wait().type not in (pygame.MOUSEBUTTONDOWN, pygame.QUIT):
        pass
os._exit(0)
