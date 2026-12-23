# render-gpu-image

Image for rendering HyperFrames videos on RunPod: `ghcr.io/geravr/render-gpu-image:v1`.

- **Pod:** starts idle (`sleep infinity`); run commands in it.
- **Serverless:** the same image starts `handler.py`, which receives a project, runs one render command and hands back the MP4.

## Serverless

Endpoint: type **Queue**, this image, no start command override, HTTP port `8000`, FlashBoot on, min workers 0.

Submit a job:

```json
{"input": {
  "token": "<32+ random characters, new for each job>",
  "cmd": "hyperframes render video --browser-gpu --workers 12 --fps 30 --crf 16 --output out.mp4"
}}
```

Read the job status until it is `IN_PROGRESS` and has a `workerId`, then, against
`https://<workerId>-8000.proxy.runpod.net/<token>`:

```sh
tar czf video.tar.gz --exclude=node_modules --exclude=.env video
curl -fsS --retry 60 --retry-delay 1 --retry-all-errors -T video.tar.gz "$URL/video.tar.gz"
curl -fsS --retry 600 --retry-delay 1 --retry-all-errors -o out.mp4 "$URL/out.mp4"
```

`out.mp4` answers 404 until the render has finished, and `render.log` shows progress. The worker keeps the
job open until the MP4 is downloaded (up to `download_timeout`, 120 s), then deletes everything. The address
is public; the token is what protects it. Optional inputs are documented at the top of `handler.py`.
