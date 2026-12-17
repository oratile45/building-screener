# Building Age Screener

A local web app that estimates when a building was built from 40 years of Landsat satellite images,
then turns that estimate into an **inspection priority** to support safety in urban areas.

## Who it is for

- **City building inspectors**: decide which buildings to inspect first when construction records are missing or incomplete.
- **Urban planners and disaster-risk teams**: see where older, more vulnerable building stock meets flooding, heat or ground-movement hazards.
- **Owners, contractors and insurers**: get a first estimate of a building's age and the checks it is likely to need before renovation or a change of use.

## What it does

1. **Pick a building on the map** (Madrid or Amsterdam), or **upload a CSV** of satellite features for many pixels.
2. **Predicts the construction period** (four classes) with the best model from Notebook 4: an ensemble of
   gradient boosting and a neural network, adapted to Amsterdam with 200 labelled pixels per class and blended
   with Amsterdam class prototypes.
3. **Asks what you know**: main material (or "not sure"), current or planned use, local hazards
   (pre-selected per city) and any visible problems.
4. **Returns an inspection priority** (Low, Medium, High, Urgent) with every contributing reason, the typical
   construction and watch points for that period, notes per hazard, and guidance for each type of use.

## Setup

Requires Python 3.10 or newer.

```bash
# 1. Create and activate a virtual environment
python -m venv .venv
source .venv/bin/activate            # Windows: .venv\Scripts\activate

# 2. Install the dependencies
pip install -r requirements.txt

# 3. Copy the Notebook 3 output into data/
#    From Google Drive: MyDrive/Datathon/preprocessed/preprocessed_data.pkl  ->  data/preprocessed_data.pkl

# 4. Train the models (about 1 minute)
python train_models.py

# 5. Start the app
python app.py
```

Then open <http://127.0.0.1:5000>.

Training runs on your own machine so the saved models match your installed scikit-learn version.
Copying model files out of Colab can fail when the versions differ.

## Project structure

```
building-screener/
├── app.py                  Flask routes (pages and JSON API)
├── train_models.py         Trains the ensemble and saves models + map data to models/
├── screener/
│   ├── model_service.py    Loads the models and predicts construction-period probabilities
│   └── knowledge.py        Period profiles, hazards, materials, uses and the screening rules
├── templates/index.html    Page layout
├── static/style.css        Styles (light and dark mode)
├── static/app.js           Map, form, results and file upload
├── data/                   Put preprocessed_data.pkl here
└── models/                 Created by train_models.py
```

## API

| Method | Path | Purpose |
|---|---|---|
| GET  | `/api/meta` | Cities, period labels, materials, uses, hazards, problems |
| GET  | `/api/map/<city>` | Pixel positions and predicted periods for the map |
| POST | `/api/assess` | `{city, pixel or features, building: {material, use, hazards, issues}}` → prediction and screening |
| POST | `/api/predict-file` | Form with `city` and a CSV `file` of the 58 features → predictions for each row |
| GET  | `/api/example-file?city=...` | Example CSV in the expected format |

## How the inspection priority is scored

Points are added for the predicted period (0–3), the material (0–2), local hazards given that period and
material (capped at 4), how demanding the use is (1–2) and reported visible problems (1–4 each).
Levels: Low (0–4), Medium (5–8), High (9–12), Urgent (13+). Without reported problems the maximum
is 11, so **Urgent always involves damage someone has seen**. All rules are in `screener/knowledge.py`
and can be adjusted.

## Limitations

- **Screening only.** The priority is built from rules of thumb. It is not a structural survey and cannot
  certify that a building is safe. Always confirm the construction year and material from records or a site visit.
- **The model predicts age, not safety, materials or hazards.** Material, use and hazards come from the user;
  if the material is unknown, the typical material for the predicted period is assumed and shown.
- **The map uses known pixels.** Madrid pixels trained the model and 800 Amsterdam pixels adapted it, so map
  predictions look better than they would for a new city. Tested on unseen parts of each city, the Madrid
  models score a macro F1 of about 0.58 and the adapted ensemble about 0.67 on Amsterdam.
- **Typical construction notes are general.** They describe common practice for each period and city and
  should be checked against local records.
