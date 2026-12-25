[app]
title = KGB Enhanced
package.name = kgbenhanced
package.domain = io.github.prskds
version = {version}
android.numeric_version = {number}
source.dir = .
source.include_exts = py,jpg,png,txt
source.exclude_dirs = recipes,java,bin,.buildozer
requirements = python3,pygame,pyjnius,android
orientation = landscape
fullscreen = 1
# the player's copy is chosen in Android's own folder picker: no permission is needed
android.permissions =
android.api = 33
android.minapi = 24
android.archs = arm64-v8a
android.accept_sdk_license = True
android.allow_backup = False
p4a.branch = v2024.01.21
p4a.local_recipes = ./recipes
android.add_src = java

[buildozer]
log_level = 2
warn_on_root = 0
