from typing import Annotated
from pydantic import StringConstraints

AwemeId = Annotated[str, StringConstraints(min_length=1)]
