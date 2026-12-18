FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    TIKTOKEN_CACHE_DIR=/opt/tiktoken

WORKDIR /app
COPY requirements.txt .
RUN pip install -r requirements.txt \
 # bake the tokenizer into the image so runs need no extra download
 && python -c "import tiktoken; tiktoken.get_encoding('cl100k_base')"

COPY kbsync ./kbsync
COPY main.py .

RUN useradd --create-home --uid 10001 app && chown -R app /app /opt/tiktoken
USER app

# `docker run -e OPENAI_API_KEY=... <image>` and `... <image> main.py` both run once and exit.
ENTRYPOINT ["python"]
CMD ["main.py"]
