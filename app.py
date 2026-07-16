import os
os.environ['TF_CPP_MIN_LOG_LEVEL'] = '3'
import warnings
warnings.filterwarnings("ignore")

import cv2
import numpy as np
import time
import threading
from flask import Flask, render_template, Response, jsonify
import pyautogui
pyautogui.FAILSAFE = False
pyautogui.PAUSE = 0
import screen_brightness_control as sbc
from ctypes import cast, POINTER
from comtypes import CLSCTX_ALL
from pycaw.pycaw import AudioUtilities, IAudioEndpointVolume

from hand_tracking import HandDetector

app = Flask(__name__)

# Global state to pass to frontend
state = {
    "mode": "Initializing",
    "volume": 0,
    "brightness": 0,
    "fps": 0
}

# Volume setup
devices = AudioUtilities.GetSpeakers()
volume_control = devices.EndpointVolume
volMin, volMax = volume_control.GetVolumeRange()[:2]

detector = HandDetector()

# State variables for logic
smooth_val = 0
last_action_time = 0

def generate_frames():
    global state, smooth_val, last_action_time
    import comtypes
    comtypes.CoInitialize()
    cap = cv2.VideoCapture(0)
    
    try:
        current_brightness = sbc.get_brightness(display=0)[0]
    except:
        current_brightness = 50
    state["brightness"] = current_brightness

    pTime = 0
    screen_w, screen_h = pyautogui.size()

    while True:
        success, img = cap.read()
        if not success:
            break
            
        # Flip image for mirror effect
        img = cv2.flip(img, 1)
        
        img = detector.find_hands(img)
        lmList = detector.find_position(img)
        
        mode = "Idle"
        val_pct = 0

        if len(lmList) != 0:
            x1, y1 = lmList[4][1:] # Thumb
            x2, y2 = lmList[8][1:] # Index
            
            length = np.hypot(x2 - x1, y2 - y1)
            val_pct = np.interp(length, [20, 200], [0, 100])
            
            # Count fingers up (Y goes down on screen)
            fingers = []
            fingers.append(1 if lmList[8][2] < lmList[6][2] else 0)   # Index
            fingers.append(1 if lmList[12][2] < lmList[10][2] else 0) # Middle
            fingers.append(1 if lmList[16][2] < lmList[14][2] else 0) # Ring
            fingers.append(1 if lmList[20][2] < lmList[18][2] else 0) # Pinky
            
            totalFingers = fingers.count(1)

            if totalFingers == 0:
                mode = "Media Play/Pause"
            elif totalFingers == 1:
                mode = "Volume"
            elif totalFingers == 2:
                mode = "Mouse Control"
            elif totalFingers == 3:
                mode = "Brightness"
            elif totalFingers == 4:
                mode = "Scroll"

            if mode == "Media Play/Pause":
                if time.time() - last_action_time > 1.5:
                    pyautogui.press("playpause")
                    last_action_time = time.time()
                    
            elif mode == "Volume":
                target = np.interp(length, [20, 200], [volMin, volMax])
                smooth_val += (target - smooth_val) * 0.2
                try:
                    volume_control.SetMasterVolumeLevel(smooth_val, None)
                    state["volume"] = int(val_pct)
                except Exception as e:
                    print(f"Volume Error: {e}")
                
            elif mode == "Mouse Control":
                h, w, _ = img.shape
                # Map active area to screen, avoid edges for failsafe
                mouse_x = int(np.interp(x2, [50, w-50], [5, screen_w - 5]))
                mouse_y = int(np.interp(y2, [50, h-50], [5, screen_h - 5]))
                
                try:
                    pyautogui.moveTo(mouse_x, mouse_y)
                except Exception as e:
                    print(f"Mouse Error: {e}")
                
                # Pinch to click
                if length < 30:
                    cv2.circle(img, (x1, y1), 15, (0, 255, 0), cv2.FILLED)
                    if time.time() - last_action_time > 0.5:
                        pyautogui.click()
                        last_action_time = time.time()
                
            elif mode == "Brightness":
                try:
                    new_val = int(val_pct)
                    if abs(current_brightness - new_val) > 5:
                        sbc.set_brightness(new_val)
                        current_brightness = new_val
                    state["brightness"] = current_brightness
                except Exception:
                    pass
                    
            elif mode == "Scroll":
                h, w, _ = img.shape
                scroll_val = np.interp(y2, [100, h-100], [60, -60])
                if abs(scroll_val) > 15:
                    pyautogui.scroll(int(scroll_val))

        cTime = time.time()
        fps = 1 / (cTime - pTime)
        pTime = cTime
        
        state["mode"] = mode
        state["fps"] = int(fps)

        ret, buffer = cv2.imencode('.jpg', img)
        frame = buffer.tobytes()
        yield (b'--frame\r\n'
               b'Content-Type: image/jpeg\r\n\r\n' + frame + b'\r\n')

@app.route('/')
def index():
    return render_template('index.html')

@app.route('/video_feed')
def video_feed():
    return Response(generate_frames(), mimetype='multipart/x-mixed-replace; boundary=frame')

@app.route('/metrics')
def metrics():
    return jsonify(state)

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5000, threaded=True)