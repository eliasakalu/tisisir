FROM python:3.13-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY menged menged
RUN useradd -m app && mkdir data && chown app data
USER app
VOLUME /app/data
EXPOSE 8000
CMD ["gunicorn", "-w", "2", "--threads", "4", "-b", "0.0.0.0:8000", "menged:create_app()"]
