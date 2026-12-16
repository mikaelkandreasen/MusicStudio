FROM rclone/rclone:1.68
RUN apk add --no-cache tar gzip
COPY backup.sh /backup.sh
RUN chmod +x /backup.sh
ENTRYPOINT ["/bin/sh", "/backup.sh"]
