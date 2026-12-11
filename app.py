"""Meltwright - master alloy calculator. Flask backend + web front end (static/index.html).
Run:  pip install -r requirements.txt  &&  python app.py   ->  http://127.0.0.1:5000
"""
from flask import Flask, jsonify, request, send_from_directory
from scipy.optimize import nnls
import numpy as np

app = Flask(__name__, static_folder="static")

# Master alloy database (wt%). Listed in order of preference for auto-suggestion.
# Typical commercial grades; the user can always add custom ones.
MASTER_ALLOYS = {
    "Al": {"Al-50Cu": {"Cu": 50, "Al": 50}, "Al-20Si": {"Si": 20, "Al": 80}, "Si metal (98.5%)": {"Si": 98.5},
           "Al-10Mn": {"Mn": 10, "Al": 90}, "Al-10Fe": {"Fe": 10, "Al": 90},
           "Al-10Ni": {"Ni": 10, "Al": 90}, "Al-10Cr": {"Cr": 10, "Al": 90},
           "Al-5Ti-1B": {"Ti": 5, "B": 1, "Al": 94}, "Al-10Ti": {"Ti": 10, "Al": 90},
           "Al-5Zr": {"Zr": 5, "Al": 95}, "Al-10Sr": {"Sr": 10, "Al": 90},
           "Al-50Zn": {"Zn": 50, "Al": 50}, "Al-10V": {"V": 10, "Al": 90},
           "Al-3Be": {"Be": 3, "Al": 97}, "Al-6Sc": {"Sc": 6, "Al": 94},
           "Pure Mg (99.9%)": {"Mg": 99.9}, "Pure Zn (99.95%)": {"Zn": 99.95},
           "Pure Cu (99.9%)": {"Cu": 99.9}},
    "Mg": {"Mg-25Mn": {"Mn": 25, "Mg": 75}, "Mg-30Zr": {"Zr": 30, "Mg": 70},
           "Mg-20Al": {"Al": 20, "Mg": 80}, "Mg-30RE": {"Ce": 30, "Mg": 70},
           "Mg-25Y": {"Y": 25, "Mg": 75}, "Mg-30Gd": {"Gd": 30, "Mg": 70},
           "Pure Zn (99.95%)": {"Zn": 99.95}, "Pure Al (99.7%)": {"Al": 99.7}},
    "Cu": {"Cu-15P": {"P": 15, "Cu": 85}, "Cu-10Mn": {"Mn": 10, "Cu": 90},
           "Cu-10Fe": {"Fe": 10, "Cu": 90}, "Cu-30Ni": {"Ni": 30, "Cu": 70},
           "Cu-30Zn": {"Zn": 30, "Cu": 70}, "Cu-33Si": {"Si": 33, "Cu": 67},
           "Cu-10Al": {"Al": 10, "Cu": 90}, "Cu-50Sn": {"Sn": 50, "Cu": 50},
           "Cu-3Be": {"Be": 3, "Cu": 97}, "Cu-10Cr": {"Cr": 10, "Cu": 90},
           "Pure Zn (99.95%)": {"Zn": 99.95}, "Pure Sn (99.9%)": {"Sn": 99.9}},
    "Zn": {"Zn-50Al": {"Al": 50, "Zn": 50}, "Zn-30Cu": {"Cu": 30, "Zn": 70},
           "Zn-10Mg": {"Mg": 10, "Zn": 90}},
    "Fe": {"Fe-70Cr": {"Cr": 70, "Fe": 30}, "Fe-80Mn": {"Mn": 80, "Fe": 20},
           "Fe-75Si": {"Si": 75, "Fe": 25}, "Fe-65Ni": {"Ni": 65, "Fe": 35},
           "Fe-60Mo": {"Mo": 60, "Fe": 40}, "Fe-50V": {"V": 50, "Fe": 50},
           "Fe-70Ti": {"Ti": 70, "Fe": 30}},
    "Ni": {"Ni-50Cr": {"Cr": 50, "Ni": 50}, "Ni-50Al": {"Al": 50, "Ni": 50},
           "Ni-60Mo": {"Mo": 60, "Ni": 40}, "Ni-50Ti": {"Ti": 50, "Ni": 50},
           "Ni-60Nb": {"Nb": 60, "Ni": 40}},
}


def err(msg, code=400):
    return jsonify(error=msg), code


