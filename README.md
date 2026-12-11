# Meltwright: Master Alloy Calculator

Made by: **Ammara Ahmar**  
Pakistan Institute of Engineering and Applied Sciences  
Department of Metallurgy and Materials Engineering

Meltwright calculates the melt charge for alloy casting. Choose a base metal and its purity, pick the alloying elements from a periodic table, set the target composition, and it returns the weight of base metal and of each master alloy to melt together.

## Features
- Base metal and purity input (for example 99.99% Al)
- Periodic table picker for alloying elements, with a target wt% for each
- Master alloys chosen by hand, or suggested automatically for the composition
- Custom master alloys (for example `Cu:25, Mg:5`)
- Results for a 1000 g (1 kg) melt, or any other casting weight
- Standard alloy presets (A356, 2024, 6061, 7075, AZ91D, brasses, bronzes and more)
- Typical melt-loss recovery (%) per element, pre-filled for each base metal and editable
- Suggested addition sequence for the furnace (refractory solutes first, reactive ones last)
- Check of achieved against target composition, including base metal impurities

## Run locally (Python backend)
```
pip install -r requirements.txt
python app.py
```
Then open http://127.0.0.1:5000. The page sends the calculation to the Flask backend in `app.py`.

## Run without Python
`static/index.html` is a single self-contained file. Open it in a browser, or host it on GitHub Pages (copy it to the repository root as `index.html`). Without the backend it uses an in-browser engine that applies the same method.

## Method
For each alloying element i the required mass is `W * x_i / R_i` (W = casting weight, x_i = target fraction, R_i = recovery). Master alloy weights m_j solve `sum_j m_j * w_ij = W * x_i / R_i` by non-negative least squares. The base metal ingot is `W - sum_j m_j`.

Master alloy grades in `app.py` (`MASTER_ALLOYS`) are typical commercial values. Check them against your supplier's certificate.
