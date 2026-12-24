from langgraph.checkpoint.postgres import PostgresSaver
from psycopg.conninfo import make_conninfo

from backend.core.config import settings


def open_checkpointer():

    conninfo = make_conninfo(
        host=settings.postgres_host,
        port=settings.postgres_port,
        dbname=settings.postgres_db,
        user=settings.postgres_user,
        password=settings.postgres_password,
        connect_timeout=5,
    )

    return PostgresSaver.from_conn_string(conninfo)


if __name__ == "__main__":

    with open_checkpointer() as saver:
        saver.setup()

    print("Checkpoint tables ready.")