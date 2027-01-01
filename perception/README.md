# Voir et entendre

Le son et l'image deviennent du texte. Rien n'est exécuté à partir de ce texte : le client le
relit, puis l'envoie à `/v1/chat/completions` comme une demande écrite.

## Routes

| Route (POST) | Entrée | Réponse |
|---|---|---|
| `/v1/audio/transcriptions` | multipart `file`, `language`, `moteur` | `{"text"}` |
| `/v1/audio/speech` | JSON `{"input"}` | WAV |
| `/v1/audio/record` | JSON `{"secondes"}` (jeton obligatoire) | `{"text"}` |
| `/v1/vision` | multipart `file`, `langues` | `{"texte","qr","objets"}` |
| `/v1/vision/capture` | JSON `{"camera"}` (jeton obligatoire) | idem |

Interface web : le navigateur enregistre (MediaRecorder, caméra), et le serveur de Serena relaie
le fichier. Une page qui appelle Black Ops directement sans jeton est refusée.
`record` et `capture` utilisent le micro et la caméra de la machine où tourne Black Ops.

## Moteurs

Les serveurs Whisper (port 8081) et CrispASR (8082) doivent être lancés, par Serena par exemple.
Autres adresses : `BLACKOPS_WHISPER_URL`, `BLACKOPS_CRISPASR_URL`. Moteur de transcription :
`BLACKOPS_STT=whisper` ou `crispasr`. Voix : `BLACKOPS_TTS_MODELE`, `BLACKOPS_TTS_VOIX`.

Reconnaissance d'objets : aucun modèle n'est livré. Indiquer un fichier ONNX avec
`BLACKOPS_VISION_MODELE` et ses noms (un par ligne) avec `BLACKOPS_VISION_LABELS`.

## Limite

Une demande dictée ne contient pas de guillemets : « copie le fichier rapport vers archive »
ne donne pas encore les valeurs attendues par le modèle de demande.
