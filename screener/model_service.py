"""Loads the trained ensemble and turns satellite features into age-class probabilities."""
from pathlib import Path

import joblib
import numpy as np

MODEL_DIR = Path(__file__).resolve().parent.parent / "models"
CITIES = ("madrid", "amsterdam")


class ModelService:
    def __init__(self, model_dir=MODEL_DIR):
        path = Path(model_dir) / "ensemble.joblib"
        if not path.exists():
            raise FileNotFoundError(
                f"{path} not found. Run `python train_models.py` first (see README).")
        bundle = joblib.load(path)
        self.feature_names = list(bundle["feature_names"])
        self.classes = np.asarray(bundle["classes"])
        self.models = {"madrid": bundle["madrid"], "amsterdam": bundle["amsterdam"]}
        self.pixels = {}
        for city in CITIES:
            z = np.load(Path(model_dir) / f"pixels_{city}.npz")
            px, py = z["px"], z["py"]
            self.pixels[city] = dict(
                X=z["X"].astype(np.float64), y=z["y"].astype(int),
                gx=(px - px.min()).astype(np.int32), gy=(py - py.min()).astype(np.int32),
                px=px, py=py)
        # predictions for every known pixel, used to colour the map
        self.map_proba = {city: self.predict_proba(city, self.pixels[city]["X"]) for city in CITIES}
        self.support = set(int(i) for i in self.models["amsterdam"]["support"])

    # ── prediction ─────────────────────────────────────────────────────────
    def predict_proba(self, city, X_raw):
        """Ensemble probabilities for raw (unscaled) features, shape (n, 4).

        Madrid (training city): average of gradient boosting and the neural network.
        Amsterdam (adapted city): average of the fine-tuned gradient boosting, the fine-tuned neural
        network and the Amsterdam class prototypes.
        """
        if city not in self.models:
            raise ValueError(f"Unknown city '{city}'. Choose one of: {', '.join(CITIES)}.")
        m = self.models[city]
        Xs = m["scaler"].transform(np.atleast_2d(X_raw))
        parts = [m["gb"].predict_proba(Xs), m["mlp"].predict_proba(Xs)]
        if city == "amsterdam":
            d = np.linalg.norm(Xs[:, None, :] - m["prototypes"][None, :, :], axis=2)
            z = np.exp(-(d - d.min(axis=1, keepdims=True)))
            parts.append(z / z.sum(axis=1, keepdims=True))
        return np.mean(parts, axis=0)

    def pixel(self, city, index):
        p = self.pixels[city]
        if not 0 <= index < len(p["y"]):
            raise IndexError(f"Pixel {index} does not exist in {city} (0 to {len(p['y']) - 1}).")
        return dict(index=index, px=int(p["px"][index]), py=int(p["py"][index]),
                    recorded_class=int(p["y"][index]), proba=self.map_proba[city][index],
                    labelled=(city == "amsterdam" and index in self.support))

    def map_data(self, city):
        p = self.pixels[city]
        pred = self.classes[self.map_proba[city].argmax(axis=1)]
        return dict(w=int(p["gx"].max()) + 1, h=int(p["gy"].max()) + 1,
                    gx=p["gx"].tolist(), gy=p["gy"].tolist(), pred=pred.astype(int).tolist())

    def check_columns(self, columns):
        missing = [f for f in self.feature_names if f not in columns]
        return missing
