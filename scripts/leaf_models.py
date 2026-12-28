"""Allowed ONNX filenames for the web application, in default order."""
MODELS = ("A00_int8_640ct.onnx", "B02_int8_256.onnx")
ID = r"[0-9]{8}-[0-9]{6}-[0-9]{6}-[a-f0-9]{8}"
FOLDERS = (
    "Bacterial_spot", "Early_blight", "Late_blight", "Leaf_Mold",
    "Septoria_leaf_spot", "Spider_mites Two-spotted_spider_mite",
    "Target_Spot", "Tomato_Yellow_Leaf_Curl_Virus", "Tomato_healthy", "Tomato_mosaic_virus",
)
LABELS = tuple(name.replace("Tomato_healthy", "Tomato__healthy") for name in FOLDERS)
