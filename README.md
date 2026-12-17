# podman-homelab

A small containerized health-check service, built to learn Podman properly instead of just copy-pasting `docker run` commands. It's a Python API sitting behind an nginx reverse proxy, running as a Podman pod.

This is a companion to my [linux-homelab](https://github.com/LinuxDom/linux-homelab) repo, where I manage hardened Oracle Linux servers with Ansible. The goal here is to eventually deploy this service to those same servers.

## What it does

- `app/health.py` is a tiny Python API (standard library only, no dependencies). `GET /health` returns JSON with the hostname, uptime, load average, and a running count of health checks.
- Each check gets appended to a log file on a **named volume**, so the count survives the container being destroyed and recreated.
- **nginx** sits in front as a reverse proxy. It's the only thing exposed to the outside. The API itself isn't reachable directly.
- Both containers run together in a **Podman pod**, sharing one network namespace.

```
curl :8080  -->  [ pod: nginx :80  -->  health API 127.0.0.1:8000 ]  -->  volume: health-data
```

## Layout

```
.
├── app/
│   └── health.py            # the API
├── nginx/
│   ├── Containerfile        # nginx image with config baked in
│   └── default.conf         # proxies /health to the API, 404 for everything else
├── Containerfile            # API image
├── homelab-pod.yaml         # Kubernetes YAML exported from the running pod
└── README.md
```

## Design choices

- **Non-root user.** The API image creates an unprivileged `appuser` and runs as that user, not root.
- **Small base image.** `python:3.12-slim` keeps things lean.
- **Config baked into images.** The nginx config is copied into the image instead of bind-mounted, so it behaves the same on any host without file path or SELinux labeling surprises.
- **Exec-form `CMD`.** The app runs as PID 1 and receives stop signals directly, so shutdowns are clean.
- **Only the proxy is published.** Port 8080 maps to nginx. Hitting the API directly on 8000 fails on purpose.

## Run it yourself

Requires [Podman](https://podman.io/). On macOS or Windows, start the Podman VM first with `podman machine start`.

```bash
# Build both images
podman build -t homelab-health:0.2 .
podman build -t homelab-proxy:0.2 nginx/

# Create the volume and the pod (publishing port 8080 to nginx)
podman volume create health-data
podman pod create --name homelab -p 8080:80

# Start the API and the proxy inside the pod
podman run -d --pod homelab --name health \
  -v health-data:/data localhost/homelab-health:0.2
podman run -d --pod homelab --name proxy \
  localhost/homelab-proxy:0.2
```

Test it:

```bash
curl localhost:8080/health   # JSON, total_checks goes up each time
curl localhost:8080/nope     # 404 from nginx
curl localhost:8000/health   # fails, because the API isn't exposed directly
```

Prove the data persists:

```bash
podman rm -f health
podman run -d --pod homelab --name health \
  -v health-data:/data localhost/homelab-health:0.2
curl localhost:8080/health   # count continues instead of resetting
```

Clean up:

```bash
podman pod rm -f homelab
podman volume rm health-data   # optional, deletes the saved data
```

## What I learned along the way

- Images vs. containers, and why changes inside a container vanish without a volume.
- Every Containerfile instruction is a layer, and layer order affects build caching.
- Containers in a pod share `127.0.0.1`, which is why nginx can proxy to the API without any extra networking.
- Binding to `0.0.0.0` inside a container is required for published ports to work.
- On a Mac, Podman runs inside a Linux VM, which uses battery whenever it's running.

## Running it as a service (Quadlet)

On Oracle Linux, the same setup runs as rootless systemd services using [Quadlet](https://docs.podman.io/en/latest/markdown/podman-systemd.unit.5.html). The unit files are in `quadlet/`. Copy them to `~/.config/containers/systemd/`, enable lingering for your user, and reload:

```bash
sudo loginctl enable-linger $USER
mkdir -p ~/.config/containers/systemd
cp quadlet/* ~/.config/containers/systemd/
systemctl --user daemon-reload
systemctl --user start proxy.service
```

The services restart automatically if a container dies and start at boot.

One gotcha I hit: the proxy originally used `Requires=health.service`. Killing the API container then stopped the proxy too. Quadlet creates pods with `--exit-policy=stop`, so the empty pod shut itself down and nothing came back. Switching to `Wants=` fixed it.

## Known limitations

This is a learning project. The API uses Python's single-threaded `HTTPServer` and doesn't lock its log file, which is fine for a demo but not for production. A real deployment would use a proper server like gunicorn.

## Roadmap

- [x] Containerfile and image build
- [x] Persistent volumes and networking
- [x] nginx reverse proxy running as a pod
- [x] Export pod to Kubernetes YAML
- [x] Run as systemd services with Quadlet on Oracle Linux
- [ ] Deploy to the OCI nodes with an Ansible role
- [ ] Multi-arch image builds (x86 and ARM)
