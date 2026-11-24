"""106-point eye and mouth measurements and a temporal action challenge."""
import secrets

import cv2
import numpy as np


class ExpressionLandmarks:
    def __init__(self, path):
        self.net = cv2.dnn.readNetFromONNX(
            np.frombuffer(path.read_bytes(), dtype=np.uint8)
        )

    def detect(self, frame, face):
        x, y, width, height = face[:4]
        scale = 192 / (1.5 * max(width, height))
        matrix = np.array([[scale, 0, 96 - (x + width / 2) * scale],
                           [0, scale, 96 - (y + height / 2) * scale]])
        crop = cv2.warpAffine(frame, matrix, (192, 192))
        # 2d106det includes input normalization in its graph.
        self.net.setInput(cv2.dnn.blobFromImage(crop, swapRB=True))
        points = (self.net.forward().reshape(106, 2) + 1) * 96
        inverse = cv2.invertAffineTransform(matrix)
        return cv2.transform(points[None], inverse)[0]


def expression_ratios(points):
    def eye_ratio(indices):
        eye = points[indices]
        width = np.linalg.norm(eye[0] - eye[3])
        if width < 5:
            return 0.0
        return float((np.linalg.norm(eye[1] - eye[5])
                      + np.linalg.norm(eye[2] - eye[4])) / (2 * width))

    left = eye_ratio([35, 41, 42, 39, 37, 36])
    right = eye_ratio([89, 95, 96, 93, 91, 90])
    width = np.linalg.norm(points[52] - points[61])
    mouth = float(np.linalg.norm(points[62] - points[60]) / max(width, 1))
    return left, right, mouth


class ExpressionChallenge:
    def __init__(self):
        self.reset()

    def reset(self):
        self.baseline = None
        self.samples = []
        self.since = None
        self.sequence = []
        self.step = 0
        self.phase = "target"
        self.hold_since = None
        self.frames = 0
        self.deadline = 0
        self.progress = 0
        self.detail = "等待睁眼、闭嘴的自然表情基准"

    def pause(self):
        self.hold_since = None
        self.frames = 0
        if self.baseline is None:
            self.samples.clear()
            self.since = None
        # An interrupted close/open cycle must be performed again.
        self.phase = "target"

    def update(self, points, now):
        ratios = expression_ratios(points)
        left, right, mouth = ratios
        if not np.isfinite(ratios).all():
            self.pause()
            return False, "请正对摄像头，保持眼睛和嘴部清晰"
        self.detail = f"眼睛开度 左 {left:.2f} / 右 {right:.2f} · 嘴部开度 {mouth:.2f}"

        if self.baseline is None:
            if min(left, right) < 0.15 or mouth > 0.18:
                self.pause()
                self.progress = 0
                return False, "请自然睁眼、闭嘴，正面保持一秒"
            if self.since is None:
                self.since = now
            self.samples.append(ratios)
            self.progress = min(100, int((now - self.since) * 100))
            if self.progress < 100 or len(self.samples) < 5:
                return False, "请自然睁眼、闭嘴，正在采集动作基准"
            self.baseline = np.median(self.samples, axis=0)
            self.sequence = ["blink", "mouth"]
            secrets.SystemRandom().shuffle(self.sequence)
            self.deadline = now + 15
            self.samples.clear()

        if now > self.deadline:
            self.reset()
            return False, "动作超时，请重新正面保持一秒"

        base_left, base_right, base_mouth = self.baseline
        closed = left < base_left * 0.65 and right < base_right * 0.65
        opened = left > base_left * 0.80 and right > base_right * 0.80
        mouth_target = max(0.25, base_mouth + 0.18)
        mouth_closed = mouth < base_mouth + 0.06
        target = self.sequence[self.step]

        if target == "blink":
            reached = closed if self.phase == "target" else opened
            instruction = "闭眼稍停，再睁开" if self.phase == "target" else "现在睁开双眼"
            self.progress = min(100, round(max(0, 1 - (left/base_left + right/base_right)/2) / .35 * 100))
            if self.phase == "return":
                self.progress = min(100, round(min(left/base_left, right/base_right) * 100))
        else:
            reached = mouth > mouth_target if self.phase == "target" else mouth_closed
            instruction = "张开嘴稍停，再闭上" if self.phase == "target" else "现在闭上嘴"
            self.progress = min(100, round(mouth / mouth_target * 100))
            if self.phase == "return":
                self.progress = 100 if mouth_closed else 0
        self.detail += f" · 张嘴目标 {mouth_target:.2f}" if target == "mouth" else " · 双眼均需完成开合"
        if reached:
            self.frames += 1
            if self.hold_since is None:
                self.hold_since = now
            if self.frames >= 2 and now - self.hold_since >= 0.12:
                self.hold_since = None
                self.frames = 0
                if self.phase == "target":
                    self.phase = "return"
                    return False, f"动作 {self.step + 1}/2 · 请{'睁开双眼' if target == 'blink' else '闭上嘴'}"
                self.step += 1
                self.phase = "target"
                self.deadline = now + 15
                if self.step == len(self.sequence):
                    self.progress = 100
                    return True, "眨眼与张嘴验证通过"
                return False, f"动作 2/2 · 请{'闭眼稍停再睁开' if self.sequence[self.step] == 'blink' else '张嘴稍停再闭上'}"
        else:
            self.hold_since = None
            self.frames = 0
        return False, f"动作 {self.step + 1}/2 · {instruction}"
