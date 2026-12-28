# Model nhận diện lá cà chua

- Artifact: `A00_int8_640ct.onnx` (YOLO26n, ONNX int8, 640×640, end-to-end output `[1,1000,6]`).
- Classes and version come from embedded ONNX metadata; do not duplicate a class list in code.
- Runtime: ONNX Runtime CPU, pinned in `edge/requirements-leaf-inference.txt`.
- Mission inference runs at each station right after the photo; photos without a result are retried when the run ends. Default confidence is 0.25.
- Detection boxes are converted back from letterbox coordinates to original 640×480 image pixels and sent as `xyxy` objects for the app's existing annotated-image widget.
- Checksum: `fce931abd2dd55f09710813d1082c82ee3d2fcb0993799524bf779d9d0727596`.

The model artifact is excluded from Git by `.gitignore`. Include it explicitly in device deployment releases; do not rely on source checkout alone.
