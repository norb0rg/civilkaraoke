# Stage plan: Source videos in their own shape, with the camera layer on top

Written 2026-12-14. Decided with the user; built in steps. To go back to how it was before this rebuild:

    cd ~/vision && git log --oneline        # find the commit "Before the stage rebuild"
    git checkout before-stage -- .           # or: git reset --hard before-stage (drops later commits)

The tag `before-stage` marks that commit. ~/vision/chimera is not in Git; it is only touched in step 5.

## Goal

- The projector shows a video from the Source box in its own shape (16:9, 4:3, anything) and as sharp as the projector allows,
  with the camera layer on top: you, your trail and Chimera, transparent elsewhere.
- The dashboard preview shows the same picture, in the same layout, only with less detail.
- Little processor time: the Pi has no hardware video encoder, so nothing is encoded live at a large size.

## Facts this rests on (measured 2026-12-14)

- Projector: InFocus 1112D, its own picture is 1280x800 (16:10). It accepts 1080p but shrinks it, so 1280x720 is the
  biggest useful size for a 16:9 video.
- Camera: Panasonic AW-E600, NTSC through the USB-Live2: 720x480, cropped to 704x474. It is 4:3 with non-square pixels:
  shown as 704x474 square pixels, people look about 11 % too wide. The layout shows it at 4:3.
- The Pi 5 decodes HEVC in hardware (rpi-hevc-dec, GStreamer v4l2slh265dec), H.264 only in software.
- CPU, all 4 cores = 100 %, camera feed alone 7.5 %:
  - 1280x720 HEVC on the projector, hardware: +0.5 % (25 fps, 0 dropped)
  - the same next to Trail (Trail alone 46 %): +1.5 %; 1280x720 H.264 in software instead: +19 %
  - HEVC video + Trail's stream mixed by the graphics chip (glvideomixer): +9.5 % over Trail, 25 fps, 0 dropped
  - a stream-ready video sent as it is (no decoding or encoding): about +1 %

## Layout (the same rules for the projector and the preview)

    canvas: the projector, 1280x800 (the preview: the same shape, smaller)
    video layer:  the Source video, fitted whole, centred (16:9 -> 1280x720 with bars above and below)
    camera layer: 4:3, the full height, centred: the effect's picture, transparent where it is not you or your trail

Without a Source video the bottom layer is black and the camera layer is the effect as today (opaque).

## Pieces

1. Streaming versions (`source/streaming.py`), from the untouched originals in ~/Videos, kept in ~/Videos/streaming:
   - `<name>.hevc`: 1280x800 at most, its own shape, HEVC as a bare stream (loops endlessly), for the projector (hardware)
   - `<name>.mp4`: 704 wide, its own shape, H.264 baseline without B-frames, sent as it is to /aw-source for the preview
     (replaces today's 704x474 crop)
2. Camera layer with transparency. A video stream has no transparency, so a layer stream carries it packed:
   the picture on the left half, its transparency as grey on the right half (1408x474). Trail sends this while a Source
   video plays, instead of drawing the video into its own picture (no more decoding /aw-source in Trail).
3. Stage: the projector window (`stage/stage.py`, GStreamer): the HEVC video (looped, hardware) + the layer stream, unpacked
   and laid over by the graphics chip, full screen. Replaces the ffplay projector window while a Source video plays.
4. Preview: the dashboard draws the same layout (WebGL): /aw-source video + the layer stream, unpacked the same way.
5. Chimera as a layer with transparency too, then the VHS look (on the camera layer first; on the whole picture later, on the
   graphics chip).
6. Video trail becomes unnecessary (Trail over a Source video does the same) and is removed after asking.

## Order of building

1. Save to Git (tag before-stage) - this plan.
2. Streaming versions in both sizes; Source sends the preview version.
3. Trail's layer stream.
4. Stage on the projector.
5. Preview in the dashboard.
6. Chimera, VHS look. (Video trail: removed 2026-12-14; Blocked, Body swap and Mosh person also lie over the video, as a layer.)

Tests after each step: compile and one short start check (the user tests later).