@app.get("/")
def index():
    return send_from_directory("static", "index.html")


@app.get("/api/master_alloys")
def list_master_alloys():
    base = request.args.get("base", "Al")
    return jsonify(bases=list(MASTER_ALLOYS), alloys=MASTER_ALLOYS.get(base, {}))


def _targets(data):
    base = data["base"]
    t = {e: float(v) for e, v in data["targets"].items() if float(v) > 0 and e != base}
    if not t:
        raise ValueError("Enter at least one alloying element above 0 wt%.")
    if sum(t.values()) >= 100:
        raise ValueError("Alloying elements add up to 100 wt% or more.")
    return t


@app.post("/api/suggest")
def suggest():
    d = request.get_json()
    try:
        base, targets = d["base"], _targets(d)
    except (ValueError, KeyError) as e:
        return err(str(e))
    db, picks, missing = MASTER_ALLOYS.get(base, {}), {}, []
    for el in targets:
        # prefer alloys where the element is the only solute, in database order
        cands = [(sum(1 for k in c if k != base), n) for n, c in db.items() if c.get(el)]
        if not cands:
            missing.append(el)
            continue
        picks[el] = min(cands, key=lambda x: x[0])[1]
    return jsonify(selected=sorted(set(picks.values()), key=list(db).index), missing=missing, by_element=picks)


@app.post("/api/calculate")
def calculate():
    d = request.get_json()
    try:
        base = d["base"]
        purity = float(d["purity"])
        weight = float(d.get("weight") or 1000)
        targets = _targets(d)
        if not (90 <= purity <= 100):
            return err("Base metal purity must be between 90 and 100 %.")
        if weight <= 0:
            return err("Casting weight must be positive.")
        recovery = {e: max(1.0, min(100.0, float(d.get("recovery", {}).get(e, 100)))) / 100 for e in targets}
        alloys = {n: {k: float(v) for k, v in c.items()} for n, c in d["alloys"].items()}
    except (ValueError, KeyError, TypeError) as e:
        return err(f"Invalid input: {e}")
    if not alloys:
        return err("Select at least one master alloy.")

    # Mass of each element that must be charged so that, after melt loss, target is hit
    need = {e: weight * x / 100 / recovery[e] for e, x in targets.items()}
    names = list(alloys)
    A = np.array([[alloys[n].get(e, 0) / 100 for n in names] for e in need])
    b = np.array(list(need.values()))
    unsupplied = [e for i, e in enumerate(need) if not A[i].any()]
    if unsupplied:
        return err("The selected master alloys contain no " + ", ".join(unsupplied) + ".")
    m, _ = nnls(A, b)                                   # grams of each master alloy
    m = np.where(m < 1e-9, 0, m)

    # Charge balance: remaining mass is made up by the base metal ingot
    ma_total = float(m.sum())
    base_ingot = weight - ma_total
    if base_ingot < 0:
        return err("Master alloys alone exceed the melt weight. Choose richer master alloys.")

    # Resulting composition (base metal impurities, unintended elements from master alloys)
    charge = {}
    for n, g in zip(names, m):
        for e, p in alloys[n].items():
            charge[e] = charge.get(e, 0) + g * p / 100
    charge[base] = charge.get(base, 0) + base_ingot * purity / 100
    impurities = base_ingot * (1 - purity / 100)
    final = {e: g * recovery.get(e, 1) / weight * 100 for e, g in charge.items() if e != base}
    comp = {e: round(v, 4) for e, v in final.items()}
    comp["Impurities from base metal"] = round(impurities / weight * 100, 4)
    rows = [{"name": n, "grams": round(float(g), 2), "pct": round(float(g) / weight * 100, 2)}
            for n, g in zip(names, m)]
    off = {e: {"target": targets.get(e, 0), "achieved": round(final.get(e, 0), 4)}
           for e in set(targets) | set(final)
           if abs(final.get(e, 0) - targets.get(e, 0)) > 0.005}
    return jsonify(weight=weight, base=base, purity=purity,
                   base_ingot={"grams": round(base_ingot, 2), "pct": round(base_ingot / weight * 100, 2)},
                   master_alloys=rows, total=round(base_ingot + ma_total, 2),
                   composition=comp, mismatches=off)


if __name__ == "__main__":
    app.run(debug=True)
