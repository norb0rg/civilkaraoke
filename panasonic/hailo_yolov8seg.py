"""
YOLOv8 instance segmentation post-processing for Hailo-8 model-zoo HEFs.

Taken from Hailo's official example (MIT License, Copyright (c) 2023 Hailo):
  https://github.com/hailo-ai/Hailo-Application-Code-Examples
  runtime/python/instance_segmentation/post_process/postprocessing.py
  runtime/python/instance_segmentation/config.json  ("v8" section)

Changes from the original, so it runs without the rest of their app:
  - their compiled Cython NMS is replaced by OpenCV's cv2.dnn.NMSBoxes
  - scipy's expit is replaced by the plain numpy sigmoid
  - decode() takes picamera2's Hailo output (no batch dimension) directly
Change for speed on the Pi (their code is written for scoring with a 0.001 threshold):
  - yolov8_seg_postprocess() drops positions whose best class score is below the
    threshold *before* decoding boxes, instead of decoding all 8400 and then filtering.
    Same detections, ~4x less decode time at a 0.4 threshold.
"""

import cv2
import numpy as np

# "v8" section of their config.json; thresholds are overridden by the caller.
CONFIG = {
    "anchors": {"strides": [8, 16, 32], "regression_length": 15},
    "input_shape": [640, 640],
    "mask_channels": 32,
    "classes": 80,
    "layers": [
        [1, 20, 20, "detection_output_channels"],
        [1, 20, 20, "classes"],
        [1, 20, 20, "mask_channels"],
        [1, 40, 40, "detection_output_channels"],
        [1, 40, 40, "classes"],
        [1, 40, 40, "mask_channels"],
        [1, 80, 80, "detection_output_channels"],
        [1, 80, 80, "classes"],
        [1, 80, 80, "mask_channels"],
        [1, 160, 160, "mask_channels"],
    ],
}


def decode(outputs, score_threshold, iou_threshold):
    """
    picamera2 Hailo output dict -> dict of
      detection_boxes   (N, 4) x0, y0, x1, y1 normalised 0..1 of the model input
      mask              (N, 640, 640) per-object mask probability in model input pixels
      detection_scores  (N,)
      detection_classes (N,)
    """
    raw = {k: np.asarray(v, dtype=np.float32)[np.newaxis] for k, v in outputs.items()}
    cfg = dict(CONFIG, score_threshold=score_threshold, nms_iou_thresh=iou_threshold)
    return decode_and_postprocess(raw, cfg)


# ---- From Hailo's postprocessing.py ------------------------------------------

def _sigmoid(x):
    return 1 / (1 + np.exp(-x))


def _softmax(x):
    return np.exp(x) / np.expand_dims(np.sum(np.exp(x), axis=-1), axis=-1)


def _nms(dets, thresh):
    """Stand-in for their Cython nms(): dets is (n, 5) of x1, y1, x2, y2, score,
    already sorted by score; returns the indices to keep."""
    xywh = [[float(x1), float(y1), float(x2 - x1), float(y2 - y1)] for x1, y1, x2, y2, _ in dets]
    keep = cv2.dnn.NMSBoxes(xywh, dets[:, 4].tolist(), 0.0, float(thresh))
    return np.array(keep, dtype=int).reshape(-1)


def non_max_suppression(prediction, conf_thres=0.25, iou_thres=0.45, max_det=300, nm=32, multi_label=True):
    nc = prediction.shape[2] - nm - 5  # number of classes
    xc = prediction[..., 4] > conf_thres  # candidates

    max_wh = 7680  # (pixels) maximum box width and height
    mi = 5 + nc  # mask start index
    output = []
    for xi, x in enumerate(prediction):  # image index, image inference
        x = x[xc[xi]]  # confidence
        # If none remain process next image
        if not x.shape[0]:
            output.append(
                {
                    "detection_boxes": np.zeros((0, 4)),
                    "mask": np.zeros((0, 32)),
                    "detection_classes": np.zeros((0, 80)),
                    "detection_scores": np.zeros((0, 80)),
                }
            )
            continue

        # Confidence = Objectness X Class Score
        x[:, 5:] *= x[:, 4:5]

        # (center_x, center_y, width, height) to (x1, y1, x2, y2)
        boxes = xywh2xyxy(x[:, :4])
        mask = x[:, mi:]

        multi_label &= nc > 1
        if not multi_label:
            conf = np.expand_dims(x[:, 5:mi].max(1), 1)
            j = np.expand_dims(x[:, 5:mi].argmax(1), 1).astype(np.float32)

            keep = np.squeeze(conf, 1) > conf_thres
            x = np.concatenate((boxes, conf, j, mask), 1)[keep]
        else:
            i, j = (x[:, 5:mi] > conf_thres).nonzero()
            x = np.concatenate((boxes[i], x[i, 5 + j, None], j[:, None].astype(np.float32), mask[i]), 1)

        # sort by confidence
        x = x[x[:, 4].argsort()[::-1]]

        # per-class NMS
        cls_shift = x[:, 5:6] * max_wh
        boxes = x[:, :4] + cls_shift
        conf = x[:, 4:5]
        preds = np.hstack([boxes.astype(np.float32), conf.astype(np.float32)])
        keep = _nms(preds, iou_thres)

        if keep.shape[0] > max_det:
            keep = keep[:max_det]

        out = x[keep]
        scores = out[:, 4]
        classes = out[:, 5]
        boxes = out[:, :4]
        masks = out[:, 6:]

        out = {"detection_boxes": boxes, "mask": masks, "detection_classes": classes, "detection_scores": scores}

        output.append(out)

    return output


