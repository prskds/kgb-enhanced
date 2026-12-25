"""pygame 2.6.1, by python-for-android's own recipe (which is for an older one)."""
from pythonforandroid.recipes.pygame import recipe as original


class PygameRecipe(type(original)):
    version = "2.6.1"


recipe = PygameRecipe()
