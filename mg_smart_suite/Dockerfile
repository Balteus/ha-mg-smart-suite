ARG BUILD_FROM
FROM $BUILD_FROM

RUN apk add --no-cache python3 py3-yaml

COPY run.py /run.py
COPY bundle /bundle
RUN chmod a+x /run.py

CMD [ "/usr/bin/python3", "/run.py" ]
