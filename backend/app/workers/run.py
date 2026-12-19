from app.workers.queue import loop

if __name__ == "__main__":
    import app.models  # noqa: F401

    loop()
