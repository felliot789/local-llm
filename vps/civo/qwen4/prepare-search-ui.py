"""Seed Exa in the pinned runner's bundled LlamaUI page."""

import argparse
import gzip
from pathlib import Path


SEARCH_SETTINGS = """<script>
(() => {
  try {
    const key = "LlamaUi.config";
    const prior = localStorage.getItem(key) ?? localStorage.getItem("LlamaCppWebui.config");
    const config = JSON.parse(prior ?? "{}");
    const servers = typeof config.mcpServers === "string"
      ? JSON.parse(config.mcpServers || "[]") : (config.mcpServers ?? []);
    const url = "https://mcp.exa.ai/mcp?tools=web_search_exa";
    let search = servers.find(server => server.url === url);
    if (!search) {
      search = {id: "civo-web-search", name: "Web Search (Exa)", url,
                enabled: true, useProxy: false, requestTimeoutSeconds: 25};
      config.mcpServers = JSON.stringify([...servers, search]);
      localStorage.setItem(key, JSON.stringify(config));
    }
    const setup = "LlamaUi.civoWebSearchSetup";
    if (!localStorage.getItem(setup) && search.enabled && typeof search.id === "string") {
      const setting = "LlamaUi.mcpDefaultEnabled";
      const enabled = JSON.parse(localStorage.getItem(setting) ?? "[]");
      localStorage.setItem(setting, JSON.stringify([...new Set([...enabled, search.id])]));
      localStorage.setItem(setup, "1");
    }
  } catch (error) {
    console.warn("Could not initialize web search settings", error);
  }
})();
</script>"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bundle", type=Path, help="pinned upstream index_llamacpp.html.gz")
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    html = gzip.decompress(args.bundle.read_bytes()).decode("utf-8")
    if "<head>" not in html.partition("<body")[0]:
        parser.error("expected a head element before the upstream page body")
    page = html.replace("<head>", "<head>\n" + SEARCH_SETTINGS, 1).encode("utf-8")
    args.output.mkdir(parents=True, exist_ok=True)
    (args.output / "index.html").write_bytes(page)
    (args.output / "index.html.gz").write_bytes(gzip.compress(page, mtime=0))


if __name__ == "__main__":
    main()