def xywh2xyxy(x):
    y = np.copy(x)
    y[:, 0] = x[:, 0] - x[:, 2] / 2
    y[:, 1] = x[:, 1] - x[:, 3] / 2
    y[:, 2] = x[:, 0] + x[:, 2] / 2
    y[:, 3] = x[:, 1] + x[:, 3] / 2
    return y


def _yolov8_decoding(raw_boxes, strides, image_dims, reg_max, keep=None):
    # keep (added): bool mask over all positions of all strides; only those are decoded.
    boxes = None
    offset = 0
    for box_distribute, stride in zip(raw_boxes, strides):
        # create grid
        shape = [int(x / stride) for x in image_dims]
        grid_x = np.arange(shape[1]) + 0.5
        grid_y = np.arange(shape[0]) + 0.5
        grid_x, grid_y = np.meshgrid(grid_x, grid_y)
        ct_row = grid_y.flatten() * stride
        ct_col = grid_x.flatten() * stride
        center = np.stack((ct_col, ct_row, ct_col, ct_row), axis=1)

        # box distribution to distance
        reg_range = np.arange(reg_max + 1)
        box_distribute = np.reshape(
            box_distribute, (-1, box_distribute.shape[1] * box_distribute.shape[2], 4, reg_max + 1)
        )
        if keep is not None:
            k = keep[offset:offset + center.shape[0]]
            offset += center.shape[0]
            center, box_distribute = center[k], box_distribute[:, k]
        box_distance = _softmax(box_distribute)
        box_distance = box_distance * np.reshape(reg_range, (1, 1, 1, -1))
        box_distance = np.sum(box_distance, axis=-1)
        box_distance = box_distance * stride

        # decode box
        box_distance = np.concatenate([box_distance[:, :, :2] * (-1), box_distance[:, :, 2:]], axis=-1)
        decode_box = np.expand_dims(center, axis=0) + box_distance

        xmin = decode_box[:, :, 0]
        ymin = decode_box[:, :, 1]
        xmax = decode_box[:, :, 2]
        ymax = decode_box[:, :, 3]
        decode_box = np.transpose([xmin, ymin, xmax, ymax], [1, 2, 0])

        xywh_box = np.transpose([(xmin + xmax) / 2, (ymin + ymax) / 2, xmax - xmin, ymax - ymin], [1, 2, 0])
        boxes = xywh_box if boxes is None else np.concatenate([boxes, xywh_box], axis=1)
    return boxes


