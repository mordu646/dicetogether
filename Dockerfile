FROM python:3.13-slim
# Pango + Schriften für den PDF-Bogen (WeasyPrint)
RUN apt-get update && apt-get install -y --no-install-recommends libpango-1.0-0 libpangoft2-1.0-0 libharfbuzz-subset0 \
        fonts-dejavu-core && rm -rf /var/lib/apt/lists/*
WORKDIR /app
# Stimme der Spielleitung (Piper, „thorsten-high“, frei nutzbar) – eigene Schicht, damit sie nur einmal geladen wird
ARG STIMME=https://huggingface.co/rhasspy/piper-voices/resolve/v1.0.0/de/de_DE/thorsten/high/de_DE-thorsten-high.onnx
ARG STIMME_SHA256=9df1c43c61149ef9b39e618e2b861fbe41e1fcea9390b2dac62e8761573ea4f1
RUN python -c "import hashlib, sys, urllib.request as u; \
p = '/app/stimmen/stimme.onnx'; import os; os.makedirs('/app/stimmen'); \
u.urlretrieve('$STIMME', p); u.urlretrieve('$STIMME.json', p + '.json'); \
h = hashlib.file_digest(open(p, 'rb'), 'sha256').hexdigest(); sys.exit(0 if h == '$STIMME_SHA256' else 'Prüfsumme der Stimme falsch')"
# Diktat (Sprache → Text, lokal auf der CPU): Whisper-Modell fest im Image – eigene Schicht vor den Python-Paketen,
# damit die ~480 MB nicht bei jeder Paketänderung neu geladen werden
# fester Stand + Prüfsummen wie bei der Stimme: ein geänderter Upload landet nie unbemerkt im Image
ARG DIKTAT_MODELL=Systran/faster-whisper-small
ARG DIKTAT_STAND=536b0662742c02347bc0e980a01041f333bce120
ARG DIKTAT_SHA256="config.json=b55496ac7940a7ae47d2c01eab40edfd8701feec1229d9cce3b40014383fb828 \
model.bin=3e305921506d8872816023e4c273e75d2419fb89b24da97b4fe7bce14170d671 \
tokenizer.json=fb7b63191e9bb045082c79fd742a3106a12c99513ab30df4a0d47fa6cb6fd0ab \
vocabulary.txt=34ce3fe1c5041027b3f8d42912270993f986dbc4bb34cf27f951e34a1e453913"
RUN python -c "import hashlib, os, sys, urllib.request as u; d = '/app/modelle/whisper'; os.makedirs(d); \
soll = dict(x.split('=') for x in '$DIKTAT_SHA256'.split()); \
[u.urlretrieve(f'https://huggingface.co/$DIKTAT_MODELL/resolve/$DIKTAT_STAND/{n}', f'{d}/{n}') for n in soll]; \
falsch = [n for n, h in soll.items() if hashlib.file_digest(open(f'{d}/{n}', 'rb'), 'sha256').hexdigest() != h]; \
sys.exit(f'Prüfsumme falsch: {falsch}' if falsch else 0)"
# Englische Stimme für Runden, die auf Englisch erzählen (Piper, „norman“, Aufnahmen von LibriVox – gemeinfrei)
ARG STIMME_EN=https://huggingface.co/rhasspy/piper-voices/resolve/v1.0.0/en/en_US/norman/medium/en_US-norman-medium.onnx
ARG STIMME_EN_SHA256=b9739443232a80a59c7d18810dd856899bf16a7964725f5ab81ea49b1351cb71
RUN python -c "import hashlib, sys, urllib.request as u; p = '/app/stimmen/stimme-en.onnx'; \
u.urlretrieve('$STIMME_EN', p); u.urlretrieve('$STIMME_EN.json', p + '.json'); \
h = hashlib.file_digest(open(p, 'rb'), 'sha256').hexdigest(); sys.exit(0 if h == '$STIMME_EN_SHA256' else 'Prüfsumme der Stimme falsch')"
COPY requirements.txt requirements-test.txt ./
ARG TESTS=0
RUN pip install --no-cache-dir -r $([ "$TESTS" = "1" ] && echo requirements-test.txt || echo requirements.txt)
COPY dicetogether ./dicetogether
COPY tests ./tests
RUN [ "$TESTS" = "1" ] || rm -rf tests
RUN useradd -u 10001 -M dicetogether && mkdir -p /daten && chown dicetogether /daten
USER dicetogether
ENV DICETOGETHER_DATEN=/daten PYTHONUNBUFFERED=1 XDG_CACHE_HOME=/tmp DICETOGETHER_STIMME=/app/stimmen/stimme.onnx \
    DICETOGETHER_DIKTAT=/app/modelle/whisper HF_HUB_OFFLINE=1
EXPOSE 8940
CMD ["uvicorn", "dicetogether.app:app", "--host", "0.0.0.0", "--port", "8940", "--proxy-headers"]
