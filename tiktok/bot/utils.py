from typing import Generator, TypeVar

T = TypeVar("T")


def chunkize(lst: list[T], n: int) -> Generator[list[T], None, None]:
    for i in range(0, len(lst), n):
        yield lst[i:i + n]
