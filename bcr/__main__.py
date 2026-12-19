"""A small area change review with reproducible exports."""

import argparse
from pathlib import Path

from .pipeline import run
from .sources import bundled, local


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("source", choices=["austin", "aurora", "local", "earth"])
    p.add_argument("--out", type=Path, required=True, help="Fresh directory")
    p.add_argument("--years", type=int, nargs=3)
    a = p.add_mutually_exclusive_group()
    a.add_argument(
        "--aoi", type=Path, help="GeoJSON Polygon, MultiPolygon or FeatureCollection"
    )
    a.add_argument("--bbox", type=float, nargs=4, metavar=("WEST", "SOUTH", "EAST", "NORTH"))
    p.add_argument("--open-space", action="store_true")
    p.add_argument("--maps", type=Path, nargs=3)
    p.add_argument("--targets", nargs="+", type=int, default=[1])
    p.add_argument("--classes", nargs="+", type=int, default=[0, 1])
    p.add_argument("--name")
    p.add_argument("--project")
    p.add_argument("--login", action="store_true")
    args = p.parse_args()
    aoi = args.aoi or args.bbox
    if args.out.exists():
        p.error("Use a new output folder.")
    if args.source in ("local", "earth") and not args.years:
        p.error("Supply --years in chronological order.")
    if args.source in ("local", "earth") and args.open_space:
        p.error("Open space is specific to NLCD.")
    if args.source == "earth":
        if not args.project or not aoi:
            p.error("Provide --project and either --aoi or --bbox.")
        from .earth import earth

        scene = earth(aoi, args.years, args.project, args.name or "Dynamic World", args.login)
    elif args.source == "local":
        if not args.maps:
            p.error("Supply --maps T0 T1 T2.")
        scene = local(
            args.maps,
            args.years,
            args.targets,
            args.classes,
            args.name or "Local survey",
        ).clip(aoi)
    else:
        scene = bundled(args.source, args.years or (2022, 2023, 2024), args.open_space).clip(
            aoi
        )
    case = run(scene, args.out)
    print(case["m"]["summary"])
    print(args.out / "index.html")


if __name__ == "__main__":
    main()
