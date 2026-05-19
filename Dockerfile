FROM python:3.11

# set timezone
ENV TZ=Asia/Taipei
RUN ln -snf /usr/share/zoneinfo/$TZ /etc/localtime && echo $TZ > /etc/timezone

RUN apt-get update && apt-get install -y \
    git \
    ffmpeg \
    unzip \
    curl \
    tesseract-ocr \
    tesseract-ocr-chi-tra \
    libtesseract-dev \
    poppler-utils \
    && apt-get clean \
    && rm -rf /var/lib/apt/lists/*

# Install deno (required by yt-dlp for YouTube PO Token)
RUN curl -fsSL https://deno.land/install.sh | sh
ENV DENO_INSTALL="/root/.deno"
ENV PATH="${DENO_INSTALL}/bin:${PATH}"

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
RUN pip install --no-cache-dir --pre -U "yt-dlp[default]"
RUN pip install --no-cache-dir bgutil-ytdlp-pot-provider

COPY . .

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "9080", "--reload"]
