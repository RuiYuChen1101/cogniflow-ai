from backend.db.database import engine
from backend.db.models import Base


# Initiate Database
def init_db():
    Base.metadata.create_all(bind=engine)
    print("Database initialized successfully.")


if __name__ == "__main__":
    init_db()