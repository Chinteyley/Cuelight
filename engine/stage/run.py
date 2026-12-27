"""Builds one shot in Blender and draws it: a still, a contact sheet, a quick look, or every frame of it."""
import argparse, importlib.util, pathlib, sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.dont_write_bytecode = True

from stage.core import Stage  # noqa: E402
from stage import draw  # noqa: E402


def load(film, name):
    folder = film if film == HERE / "demos" else film / "stage"
    path = folder / f"{name}.py"
    if not path.exists():
        sys.exit(f"no shot {name}: {path} isn't there")
    sys.path.insert(0, str(folder))
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def main():
    p = argparse.ArgumentParser(prog="cue-stage")
    p.add_argument("film", type=pathlib.Path)
    p.add_argument("shot")
    p.add_argument("what", choices=["still", "sheet", "play", "render", "curves"])
    p.add_argument("times", nargs="*")
    p.add_argument("--size", type=float)
    p.add_argument("--from", dest="start")
    p.add_argument("--to", dest="end")
    p.add_argument("--fresh", action="store_true")
    a = p.parse_args(sys.argv[sys.argv.index("--") + 1:])
    module = load(a.film, a.shot)
    st = Stage(a.film, a.shot, module)
    module.shot(st)
    st.finish()
    getattr(draw, a.what)(st, a)


main()
