from pathlib import Path
from datasets import load_dataset

# Dossier où on range les images externes
OUT = Path("data/external/rvl_invoice")
OUT.mkdir(parents=True, exist_ok=True)

NB_IMAGES = 200  # on prend seulement un échantillon

# streaming=True : on lit les images une par une, sans tout télécharger
ds = load_dataset("chainyo/rvl-cdip-invoice", split="train", streaming=True)

for i, exemple in enumerate(ds):
    if i >= NB_IMAGES:
        break
    exemple["image"].save(OUT / f"invoice_ext_{i:04d}.png")

print(f"{NB_IMAGES} images enregistrées dans {OUT}")