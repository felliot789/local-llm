# Dashboard and API

Run the monitor on the Linux machine whose hardware you want to see. Python
3.10+ serves the dashboard without third-party Python packages. Install
`llama-server` to use the GGUF runner. The monitor checks
`~/llama.cpp/build/bin/llama-server` and then `PATH`. Use
`--llama-server /path/to/llama-server` to select a different build.

## Run locally

From the repository root:

```sh
python3 monitor/server.py
```

The model picker scans `~/models` and supports complete split GGUF models.
Use `--models-dir /path/to/models` to include another directory. Set GPU layers
to zero for CPU-only inference. The runner controls one model process and
stops it on a normal dashboard shutdown. It also lists other local
`llama-server` processes for visibility.

The hardware dashboard samples every two seconds and holds two minutes of
utilization history in memory. AMD GPU readings come from the driver. CPU and
DRAM power readings depend on readable Linux RAPL counters. Wall power
requires a separate meter.

## Qwen4 context pool

Point the dashboard at the private origin of the Qwen4 llama-server. Use a
loopback address on the model host or the local end of an SSH tunnel.

```sh
python3 monitor/server.py --port 18790 --qwen4-url http://127.0.0.1:8080
```

Open [Context pool](http://127.0.0.1:18790/context). For queue and cache
counters and the **Clear slot cache** action, add `--qwen4-key-file` with the
runner's bearer key file. The runner needs `--metrics` and `--slot-save-path`
pointing to a private writable directory. Keep those management routes on
the private connection. The dashboard clears a single idle slot with an
empty queue, and the runner defers an erase if generation starts first.
The meter uses the runner's KV cache counter. The clear confirmation reports
the number of prompt tokens erased, which can differ from the KV cache count.
The dashboard sends no prompt text to the browser. When you continue the chat,
the harness submits its current context again.

To publish the context pool through an HTTPS reverse proxy, also pass
`--qwen4-public-origin https://<public-host>`. Forward only `/context`,
`/context/style.css`, `/context/app.js`, `/context/status`, and `/context/clear`
with the original Host and `X-Forwarded-Proto: https`. The public page shows
aggregate slot telemetry. The clear action requires the existing Qwen4 API
key, which the browser sends only for that request.

## Addresses and access

| Access | Dashboard | Runner API base URL |
| --- | --- | --- |
| Local | `http://127.0.0.1:8790` | `http://127.0.0.1:8791/v1` |
| Tailscale HTTPS | `https://<MagicDNS hostname>:8790` | `https://<MagicDNS hostname>:8791/v1` |
| Direct tailnet IP | `http://<Tailscale IPv4>:8789` | `http://<Tailscale IPv4>:8788/v1` |

Both local listeners bind to loopback. The runner API and the llama.cpp chat
UI are available once a model is ready. Use `--port` and `--model-port` if
the defaults are occupied.

### SSH

Forward both local ports from your client, then use the local addresses in
the table.

```sh
ssh -N -L 8790:127.0.0.1:8790 -L 8791:127.0.0.1:8791 user@host
```

### Tailscale

For HTTPS, start the monitor with `--tailnet-host <your MagicDNS hostname>`.

```sh
tailscale serve --bg --https=8790 http://127.0.0.1:8790
tailscale serve --bg --https=8791 http://127.0.0.1:8790
```

For direct IP access, start it with `--tailnet-ip "$(tailscale ip -4)"`. This
uses HTTP inside the encrypted tailnet and avoids a hostname lookup.

```sh
tailscale serve --bg --tcp=8789 tcp://127.0.0.1:8790
tailscale serve --bg --tcp=8788 tcp://127.0.0.1:8790
```

Both Tailscale paths go through the monitor, which routes model requests to
the local runner. If you customize the local ports, set the Serve target to
the dashboard port and keep each external port aligned with the monitor's
HTTPS or direct IP configuration.

## Connect a client

Set the client's OpenAI-compatible base URL to one of the runner addresses
above. Use the model ID returned by `GET /v1/models`, then send messages to
`POST /v1/chat/completions`.

To show a separate no-key chat service in the dashboard, start the monitor
with `--api-base-url <base URL ending in /v1>`. The dashboard checks its model
listing and displays the address, model ID, and availability. The separate
service controls its own model lifecycle.

### Public HTTPS proxy

The optional [Nginx template](public-api.nginx.conf) serves model discovery
and chat completions on loopback port `8792`. Substitute `LLAMA_UPSTREAM`
with the serving llama.cpp host and port and run Nginx using the rendered
configuration. The proxy accepts one concurrent generation with requests up
to 4 MiB.

With Tailscale Funnel enabled, mount the proxy under a dedicated path:

```sh
tailscale funnel --bg --https=443 --set-path=/local-llm http://127.0.0.1:8792
```

Clients use `https://<Funnel hostname>/local-llm/v1` as their base URL. Funnel
makes this no-key endpoint reachable from the internet. Provide the same
base URL with `--api-base-url` to display it in the dashboard.
