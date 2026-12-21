"""Run BaitLayer with one upstream origin."""
import argparse
import os

from aiohttp import web

from .proxy import create_app


def main() -> None:
    parser = argparse.ArgumentParser(prog="baitlayer",
                                     description="Serve BaitLayer in front of one HTTP(S) app on port 8080")
    parser.add_argument("upstream", nargs="?", default=os.getenv("BAITLAYER_UPSTREAM"),
                        help="origin such as http://app:3000 (or BAITLAYER_UPSTREAM)")
    parser.add_argument("--prefix", default=os.getenv("BAITLAYER_PREFIX", "/legacy"),
                        help="unused path for decoys (default /legacy)")
    parser.add_argument("--advertise", action="store_true", help="list decoys if /robots.txt returns 404")
    parser.add_argument("--listen", default="127.0.0.1", help="address to bind inside the process")
    args = parser.parse_args()
    if not args.upstream:
        parser.error("supply an upstream origin such as http://app:3000 or set BAITLAYER_UPSTREAM")
    try:
        app = create_app(args.upstream, prefix=args.prefix, advertise=args.advertise)
    except ValueError as exc:
        parser.error(str(exc))

    def ready(_message: str) -> None:
        port = os.getenv("BAITLAYER_PORT")
        base = f"http://127.0.0.1:{port}" if port else ""
        print("BaitLayer ready" if port else "BaitLayer listening on port 8080")
        print(f"  App     {base}/")
        print(f"  Decoy   {base}{args.prefix}/admin")
        print("Open the decoy to see an alert here.", flush=True)

    web.run_app(app, host=args.listen, port=8080, access_log=None, print=ready,
                handler_cancellation=True, shutdown_timeout=5)


if __name__ == "__main__":
    main()
