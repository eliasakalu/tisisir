FROM python:3.13-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt gunicorn
COPY app.py .
COPY tisisir tisisir
COPY connectors connectors
COPY public public
RUN useradd -m app && mkdir data && chown app data
USER app
VOLUME /app/data
EXPOSE 8000
CMD ["gunicorn", "-w", "2", "--threads", "4", "-b", "0.0.0.0:8000", "app:app"]
