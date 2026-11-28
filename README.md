# Oumayma Schumacher 🏎️ – vidéo humoristique en dialecte tunisien

Transforme la vidéo `1000020128.mp4` en un sketch où Oumayma parle en tunisien. Le pipeline :
voix tunisienne → ajustement de la durée → synchronisation labiale → zoom comique → bruitages → sous-titres arabes.

## Démarrage rapide

```bash
sudo apt-get install -y ffmpeg fonts-noto-core
pip install -r requirements.txt
cp .env.example .env          # puis remplir ELEVENLABS_API_KEY et ELEVENLABS_VOICE_ID
python generate_video.py --input 1000020128.mp4
```

Fichiers produits dans `output/` :

| Fichier | Contenu |
|---|---|
| `voice_tunisian.wav` | voix seule, avec les pauses |
| `subtitles.srt` | sous-titres arabes (marques RTL incluses) |
| `oumayma_schumacher_final.mp4` | H.264 + AAC, proportions d'origine, sous-titres incrustés |
| `report.json` | vérification : durées, décalage audio/vidéo, moteur de lip-sync utilisé |

## Options

| Option | Effet |
|---|---|
| `--tts auto\|elevenlabs\|edge` | moteur de voix (`auto` = ElevenLabs, puis Edge TTS `ar-TN-ReemNeural`) |
| `--voice-file ma_voix.wav` | utilise **votre propre enregistrement** à la place de la synthèse vocale (souvent le plus authentique) |
| `--lipsync auto\|musetalk\|latentsync\|wav2lip\|none` | `auto` essaie MuseTalk, puis LatentSync, puis Wav2Lip (si autorisé) |
| `--short` | dialogue raccourci, si le clip d'origine est court |
| `--broll photo.jpg` | photo de la même scène, utilisée en plans de coupe (zoom lent) si le clip est trop court |
| `--keep-overlay` | ne pas effacer une bulle/texte incrusté dans la vidéo |
| `--keep-work` | conserve les fichiers intermédiaires |

## Choix techniques

- **Voix** : ElevenLabs v3 avec des balises d'émotion par réplique (`[excited]`, `[nervous laugh]`,
  `[sarcastic] [mocking a deep male voice]`, `[exasperated] [sighs]`). Chaque réplique est générée
  séparément, ce qui donne des horaires exacts pour les sous-titres, les bruitages et le zoom.
  Pour un vrai accent tunisien, choisissez dans la Voice Library une voix féminine tunisienne ou maghrébine
  (`ELEVENLABS_VOICE_ID`). La voix gratuite Edge `ar-TN-ReemNeural` a un accent tunisien mais une
  diction plus proche de l'arabe standard, sans jeu d'acteur.
- **Durée** : si la vidéo est plus longue que la voix, elle est coupée. Si elle est plus courte, elle est
  ralentie au plus de 15 %, puis jouée en boucle aller-retour (plus discret qu'un saut). Dans ce cas,
  préférez `--short`.
- **Lip-sync** : MuseTalk 1.5 (rendu fidèle, conserve la résolution) > LatentSync (Apache-2.0, ~18 Go de VRAM)
  > Wav2Lip (licence non commerciale, désactivé par défaut). **Il faut un GPU NVIDIA** : sur CPU,
  c'est des heures de calcul, ou pas supporté du tout. Sans moteur disponible, la vidéo est produite
  sans lip-sync, et le script l'indique clairement.
- **Analyse** : `ffprobe` (taille, fps, rotation) et OpenCV (visage et zone de la bouche sur
  40 images). Le centre du visage sert de point de visée pour le zoom café.
- **Montage** : zoom progressif à 118 % sur « تحبّوني نهبط نجيبلِكم قهوة؟ », maintenu jusqu'à la chute.
  Les bruitages sont synthétisés (aucun fichier externe) : moteur de course sur « أميمة شوماخر »,
  battement de cœur et nappe de suspense pendant le stress, sifflet et « boing » après le café, petite
  note descendante à la fin. Ils sont compressés automatiquement sous la voix (sidechain) et ne la
  couvrent jamais.
- **Sous-titres** : libass + fribidi + harfbuzz avec la police Noto Kufi Arabic, pour une forme et
  un sens de lecture droite-gauche corrects.

## Vérification

À la fin, le script contrôle le codec (H.264/AAC), l'égalité des durées audio et vidéo (écart < 0,15 s),
le décalage de départ (< 50 ms) et les proportions. Le résultat est dans `output/report.json`.
Pour juger la qualité du lip-sync, il faut regarder la vidéo : aucune mesure automatique ne la remplace.

## Rendu actuel (28/11/2026)

Commande utilisée :

```bash
export SSL_CERT_FILE=/root/.ccr/ca-bundle.crt   # uniquement dans le conteneur cloud Claude Code
python generate_video.py --input input/1000020128.mp4 --broll input/photo_voiture.jpg --tts edge --lipsync none
python generate_video.py --input input/1000020128.mp4 --broll input/photo_voiture.jpg --tts edge --lipsync none --short --outdir output/version_courte
```

- Voix : XTTS-v2 (Hugging Face, gratuit, CPU) qui clone la voix féminine présente dans la piste audio de la vidéo
  d'origine ; 3 prises par réplique, la plus fidèle au texte est choisie par Whisper ; silences raccourcis et débit
  ramené à ~10 caractères/s. « شوماخر » est prononcé via l'orthographe « شوماكر » (sous-titres inchangés).
  Licence Coqui CPML : usage non commercial. Lancer avec `XTTS_PYTHON=<venv>/bin/python ... --tts xtts`.
- Lip-sync : non nécessaire, Oumayma est filmée de dos (bouche jamais visible) ; une voix off est naturelle.
- La bulle « كيفاش باش نعدي الإمتحان؟ » de la vidéo d'origine est effacée automatiquement (inpainting OpenCV).
- Le clip ne dure que 10 s : il est légèrement ralenti (×0,9) et entrecoupé de plans de la photo
  (passager crispé, rétroviseur, panneaux, volant).
