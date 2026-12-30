"""PyInstaller entrypoint for the standalone fury-bridge executable."""

from fury_bridge.__main__ import main

if __name__ == "__main__":
    raise SystemExit(main())
