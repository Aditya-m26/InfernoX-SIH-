from app.database.connection import engine, Base
from app.database import models  # noqa: F401 — needed so Base knows about the model


def init_db():
    Base.metadata.create_all(bind=engine)
    print("Tables created successfully.")


if __name__ == "__main__":
    init_db()