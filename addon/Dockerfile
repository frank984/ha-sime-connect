ARG BUILD_FROM
FROM $BUILD_FROM

# the connector uses only the Python standard library (HTTPS to the SIME cloud + Supervisor)
RUN apk add --no-cache python3 tzdata ca-certificates

COPY app /app
COPY run.sh /run.sh
RUN chmod a+x /run.sh

CMD ["/run.sh"]
