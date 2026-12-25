"""pygame 2.6.1, by python-for-android's own recipe (which is for an older one).

It compiles its .pyx files with Cython, which the Python that python-for-android builds with does
not have: PYGAME_CYTHON names a folder with it (pip install --target).

pygame's list of files for Android leaves out the fast blitters, which surface.c calls on arm64:
without them pygame.display cannot be loaded on the phone."""
import os

from pythonforandroid.recipes.pygame import recipe as original


class PygameRecipe(type(original)):
    version = "2.6.1"

    def prebuild_arch(self, arch):
        path = os.path.join(self.get_build_dir(arch.arch), "buildconfig", "Setup.Android.SDL2.in")
        with open(path) as f:
            text = f.read()
        if "simd_blitters" not in text:
            old = "surface src_c/surface.c"
            assert text.count(old) == 1, "pygame's Setup.Android.SDL2.in has changed"
            text = text.replace(old, "surface src_c/simd_blitters_sse2.c src_c/simd_blitters_avx2.c "
                                     "src_c/surface.c")
            with open(path, "w") as f:
                f.write(text)
        super().prebuild_arch(arch)

    def get_recipe_env(self, *args, **kwargs):
        env = super().get_recipe_env(*args, **kwargs)
        paths = [os.environ.get("PYGAME_CYTHON"), env.get("PYTHONPATH")]
        env["PYTHONPATH"] = os.pathsep.join(p for p in paths if p)
        return env


recipe = PygameRecipe()
