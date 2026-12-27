"""Build and draw one shot, several ("a,b") or all of a film's, in a single Blender process."""
import argparse, importlib.util, pathlib, sys, traceback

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
    names = a.shot.split(",")
    if a.shot == "all":
        names = sorted(f.stem for f in folder.glob("*.py") if not f.name.startswith(("_", ".")))
        if not names:
            p.error(f"no shots in {folder}")
    failed = []
    for name in names:
        # A broken shot doesn't cost the others their turn in the queue.
        try:
            module = load(folder, name)
            st = Stage(a.film, name, module)
            module.shot(st)
            st.finish()
            getattr(draw, a.what)(st, a)
        except (Exception, SystemExit) as e:
            if isinstance(e, SystemExit):
                print(e, file=sys.stderr)
            else:
                traceback.print_exc()
            failed.append(name)
    if failed:
        sys.exit(f"failed: {', '.join(failed)}" if len(names) > 1 else 1)


main()
