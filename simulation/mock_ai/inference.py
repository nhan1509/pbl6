class MockInference:
    def predict(self, image: bytes) -> dict:
        if not image:
            raise ValueError("AI_FAILED")
        return {"label": "SIMULATED", "confidence": 1.0, "model_version": "mock"}
