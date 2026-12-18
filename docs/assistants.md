# AI assistants (MCP)

image-archive can be used by an AI assistant, such as Claude, through the
[Model Context Protocol](https://modelcontextprotocol.io). The assistant then
gathers photographs, asks the ready questions of the studio and saves the
answers, while every step is written as Python code you can check and run
again without it.

```bash
pip install "image-archive[mcp]"
image-archive mcp          # the assistant starts this; you do not need to
```

In Claude Desktop, add it to `claude_desktop_config.json`:

```json
{"mcpServers": {"image-archive": {"command": "image-archive", "args": ["mcp"]}}}
```

In Claude Code: `claude mcp add image-archive -- image-archive mcp`.

API keys never pass through the conversation: the server reads
`EUROPEANA_API_KEY`, `SMITHSONIAN_API_KEY` and `DPLA_API_KEY` from the
environment, as the package does.

## Tools

| Tool | What it does |
|---|---|
| `load_example` | Loads the 20 example photographs |
| `archives` | The archives the package reads, and whether they need a key |
| `search_archive` | Searches a museum or aggregator |
| `read_iiif` | Reads a IIIF manifest or collection |
| `harvest_oai` | Harvests an OAI-PMH repository |
| `read_folder`, `read_table` | Your own images, or a saved table |
| `summary` | How many images, archives, dates and reuse rights |
| `questions` | The ready questions |
| `answer` | Runs a question: tables and methods text |
| `save_answer` | Writes the results pack (report, Excel, code, methods, BibTeX) |
| `methods` | The data and methods text of everything done |
| `script` | The Python code of everything done |

The server keeps one table per conversation, in memory, on your computer. The
tools are methods of `image_archive.mcp_server.Assistant`, which works without
the MCP library too.
