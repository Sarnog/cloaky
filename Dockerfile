# Cloaky als webapplicatie in een container: alleen de kern en de webversie, geen Qt.
# Bouwen:  docker build -t cloaky-web .
# Draaien: docker run -p 8080:8080 -v cloaky-data:/data -e CLOAKY_TOKEN=<kies-een-token> cloaky-web
FROM python:3.12-slim

# Geen schrijfrechten voor root nodig: de app draait als gewone gebruiker met /data als thuismap
RUN useradd --uid 1000 --create-home --home-dir /data cloaky
WORKDIR /app
COPY pyproject.toml README.md LICENSE ./
COPY cloaky ./cloaky
RUN pip install --no-cache-dir ".[web]"

USER cloaky
ENV HOME=/data
VOLUME /data
EXPOSE 8080
# Alleen binnen de container op alle adressen luisteren; het token blijft verplicht. Zet er https
# voor (omgekeerde proxy) of geef --tls-cert en --tls-sleutel mee zodra het netwerk niet vertrouwd is.
CMD ["cloaky-web", "--host", "0.0.0.0", "--data", "/data/web", "--geen-browser"]
