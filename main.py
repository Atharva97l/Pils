"""Convenience entry point for starting the PILS API."""

import uvicorn


if __name__ == "__main__":
    uvicorn.run("app.main:app", app_dir="backend", host="127.0.0.1", port=8001, reload=True)
