from rq import Worker

from app.core.logging import configure_logging
from app.jobs.queue import get_document_queue


def main() -> None:
    configure_logging()

    queue = get_document_queue()
    worker = Worker([queue], connection=queue.connection)
    worker.work()


if __name__ == "__main__":
    main()