#!/bin/sh
# The same image serves both: a Serverless worker gets the job receiver, a Pod just stays up.
[ -n "$RUNPOD_WEBHOOK_GET_JOB" ] && exec /opt/handler/venv/bin/python -u /opt/handler/handler.py
exec sleep infinity
