"""pygame 2.6.1, by python-for-android's own recipe (which is for an older one).

It compiles its .pyx files with Cython, which the Python that python-for-android builds with does
not have: PYGAME_CYTHON names a folder with it (pip install --target)."""
import os

from pythonforandroid.recipes.pygame import recipe as original


class PygameRecipe(type(original)):
    version = "2.6.1"

    def get_recipe_env(self, *args, **kwargs):
        env = super().get_recipe_env(*args, **kwargs)
        paths = [os.environ.get("PYGAME_CYTHON"), env.get("PYTHONPATH")]
        env["PYTHONPATH"] = os.pathsep.join(p for p in paths if p)
        return env


recipe = PygameRecipe()
