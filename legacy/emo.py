"""
emo.py — Standalone Emotion Detection Dev/Test Script
======================================================
This script is a STANDALONE diagnostic tool for testing DeepFace emotion
detection in isolation. It is NOT integrated into the web app.

In the web application (main.py), real-time emotion detection is handled by:
  - Endpoint : POST /api/analyze-frame
  - Mechanism : The frontend (app.js) captures webcam frames every 2.5 seconds
                as base64 JPEG and POSTs them here. DeepFace analyzes them inline
                and the results are stored in session_emotions[username].
  - Final agg : At evaluation time (/api/evaluate-interview), the Counter of
                all detected emotions is computed to find the dominant emotion.

Running emo.py simultaneously with the web app will CONFLICT with the webcam
(cv2.VideoCapture(0)) since both try to acquire the same camera device.

Usage (for testing only):
  python emo.py       — Opens a live webcam window, press 'q' to quit.
"""
from deepface import DeepFace
import cv2
from collections import Counter


# Initialize webcam
cap = cv2.VideoCapture(0)  # Use 0 for the default camera

if not cap.isOpened():
    print("Error: Could not open the webcam.")
    exit()

print("Press 'q' to quit the program.")

# Dictionary to track emotion occurrences
emotion_count = Counter()

while True:
    ret, frame = cap.read()  # Capture frame-by-frame
    if not ret:
        print("Error: Could not read frame.")
        break

    try:
        # Analyze the current frame for emotions using MTCNN
        results = DeepFace.analyze(
            frame,
            actions=['emotion'],
            detector_backend='mtcnn',  # Use MTCNN for face detection
            enforce_detection=False  # Allow analysis even if no face is detected
        )

        # If results is a list, process the first result
        if isinstance(results, list):
            result = results[0]  # Take the first face detected
        else:
            result = results  # Single face detected

        # Get the dominant emotion
        dominant_emotion = result.get('dominant_emotion', 'Unknown')

        # Add the detected emotion to the counter
        if dominant_emotion != 'Unknown':
            emotion_count[dominant_emotion] += 1

        # Display the emotion on the frame
        font = cv2.FONT_HERSHEY_SIMPLEX
        cv2.putText(frame, f"Emotion: {dominant_emotion}", (50, 50), font, 1, (0, 255, 0), 2, cv2.LINE_AA)
    except Exception as e:
        print(f"Error analyzing frame: {e}")

    # Display the frame
    cv2.imshow('Real-Time Emotion Detection', frame)

    # Break the loop if 'q' is pressed
    if cv2.waitKey(1) & 0xFF == ord('q'):
        break

# Release the webcam and close OpenCV windows
cap.release()
cv2.destroyAllWindows()

# Print the emotion with the maximum count
if emotion_count:
    most_common_emotion, count = emotion_count.most_common(1)[0]
    print(f"The most common emotion detected was '{most_common_emotion}'")
else:
    print("No emotions were detected.")
