# llm-localizator in a container. The review server keeps listening on 127.0.0.1 only (see README.md here).
FROM python:3.12-slim
ARG VERSION=0.6.12
ENV PYTHONUNBUFFERED=1
RUN pip install --no-cache-dir "llm_localizator==${VERSION}" && useradd --create-home --uid 1000 app
USER app
WORKDIR /project
ENTRYPOINT ["llm-localizator"]
CMD ["web", "--no-browser", "--no-marketing"]
