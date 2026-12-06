# Qwen4 Q5 on a Civo VPS

This setup reproduces the single-server CPU deployment on Debian 13. It runs
Qwen4 Q5 with its BF16 vision projector and one 131,072-token slot. Caddy serves
LlamaUI, the keyed OpenAI-compatible API, and the public context pool. The
search-enabled UI is available at `/?search=1`.

Use a dedicated VPS with a public IPv4 address, 8 vCPUs, and a 32 GiB class
memory allocation. The model and vision projector occupy about 39 GiB on disk.
Allow additional space for the build and partial downloads. The deployed
profile uses up to 2 GiB of system swap. The service's swap limit assumes the
host already has swap configured.

## Prepare a fresh VPS

Install `git`, `cmake`, `build-essential`, `curl`, `ca-certificates`, `python3`,
`openssl`, and `util-linux`. Use Caddy 2.11.2 or a compatible newer release that
supports the short-lived ACME profile for IP certificates. Allow TCP 80 and 443
to the host for HTTPS and certificate issuance.

Clone this repository at `/opt/local-llm`. Build and download as the service
user. If the VPS uses an account other than `civo`, set `User=` in both unit
files and use that account for these commands.

```sh
sudo git clone https://github.com/felliot789/local-llm.git /opt/local-llm
sudo -u civo -H bash /opt/local-llm/vps/civo/qwen4/prepare.sh build
sudo -u civo -H bash /opt/local-llm/vps/civo/qwen4/prepare.sh models
```

The runner build pins ik_llama.cpp to `0ca5f15b31c296215f49ed1f48c98bb59b9382ef`
and enables native CPU instructions. The downloader uses the pinned model and
projector revisions, resumes `.part` files and verifies SHA-256 before moving
them into place under `~/models/qwen4-openuncensored/`.

Prepare the search-enabled LlamaUI from the runner's bundled page. It configures
the Exa MCP endpoint in the browser and sends web searches there directly.

```sh
qwen4_home=$(getent passwd civo | cut -d: -f6)
sudo install -d -m 0755 /var/lib/caddy/qwen-web-search
sudo python3 /opt/local-llm/vps/civo/qwen4/prepare-search-ui.py \
  "$qwen4_home/.local/share/qwen4-q5-ik/source/examples/server/public_llamacpp/index_llamacpp.html.gz" \
  /var/lib/caddy/qwen-web-search
```

## Configure and start

Create `/etc/qwen4/qwen4.env` with mode `0600` and root ownership, using
`qwen4.env.example` as the format. Set `QWEN4_PUBLIC_HOST` to the VPS public IPv4
address and set a unique `LLAMA_API_KEY` generated with `openssl rand -hex 32`.
Keep this file outside the repository. Caddy and both services use the same
environment file. The runner passes the API key through a private runtime file.

On a fresh, dedicated Caddy installation, install the configuration and units.
On an existing VPS, incorporate the site block and environment drop-in into
your current Caddy setup before scheduling a restart.

```sh
cd /opt/local-llm/vps/civo/qwen4
sudo install -m 0644 qwen4-q5.service qwen4-context-pool.service /etc/systemd/system/
sudo install -D -m 0644 caddy-qwen4.conf /etc/systemd/system/caddy.service.d/40-qwen4.conf
sudo install -m 0644 Caddyfile /etc/caddy/Caddyfile
sudo sh -c 'set -a; . /etc/qwen4/qwen4.env; caddy validate --config /etc/caddy/Caddyfile --adapter caddyfile'
sudo systemctl daemon-reload
sudo systemctl enable --now qwen4-q5.service qwen4-context-pool.service
sudo systemctl enable caddy.service
sudo systemctl restart caddy.service
```

The launcher records the CPU, batching, KV cache, vision, and speculative decoding
options used by the live runner. The runner and dashboard bind to loopback.
Caddy publishes only the context pool routes for dashboard access. It keeps
raw slot telemetry and management paths private.

## Use and verify

| Address | Access |
| --- | --- |
| `https://<public-ip>/` | LlamaUI |
| `https://<public-ip>/?search=1` | LlamaUI with Exa search |
| `https://<public-ip>/v1` | Bearer-key API with model `qwen4-35b-a3b-q5` |
| `https://<public-ip>/context` | Public slot, queue and KV cache telemetry |

The context pool's **Clear slot cache** action uses the same API key and checks
that the slot is idle and the queue is empty. During a slow telemetry response,
the dashboard can show the last reading with its age. Clearing the cache
removes the server's reusable state. The client supplies its active chat
history again on the next request.

Once the model and public certificate are ready, run the route and authorization
checks. Replace the documentation address with the VPS public address. These
checks send no model prompts and perform no cache clear.

```sh
sudo -u civo -H python3 /opt/local-llm/vps/civo/qwen4/verify.py https://192.0.2.10 \
  --key-file /run/qwen4-q5/api.key
```
