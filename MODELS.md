# Hailo models

All models run on the **Hailo-8** (26 TOPS, HailoRT 4.23) in the CM5. Only one model can use the chip at a
time, so only one stream script can run at once. Starting a second one fails with `HAILO_OUT_OF_PHYSICAL_DEVICES`.

Models live in two places:

- `~/vision/models/`: models downloaded from the Hailo Model Zoo for this project (Hailo-8 builds, zoo v2.17 unless noted).
- `/usr/share/hailo-models/`: models installed by the Raspberry Pi `hailo-all` package.

Check any model's inputs and outputs with `hailortcli parse-hef <file>.hef`.

## In use

Camera priority: **Panasonic AW-E600 (main)**, then Sony SNC-RZ30N (kept), then Pi Camera Module 3 (later, not set up yet).

| Task | Model | Input | Panasonic script → stream path | Sony script → stream path | Notes |
|---|---|---|---|---|---|
| Person + face detection | `models/yolov5s_personface_h8.hef` (zoo v2.11) | 640×640 | `aw_personface_stream.py` → `/aw-personface` | `sony_personface_stream.py` → `/personface` | ~380 fps on the Hailo. NMS runs on the chip. Verified on the Panasonic. |
| Person follow (PTZ) | `models/yolov5s_personface_h8.hef` | 640×640 | (none, the Panasonic has no pan/tilt head) | `sony_follow_stream.py` → `/follow` | Moves the Sony camera to keep a person in frame. |
| Pose (17 keypoints) | `/usr/share/hailo-models/yolov8s_pose_h8.hef` | 640×640 | `aw_pose_stream.py` → `/aw-pose` | `sony_pose_stream.py` → `/pose` | Verified on the Panasonic. |
| Object detection (80 COCO classes) | `/usr/share/hailo-models/yolov8s_h8.hef` | 640×640 | `aw_detect_stream.py` → `/aw-detect` | (none) | |
| Instance segmentation, YOLOv5 | `models/yolov5m_seg_h8.hef` | 640×640 | `aw_seg_stream.py` → `/aw-seg` | `sony_seg_stream.py` → `/seg` | ~35 fps on the Hailo. |
| Instance segmentation, YOLOv8 | `models/yolov8m_seg_h8.hef` | 640×640 | `aw_seg8_stream.py` → `/aw-seg8` | `sony_seg8_stream.py` → `/seg8` | ~25 fps on the Hailo. Decoding in `hailo_yolov8seg.py`. |
| Image classification (1000 ImageNet classes) | `models/resnet_v1_50_h8.hef` | 224×224 | `aw_classify_stream.py` → `/aw-classify` | `sony_classify_stream.py` → `/classify` | Labels in `imagenet.txt`. |
| Depth estimation | `models/fast_depth_h8.hef` | 224×224 | `aw_depth_stream.py` → `/aw-depth` | `sony_depth_stream.py` → `/depth` | Relative depth only (near or far), not metres. |
| Low-light brightening | `models/zero_dce_h8.hef` | 600×400 | `aw_lowlight_stream.py` → `/aw-lowlight` | `sony_lowlight_stream.py` → `/lowlight` | Also optional in the seg8 scripts (`ENHANCE`, off by default: in a lit room it lowered accuracy). |

Panasonic scripts not marked as verified compile, but have not yet been run on the Hailo. View any stream at
`http://192.168.1.18:8889/<path>`.

### Pi Camera Module 3 (old, not current)

The first test scripts, made with the Pi camera, are in `~/vision/picam/`. They stream to `/cam`.

| Script | Model |
|---|---|
| `picam/picam_detect_stream.py` | `/usr/share/hailo-models/yolov8s_h8.hef` |
| `picam/picam_face_stream.py` | `/usr/share/hailo-models/scrfd_2.5g_h8l.hef` (faces with 5 landmarks) |
| `picam/picam_personface_stream.py` | `models/yolov5s_personface_h8.hef` |

## Downloaded but not used

| Model | Input | What it does | Why it is not used |
|---|---|---|---|
| `models/yolov5l_seg_h8.hef` | 640×640 | YOLOv5 large segmentation | Slower than `yolov5m_seg` (~17 fps). To try it, change `MODEL` in `*_seg_stream.py`. |
| `models/scdepthv3_h8.hef` | 320×256 | Depth estimation, higher quality than fast_depth | Not wired into a script yet. |
| `models/stdc1_h8.hef` | 1920×1024 | Semantic segmentation (Cityscapes: road, car, building, …) | Trained on street scenes, which don't suit this project. Skipped for now. |

## Also installed in `/usr/share/hailo-models/`

The file suffix says which chip a build is for:

- `_h8`: Hailo-8, the best fit.
- `_h8l`: Hailo-8L. These also run on the Hailo-8, but more slowly.
- `_h10`: Hailo-10. These **don't run** on this chip.

| Model | Builds | What it does |
|---|---|---|
| `yolov5n_seg` | h8, h8l_mz, h10 | YOLOv5 nano segmentation, ~120 fps but weakest. Alternative for `*_seg_stream.py`. |
| `yolov5s_personface` | h8l | Person and face detection, ~6× slower here than the h8 build in `models/`. |
| `yolov6n` | h8, h8l | Small, fast object detection. |
| `yolov8s` | h8, h8l | Object detection (in use). |
| `yolov8s_pose` | h8, h8l_pi, h10 | Pose (h8 in use). |
| `yolox_s_leaky` | h8l_rpi | Object detection. |
| `scrfd_2.5g` | h8l | Face detection with landmarks (Pi camera `picam_face_stream.py`). |
| `resnet_v1_50` | h8l, h10 | Classification (the h8 build in `models/` is used instead). |
| `yolov8m`, `yolov8m_pose`, `yolov11m` | h10 only | Can't be used on the Hailo-8. |

More Hailo-8 models: [Hailo Model Zoo](https://github.com/hailo-ai/hailo_model_zoo) (use builds that match HailoRT 4.23,
i.e. zoo v2.17).

## Ideas: facial expression (not downloaded, 2026-12-08)

The Hailo Model Zoo has **no** facial expression or emotion model for the Hailo-8. These are the closest options, all available as compiled Hailo-8 builds:

| Option | Model | What it gives | Notes |
|---|---|---|---|
| 1. Face attributes | `face_attr_resnet_v1_18` | CelebA attributes, probably including "Smiling" and "Mouth slightly open" | Very fast (~3100 fps). The zoo page doesn't list the outputs, so check them first. Smile/no-smile only, not emotions. |
| 2. Face landmarks (recommended) | `face_landmarks_lite` (MediaPipe, 192×192) or `tddfa_mobilenet_v1` (3DDFA, 120×120) | Points on the face. From them, measure mouth opening, smile width, eyebrow height and eye closing, and use those numbers to drive effects. | Most reliable signal for projection, and good for singers (mouth opening). Needs face crops from `yolov5s_personface` or `scrfd`. |
| 3. CPU emotion classifier | A small ONNX facial-expression model (~7 emotions) run on face crops | Happy, sad, angry and so on | Not Hailo. Often unreliable in dim or coloured stage light. |

Idea for use: change the trail colour on a smile, or start a glitch when a singer opens their mouth wide.

Use builds that match HailoRT 4.23 (zoo v2.17): the compiled files are under `https://hailo-model-zoo.s3.eu-west-2.amazonaws.com/ModelZoo/Compiled/<version>/hailo8/<model>.hef`. The zoo lists were read at v2.20. Model lists: `docs/public_models/HAILO8/` in the zoo repo (`HAILO8_face_attribute.rst`, `HAILO8_facial_landmark_detection.rst`).
