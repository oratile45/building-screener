"""
Building Age Screener: Flask backend.

    python app.py            then open http://127.0.0.1:5000
"""
import io

import numpy as np
import pandas as pd
from flask import Flask, jsonify, render_template, request, Response

from screener import knowledge as K
from screener.model_service import ModelService

app = Flask(__name__)
app.json.sort_keys = False          # keep the order of options as defined in knowledge.py
service = ModelService()
MAX_FILE_ROWS = 5000


def error(message, status=400):
    return jsonify(error=message), status


def prediction_payload(city, proba, recorded_class=None, labelled=False):
    proba = np.asarray(proba, dtype=float)
    era = int(service.classes[proba.argmax()])
    labels = K.CITIES[city]["labels"]
    out = dict(era=era, label=labels[era], confidence=K.confidence_of(proba.max()),
               probabilities=[dict(era=int(c), label=labels[int(c)], p=round(float(p), 4))
                              for c, p in zip(service.classes, proba)],
               labelled=bool(labelled))
    if recorded_class is not None:
        out["recorded"] = dict(era=int(recorded_class), label=labels[int(recorded_class)],
                               match=int(recorded_class) == era)
    return out


@app.get("/")
def index():
    return render_template("index.html")


@app.get("/api/meta")
def meta():
    return jsonify(
        cities={k: dict(name=v["name"], labels=v["labels"], default_hazards=v["default_hazards"])
                for k, v in K.CITIES.items()},
        materials=K.MATERIALS, uses={k: v["label"] for k, v in K.USES.items()},
        hazards=K.HAZARDS, issues={k: v["label"] for k, v in K.ISSUES.items()},
        n_features=len(service.feature_names),
        amsterdam_labels_per_class=int(service.models["amsterdam"]["n_per_class"]),
    )


@app.get("/api/map/<city>")
def map_data(city):
    if city not in K.CITIES:
        return error(f"Unknown city '{city}'. Choose madrid or amsterdam.", 404)
    return jsonify(service.map_data(city))


@app.post("/api/assess")
def assess():
    body = request.get_json(silent=True) or {}
    city = body.get("city")
    if city not in K.CITIES:
        return error("Choose a city: madrid or amsterdam.")

    if body.get("pixel") is not None:                          # a pixel picked on the map
        try:
            px = service.pixel(city, int(body["pixel"]))
        except (IndexError, ValueError) as e:
            return error(str(e))
        pred = prediction_payload(city, px["proba"], px["recorded_class"], px["labelled"])
        location = dict(source="map", px_key=px["px"], py_key=px["py"])
    elif body.get("features"):                                 # features typed or pasted by the user
        feats = body["features"]
        missing = service.check_columns(feats.keys())
        if missing:
            return error(f"Missing {len(missing)} features, for example: {', '.join(missing[:5])}.")
        try:
            x = np.array([[float(feats[f]) for f in service.feature_names]])
        except (TypeError, ValueError):
            return error("Every feature value must be a number.")
        pred = prediction_payload(city, service.predict_proba(city, x)[0])
        location = dict(source="features")
    else:
        return error("Pick a building on the map first, or upload satellite features.")

    b = body.get("building", {})
    material = b.get("material", "unknown")
    use = b.get("use", "residential")
    hazards = [h for h in b.get("hazards", []) if h in K.HAZARDS]
    issues = [i for i in b.get("issues", []) if i in K.ISSUES]
    if material not in K.MATERIALS:
        return error(f"Unknown material '{material}'.")
    if use not in K.USES:
        return error(f"Unknown use '{use}'.")

    screening = K.assess(city, pred["era"], pred["confidence"], material, use, hazards, issues)
    return jsonify(city=city, location=location, prediction=pred,
                   era_profile=K.ERA_PROFILES[city][pred["era"]], screening=screening)


@app.post("/api/predict-file")
def predict_file():
    city = request.form.get("city")
    if city not in K.CITIES:
        return error("Choose which city's model to use: madrid or amsterdam.")
    f = request.files.get("file")
    if f is None or not f.filename:
        return error("Choose a CSV file to upload.")
    try:
        df = pd.read_csv(f)
    except Exception:
        return error("The file could not be read as CSV. Save it as comma-separated values and try again.")
    missing = service.check_columns(df.columns)
    if missing:
        return error(f"The file is missing {len(missing)} of the {len(service.feature_names)} feature columns, "
                     f"for example: {', '.join(missing[:5])}. Download the example file to see the format.")
    if len(df) > MAX_FILE_ROWS:
        return error(f"The file has {len(df):,} rows; the limit is {MAX_FILE_ROWS:,}. Split it into smaller files.")
    X = df[service.feature_names].apply(pd.to_numeric, errors="coerce")
    bad = X.isna().any(axis=1)
    proba = service.predict_proba(city, X.fillna(0).values)
    labels = K.CITIES[city]["labels"]
    rows = []
    for i, p in enumerate(proba):
        era = int(service.classes[p.argmax()])
        row = dict(row=i + 1, era=era, label=labels[era], confidence=K.confidence_of(p.max()),
                   probabilities=[round(float(v), 3) for v in p], valid=not bool(bad.iloc[i]))
        for key in ("px_key", "py_key", "pixel_id"):
            if key in df.columns:
                row[key] = str(df[key].iloc[i])
        rows.append(row)
    return jsonify(city=city, n=len(rows), invalid=int(bad.sum()), rows=rows)


@app.get("/api/example-file")
def example_file():
    city = request.args.get("city", "amsterdam")
    if city not in K.CITIES:
        return error("Unknown city.")
    p = service.pixels[city]
    idx = np.random.default_rng(7).choice(len(p["y"]), 12, replace=False)
    df = pd.DataFrame(p["X"][idx], columns=service.feature_names)
    df.insert(0, "py_key", p["py"][idx]); df.insert(0, "px_key", p["px"][idx])
    buf = io.StringIO(); df.to_csv(buf, index=False)
    return Response(buf.getvalue(), mimetype="text/csv",
                    headers={"Content-Disposition": f"attachment; filename=example_{city}_features.csv"})


if __name__ == "__main__":
    app.run(debug=False, port=5000)
