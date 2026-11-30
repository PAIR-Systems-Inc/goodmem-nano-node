FROM python:3.12-slim
RUN pip install --no-cache-dir --no-deps tokenizers==0.21.4
COPY model /model
COPY encoder.py /app/encoder.py
ENV TOKENIZERS_PARALLELISM=false
CMD ["python","/app/encoder.py"]
