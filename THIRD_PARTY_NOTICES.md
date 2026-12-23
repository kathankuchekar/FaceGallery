# FaceGallery third-party notices

FaceGallery's original code is available under the MIT license. See LICENSE in the repository or FaceGallery-LICENSE.txt under Notices in the Windows installation. Third-party software and models retain their own licenses. The installer includes a license inventory and texts under Notices. Preserve these notices when distributing copies.

## Model artifacts

OpenCV Zoo revision `48b10fa505aeb51fbd127fc60a5c660040e823b7` identifies both upstream directories.

- [YuNet](https://github.com/opencv/opencv_zoo/tree/48b10fa505aeb51fbd127fc60a5c660040e823b7/models/face_detection_yunet) lists MIT for all files in the directory. Copyright 2020 Shiqi Yu. See `YuNet-LICENSE.txt` for `face_detection_yunet_2023mar.onnx`.
- [SFace](https://github.com/opencv/opencv_zoo/tree/48b10fa505aeb51fbd127fc60a5c660040e823b7/models/face_recognition_sface) lists Apache 2.0 for all files in the directory. See `SFace-LICENSE.txt` for `face_recognition_sface_2021dec.onnx`.

The exact model digests and preprocessing specifications accompany the models in the backend resources. No sample portraits are distributed.

## Runtime and assets

The packaged runtime includes CPython, Tcl/Tk, OpenCV, Pillow, NumPy, SciPy, scikit-learn, SQLite and the FastAPI stack. Preserve wheel third-party notices, including native math and codec libraries. The packaging tool is PyInstaller. The frontend uses React, Tauri, Geist, Lucide and the dependencies in the lockfiles. The Windows installer uses NSIS and Microsoft's WebView2 Evergreen runtime. The runtime has separate Microsoft terms.

The build inventory is an aid to review. Check transitive native binaries, PyInstaller bootloader terms, third-party codec obligations, WebView2 redistribution, icons, fonts and components with missing license text before publication.
