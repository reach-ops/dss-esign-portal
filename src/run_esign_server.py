from __future__ import annotations

import os

import uvicorn


def main() -> int:
    host = os.environ.get("DSS_ESIGN_HOST", "127.0.0.1")
    port = int(os.environ.get("DSS_ESIGN_PORT", "8787"))
    uvicorn.run("esign.server:app", host=host, port=port, reload=False)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
