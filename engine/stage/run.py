"""Build and draw one shot, or render a film's stage in a single Blender process."""
import argparse, importlib.util, pathlib, sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.dont_write_bytecode = True

from stage.core import Stage  # noqa: E402
from stage import draw  # noqa: E402


def load(folder, name):
    if not name or pathlib.Path(name).name != name:
        sys.exit(f"invalid shot name: {name}")
    path = folder / f"{name}.py"
    if not path.exists():
        sys.exit(f"no shot {name}: {path} isn't there")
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
    args = sys.argv[sys.argv.index("--") + 1:]
    if args[1:3] == ["render", "all"]:
        args[1:3] = ["all", "render"]
    a = p.parse_args(args)
    folder = a.film if a.film == HERE / "demos" else a.film / "stage"
    sys.path.insert(0, str(folder))
    names = [a.shot]
    if a.shot == "all" and a.what == "render":
        names = sorted(f.stem for f in folder.glob("*.py") if not f.name.startswith(("_", ".")))
        if not names:
            p.error(f"no shots in {folder}")
    for name in names:
        module = load(folder, name)
        st = Stage(a.film, name, module)
        module.shot(st)
        st.finish()
        getattr(draw, a.what)(st, a)


main()
