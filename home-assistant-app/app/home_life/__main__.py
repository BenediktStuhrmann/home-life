import uvicorn

from home_life.settings import Settings
from home_life.web import create_app


def main() -> None:
    settings = Settings.from_env()
    # proxy_headers=False keeps request.client the real socket peer, which the
    # allowed-client check relies on.
    uvicorn.run(
        create_app(settings),
        host=settings.host,
        port=settings.port,
        proxy_headers=False,
    )


if __name__ == "__main__":
    main()
