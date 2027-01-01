import os
import torch
import numpy as np
import librosa
from pydub import AudioSegment


# Feature extraction function (40 MFCCs)
def features_extractor(file):
    try:
        audio, sample_rate = librosa.load(file, res_type="kaiser_fast")
    except Exception:
        audio, sample_rate = librosa.load(file)
    mfccs_features = librosa.feature.mfcc(y=audio, sr=sample_rate, n_mfcc=40)
    mfccs_scaled_features = np.mean(mfccs_features.T, axis=0)
    return mfccs_scaled_features


# PyTorch Audio Classification Model Architecture
class AudioClassificationModel(torch.nn.Module):
    def __init__(self, input_size=40, num_classes=2):
        super(AudioClassificationModel, self).__init__()
        self.fc1 = torch.nn.Linear(input_size, 64)
        self.dropout1 = torch.nn.Dropout(0.5)
        self.fc2 = torch.nn.Linear(64, 64)
        self.dropout2 = torch.nn.Dropout(0.5)
        self.output = torch.nn.Linear(64, num_classes)

    def forward(self, x):
        x = torch.relu(self.fc1(x))
        x = self.dropout1(x)
        x = torch.relu(self.fc2(x))
        x = self.dropout2(x)
        x = torch.softmax(self.output(x), dim=1)
        return x


class VoiceConfidencePredictor:
    def __init__(self, model_path="model/audio_classification_final.pth"):
        self.device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
        self.model_path = os.path.join(os.path.dirname(__file__), model_path)
        self.class_names = ["confident", "unconfident"]
        self.model = None
        self.load_model()

    def load_model(self):
        if os.path.exists(self.model_path):
            try:
                self.model = AudioClassificationModel(input_size=40, num_classes=2)
                self.model.load_state_dict(
                    torch.load(
                        self.model_path, map_location=self.device, weights_only=True
                    )
                )
                self.model = self.model.to(self.device)
                self.model.eval()
                print(
                    f"[VoiceConfidence] PyTorch model loaded successfully from '{self.model_path}'"
                )
            except Exception as e:
                print(f"[VoiceConfidence Warning] Error loading model: {e}")
                self.model = None
        else:
            print(
                f"[VoiceConfidence Warning] Model file not found at '{self.model_path}'"
            )

    def predict(self, audio_folder="uploads") -> dict:
        if not os.path.exists(audio_folder):
            return {
                "prediction": "unknown",
                "message": f"Audio folder '{audio_folder}' does not exist.",
            }

        audio_files = [
            f
            for f in os.listdir(audio_folder)
            if f.lower().endswith((".wav", ".mp3", ".m4a"))
        ]
        if not audio_files:
            return {
                "prediction": "unknown",
                "message": "No audio recordings found for analysis.",
            }

        try:
            combined_audio_path = os.path.join(audio_folder, "combined_audio_temp.wav")
            combined_audio = None

            for audio_file in audio_files:
                file_path = os.path.join(audio_folder, audio_file)
                if audio_file == "combined_audio_temp.wav":
                    continue
                try:
                    audio = AudioSegment.from_file(file_path)
                    if combined_audio is None:
                        combined_audio = audio
                    else:
                        combined_audio += audio
                except Exception as ex:
                    print(f"[VoiceConfidence] Skipped file {audio_file}: {ex}")

            if combined_audio is None:
                return {
                    "prediction": "unknown",
                    "message": "Could not read audio files.",
                }

            combined_audio.export(combined_audio_path, format="wav")

            # Extract MFCC features
            features = features_extractor(combined_audio_path)
            features_tensor = (
                torch.tensor(features, dtype=torch.float32).to(self.device).unsqueeze(0)
            )

            if self.model is not None:
                with torch.no_grad():
                    outputs = self.model(features_tensor)
                    probs = outputs[0].cpu().numpy()
                    predicted_idx = int(torch.argmax(outputs, dim=1).item())
                    predicted_label = self.class_names[predicted_idx]
                    confident_prob = float(probs[0])
                    unconfident_prob = float(probs[1])
            else:
                return {
                    "prediction": "unknown",
                    "message": "Voice weights unavailable.",
                }

            # Cleanup temp file
            if os.path.exists(combined_audio_path):
                try:
                    os.remove(combined_audio_path)
                except Exception:
                    pass

            return {
                "prediction": predicted_label,
                "confident_prob": round(confident_prob, 4),
                "unconfident_prob": round(unconfident_prob, 4),
                "message": f"Predicted voice confidence: {predicted_label.capitalize()}",
            }

        except Exception:
            return {"prediction": "unknown", "message": "Voice confidence unavailable."}


predictor_instance = VoiceConfidencePredictor()


def predict_voice_confidence(audio_folder="uploads") -> dict:
    return predictor_instance.predict(audio_folder=audio_folder)


if __name__ == "__main__":
    res = predict_voice_confidence("uploads")
    print("Test Voice Confidence Output:", res)
