"""
Train the models used by the Building Age Screener.

Run once after copying `preprocessed_data.pkl` (Notebook 3 output) into the `data/` folder:

    python train_models.py

It trains the best model from Notebook 4, the ensemble of gradient boosting, a neural network and
Amsterdam class prototypes, and saves everything the web app needs into `models/`.
"""
import copy
import pickle
import time
from pathlib import Path

import joblib
import numpy as np
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.neural_network import MLPClassifier
from sklearn.preprocessing import StandardScaler

ROOT       = Path(__file__).parent
DATA_PATH  = ROOT / "data" / "preprocessed_data.pkl"
MODEL_DIR  = ROOT / "models"
SEED       = 42
CLASSES    = np.array([1, 2, 3, 4])
N_PER_CLASS_AMSTERDAM = 200          # labelled Amsterdam pixels per class used to adapt the model
INDICATORS = ("has_early_data", "has_late_data")

STAGE1_GB  = dict(max_iter=300, learning_rate=0.1, class_weight="balanced", early_stopping=False, random_state=SEED)
STAGE1_MLP = dict(hidden_layer_sizes=(64, 32), alpha=1e-3, batch_size=256, learning_rate_init=1e-3,
                  max_iter=30, random_state=SEED)


def load_data(path):
    """Read the Notebook 3 output (original or revised version) and return raw, unscaled features."""
    with open(path, "rb") as f:
        data = pickle.load(f)
    if "X_amsterdam_raw" in data:                                   # revised Notebook 3
        names    = list(data["feature_names"])
        scaler   = data.get("scaler_madrid", data["scaler"])
        X_mad    = scaler.inverse_transform(data["X_madrid"])
        X_ams    = np.asarray(data["X_amsterdam_raw"], dtype=np.float64)
    else:                                                           # original Notebook 3
        keep     = [i for i, f in enumerate(data["feature_names"]) if f not in INDICATORS]
        names    = [data["feature_names"][i] for i in keep]
        X_mad    = data["scaler"].inverse_transform(data["X_madrid"])[:, keep]
        X_ams    = data["scaler"].inverse_transform(data["X_amsterdam"])[:, keep]
    return dict(names=names, X_madrid=X_mad, y_madrid=np.asarray(data["y_madrid"]).astype(int),
                X_amsterdam=X_ams, y_amsterdam=np.asarray(data["y_amsterdam"]).astype(int),
                ids_madrid=np.asarray(data["pixel_ids_madrid"]), ids_amsterdam=np.asarray(data["pixel_ids_amsterdam"]))


def balanced_oversample(X, y, rng):
    n_max = max((y == c).sum() for c in CLASSES)
    idx = np.concatenate([rng.choice(np.where(y == c)[0], n_max, replace=True) for c in CLASSES])
    return X[idx], y[idx]


def main():
    t0 = time.time()
    if not DATA_PATH.exists():
        raise SystemExit(f"Missing {DATA_PATH}. Copy preprocessed_data.pkl from your Google Drive "
                         f"(MyDrive/Datathon/preprocessed/) into the data/ folder, then run this again.")
    d = load_data(DATA_PATH)
    MODEL_DIR.mkdir(exist_ok=True)
    print(f"Loaded data: Madrid {d['X_madrid'].shape}, Amsterdam {d['X_amsterdam'].shape}")

    # ── Stage 1: train on all of Madrid ───────────────────────────────────────
    scaler_madrid = StandardScaler().fit(d["X_madrid"])
    Xm = scaler_madrid.transform(d["X_madrid"])
    gb = HistGradientBoostingClassifier(**STAGE1_GB).fit(Xm, d["y_madrid"])
    print(f"Gradient boosting trained ({time.time() - t0:.0f}s)")
    Xb, yb = balanced_oversample(Xm, d["y_madrid"], np.random.default_rng(SEED))
    mlp = MLPClassifier(**STAGE1_MLP).fit(Xb, yb)
    print(f"Neural network trained ({time.time() - t0:.0f}s)")

    # ── Stage 2: adapt to Amsterdam from N labelled pixels per class ──────────
    rng = np.random.default_rng(SEED)
    y_a = d["y_amsterdam"]
    support = np.concatenate([rng.choice(np.where(y_a == c)[0], N_PER_CLASS_AMSTERDAM, replace=False) for c in CLASSES])
    scaler_ams = StandardScaler().fit(d["X_amsterdam"][support])
    Xs, ys = scaler_ams.transform(d["X_amsterdam"][support]), y_a[support]
    gb_ams = copy.deepcopy(gb)
    gb_ams.set_params(warm_start=True, max_iter=gb.max_iter + 40, learning_rate=0.05,
                      min_samples_leaf=5, max_leaf_nodes=8, class_weight=None)
    gb_ams.fit(Xs, ys)
    mlp_ams = copy.deepcopy(mlp)
    for _ in range(30):
        mlp_ams.partial_fit(Xs, ys)
    prototypes = np.stack([Xs[ys == c].mean(axis=0) for c in CLASSES])
    print(f"Amsterdam adaptation done with {len(support)} labelled pixels ({time.time() - t0:.0f}s)")

    joblib.dump(dict(
        feature_names=d["names"], classes=CLASSES,
        madrid=dict(scaler=scaler_madrid, gb=gb, mlp=mlp),
        amsterdam=dict(scaler=scaler_ams, gb=gb_ams, mlp=mlp_ams, prototypes=prototypes,
                       support=support, n_per_class=N_PER_CLASS_AMSTERDAM),
    ), MODEL_DIR / "ensemble.joblib", compress=3)

    # ── Map data: pixel positions, raw features and recorded classes ──────────
    for city in ("madrid", "amsterdam"):
        ids = d[f"ids_{city}"]
        np.savez_compressed(MODEL_DIR / f"pixels_{city}.npz",
                            px=ids[:, 0].astype(np.int32), py=ids[:, 1].astype(np.int32),
                            X=d[f"X_{city}"].astype(np.float32), y=d[f"y_{city}"].astype(np.uint8))
    print(f"Saved models and map data to {MODEL_DIR} ({time.time() - t0:.0f}s total)")


if __name__ == "__main__":
    main()