def yolov8_seg_postprocess(endnodes, device_pre_post_layers=None, **kwargs):
    num_classes = kwargs["classes"]
    strides = kwargs["anchors"]["strides"][::-1]
    image_dims = tuple(kwargs["input_shape"])
    reg_max = kwargs["anchors"]["regression_length"]
    raw_boxes = endnodes[:7:3]
    scores = [np.reshape(s, (-1, s.shape[1] * s.shape[2], num_classes)) for s in endnodes[1:8:3]]
    scores = np.concatenate(scores, axis=1)
    outputs = []

    score_thres = kwargs["score_threshold"]
    # Added: only positions where some class beats the threshold (in any image of the batch).
    keep = (scores.max(axis=-1) > score_thres).any(axis=0)
    scores = scores[:, keep]

    decoded_boxes = _yolov8_decoding(raw_boxes, strides, image_dims, reg_max, keep)

    iou_thres = kwargs["nms_iou_thresh"]
    proto_data = endnodes[9]
    batch_size, _, _, n_masks = proto_data.shape

    # add objectness=1 for working with yolov5_nms
    fake_objectness = np.ones((scores.shape[0], scores.shape[1], 1))
    scores_obj = np.concatenate([fake_objectness, scores], axis=-1)

    coeffs = [np.reshape(c, (-1, c.shape[1] * c.shape[2], n_masks)) for c in endnodes[2:9:3]]
    coeffs = np.concatenate(coeffs, axis=1)[:, keep]

    # re-arrange predictions for yolov5_nms
    predictions = np.concatenate([decoded_boxes, scores_obj, coeffs], axis=2)
    nms_res = non_max_suppression(predictions, conf_thres=score_thres, iou_thres=iou_thres, multi_label=True)

    outputs = []

    for b in range(batch_size):
        protos = proto_data[b]
        protos = protos.astype(np.float32, copy=False)
        masks_in = nms_res[b]["mask"].astype(np.float32, copy=False)
        masks = process_mask_optimized(protos, masks_in, nms_res[b]["detection_boxes"], image_dims)
        output = {}
        output["detection_boxes"] = np.array(nms_res[b]["detection_boxes"]) / np.tile(image_dims, 2)
        output["mask"] = masks
        output["detection_scores"] = np.array(nms_res[b]["detection_scores"])
        output["detection_classes"] = np.array(nms_res[b]["detection_classes"]).astype(int)
        outputs.append(output)

    return outputs


def decode_and_postprocess(raw_detections, arch_cfg):
    layers = arch_cfg["layers"]
    mask_channels = arch_cfg["mask_channels"]
    raw_detections_keys = list(raw_detections.keys())
    layer_from_shape = {raw_detections[key].shape: key for key in raw_detections_keys}

    def resolve_shape(layer):
        b, h, w, c_tag = layer
        if c_tag == "mask_channels":
            c = mask_channels
        elif c_tag == "detection_output_channels":
            c = (arch_cfg["anchors"]["regression_length"] + 1) * 4
        elif c_tag == "classes":
            c = arch_cfg["classes"]
        else:
            raise ValueError(f"Unsupported channel tag: {c_tag}")
        return (b, h, w, c)

    # Build endnodes based on resolved layer shapes
    endnodes = [raw_detections[layer_from_shape[resolve_shape(layer)]] for layer in layers]
    return yolov8_seg_postprocess(endnodes, **arch_cfg)[0]


def process_mask_optimized(protos, masks_in, bboxes, shape, upsample=True, downsample=False):
    mh, mw, c = protos.shape
    ih, iw = shape

    # Matrix multiplication (N, 32) x (32, 160*160) -> (N, 160*160)
    protos_flat = protos.reshape(-1, c).T  # (32, H*W)
    masks = masks_in @ protos_flat  # (N, H*W)
    masks = _sigmoid(masks).reshape(-1, mh, mw)  # (N, H, W)

    # Downsample-based crop
    bboxes = bboxes.copy()
    if downsample:
        bboxes[:, [0, 2]] *= mw / iw
        bboxes[:, [1, 3]] *= mh / ih
        masks = crop_mask_roi_vectorized(masks, bboxes)

    # Resize
    if upsample:
        masks = fast_resize_masks(masks, (ih, iw))

    # Final crop if not downsample
    if not downsample:
        masks = crop_mask_roi_vectorized(masks, bboxes)

    return masks


def crop_mask_roi_vectorized(masks, boxes):
    N, H, W = masks.shape
    output = np.zeros_like(masks)

    boxes = np.round(boxes).astype(int)
    boxes[:, [0, 2]] = np.clip(boxes[:, [0, 2]], 0, W - 1)
    boxes[:, [1, 3]] = np.clip(boxes[:, [1, 3]], 0, H - 1)

    for i in range(N):
        x1, y1, x2, y2 = boxes[i]
        output[i, y1:y2, x1:x2] = masks[i, y1:y2, x1:x2]

    return output


def fast_resize_masks(masks, out_shape):
    ih, iw = out_shape
    resized = np.empty((masks.shape[0], ih, iw), dtype=np.float32)
    for i in range(masks.shape[0]):
        resized[i] = cv2.resize(masks[i], (iw, ih), interpolation=cv2.INTER_LINEAR)
    return resized
