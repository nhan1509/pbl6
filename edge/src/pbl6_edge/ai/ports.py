from typing import Mapping, Protocol


class DiseaseInference(Protocol):
    def predict(self, image: bytes) -> Mapping[str, object]: ...
