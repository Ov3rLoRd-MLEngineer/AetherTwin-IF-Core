# Textures de WoW Assistant

Fonds générés en local avec ComfyUI le 06/12/2026. Aucune image du jeu, aucune photo tirée d'Internet.
Chaque image est une texture répétable (raccords invisibles), réduite à 768 × 768 et enregistrée en JPEG.

| Fichier | Usage | Graine |
| --- | --- | --- |
| parchemin.jpg | Détail des quêtes | 11 |
| carnet.jpg | Journal des quêtes (carnet à anneaux) | 12 |
| cuir.jpg | Doublure de sac en cuir | 13 |
| coton.jpg | Doublure de sac en tissu | 41 |
| laine.jpg | Doublure de sac en laine | 15 |
| pierre.jpg | Banques (assombrie à 55 %) | 16 |

- **Modèle :** Stable Diffusion XL base 1.0 (licence CreativeML Open RAIL++-M).
- **Raccord sans couture :** nœud ComfyUI-seamless-tiling (GPL-3.0). Il sert seulement à produire les images et n'est pas livré ici.
- **Génération :** 1024 × 1024, puis réduction.

Les consignes de génération décrivent seulement une matière : parchemin vieilli, papier crème, cuir tanné, toile de lin, drap de laine rouge, mur de pierre.

Si un fichier manque, `paper.py` dessine la matière par calcul, comme avant.
