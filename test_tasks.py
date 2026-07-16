import mediapipe as mp
from mediapipe.tasks import python
from mediapipe.tasks.python import vision
import cv2
import numpy as np

# Create an HandLandmarker object.
base_options = python.BaseOptions(model_asset_path='hand_landmarker.task')
options = vision.HandLandmarkerOptions(base_options=base_options,
                                       num_hands=1)
detector = vision.HandLandmarker.create_from_options(options)

# Load the input image.
image = np.zeros((480, 640, 3), dtype=np.uint8)
# create some fake hand just to run it
mp_image = mp.Image(image_format=mp.ImageFormat.SRGB, data=image)

# Detect hand landmarks from the input image.
detection_result = detector.detect(mp_image)
print(detection_result)
