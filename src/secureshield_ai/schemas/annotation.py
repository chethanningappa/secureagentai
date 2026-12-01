from pydantic import BaseModel


class Annotation(BaseModel):

    text: str

    entities: list