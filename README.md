# Creo MCP Connector

An [MCP](https://modelcontextprotocol.io) server that lets Claude (or any MCP
client) drive **PTC Creo Parametric** to create **part drawings** — open a
part, lay out standard orthographic + isometric views, fill the title block,
and export a PDF, all from natural language.

```
  Claude Desktop / Claude Code          ← you chat here
            │  MCP (stdio)
            ▼
     creo-mcp  (this server)            ← Python, exposes drawing tools
            │  HTTP / JSON
            ▼
       CREOSON server  :9056            ← bridges JSON ⇄ Creo (J-Link)
            │
            ▼
     Creo Parametric (running)          ← your CAD session
```

The server talks to Creo through the free, open-source
[**CREOSON**](https://www.creoson.com) server using the
[`creopyson`](https://github.com/Zepmanbc/creopyson) client library. Creo has
no direct network API, so CREOSON is what makes scripted automation possible —
and it's the standard, well-documented way to do it.

> **Platform note:** Creo and CREOSON run on **Windows**. Install and run this
> MCP server on the same Windows machine as Creo (simplest), or run it
> elsewhere and point `CREOSON_HOST` at the Creo workstation.

---

## Prerequisites

1. **Creo Parametric** installed and licensed.
2. **CREOSON** — download the free release for your Creo version from
   [creoson.com](https://www.creoson.com/download/download.shtml) (or
   [GitHub releases](https://github.com/SimplifiedLogic/creoson/releases)).
   Unzip it, then run **`CreosonSetup.exe`**:
   - Point it at your Creo install (the `parametric.bat`/`nitro_proe_remote.bat`
     for your version).
   - Start the CREOSON server — it listens on **port 9056** by default.
3. **Python 3.10+** on the machine that will run this server.
4. An MCP client: **Claude Desktop**, **Claude Code**, or similar.

Start CREOSON (and have Creo running) **before** asking Claude to do anything.

---

## Install

The connector ships as a normal Python package. The easiest path uses
[`uv`](https://docs.astral.sh/uv/):

```bash
# from a checkout of this repo
uv tool install .
# or run without installing:  uvx --from . creo-mcp
```

Or with pip:

```bash
pip install .
# then the `creo-mcp` command is on your PATH
```

Quick sanity check that the server starts (Ctrl-C to stop — it waits for an MCP
client on stdio):

```bash
creo-mcp
```

---

## Configure your MCP client

### Claude Desktop

Edit the config file
(`%APPDATA%\Claude\claude_desktop_config.json` on Windows) and add a `creo`
server. A ready-to-copy version is in
[`examples/claude_desktop_config.json`](examples/claude_desktop_config.json):

```json
{
  "mcpServers": {
    "creo": {
      "command": "creo-mcp",
      "env": {
        "CREOSON_HOST": "localhost",
        "CREOSON_PORT": "9056"
      }
    }
  }
}
```

Restart Claude Desktop; the Creo tools appear in the tools (🔌) menu.

### Claude Code

```bash
claude mcp add creo -- creo-mcp
```

(or add the same block to your Claude Code MCP config).

### Configuration

All settings are environment variables (see [`.env.example`](.env.example)):

| Variable        | Default     | Purpose                                            |
| --------------- | ----------- | -------------------------------------------------- |
| `CREOSON_HOST`  | `localhost` | Host running CREOSON                               |
| `CREOSON_PORT`  | `9056`      | CREOSON port                                       |
| `CREO_VERSION`  | *(unset)*   | Creo major version (7/8/9); needed for a few calls on Creo 7+ |

---

## Tools

| Tool | What it does |
| ---- | ------------ |
| `check_creo_connection` | Verify CREOSON is reachable and whether Creo is running |
| `reconnect` | Re-establish the CREOSON session after a restart |
| `set_working_directory` / `get_working_directory` | Set/read Creo's working folder |
| `list_files` | List `*.prt` / `*.asm` / `*.drw` files in the working folder |
| `open_model` | Open a part, assembly, or drawing |
| `get_active_model` | Report the currently active model |
| `save_model` | Save a model (or the active one) |
| `list_saved_views` | List a model's saved orientations (FRONT, TOP, "Default Orientation", …) |
| **`create_part_drawing`** | **One-shot: create a drawing with standard FRONT/TOP/RIGHT/ISO views** |
| `create_drawing` | Create an empty drawing from a template |
| `add_general_view` | Add a base view at an absolute point |
| `add_projection_view` | Add a projected view relative to a parent view |
| `list_drawing_views` | List views on a drawing |
| `set_view_scale` | Scale one/all views |
| `add_sheet` | Add a drawing sheet |
| `regenerate_drawing` | Regenerate views from the latest geometry |
| `set_parameter` / `list_parameters` | Read/write model parameters (title-block fields) |
| `export_pdf` | Export a drawing/model to PDF |

The headline tool is **`create_part_drawing`**: it creates the drawing from
your template and lays out a third-angle FRONT view plus TOP/RIGHT projections
and an ISO view, then regenerates — the whole "make me a drawing of this part"
request in a single call.

---

## Example prompts

Once configured, just talk to Claude:

> **"Set the working directory to `C:\Creo\projects\bracket`, open
> `bracket.prt`, and make a drawing on the `a_drawing` template with front,
> top, right and iso views. Then export it to PDF."**

Claude will call `set_working_directory` → `open_model` →
`create_part_drawing` → `export_pdf`.

> **"What saved views does the active part have?"** → `list_saved_views`

> **"The iso view is overlapping the front view — give them more room."**
> → re-run `create_part_drawing` with a larger `spacing`, or move views.

> **"Set the part's DESCRIPTION parameter to 'Mounting Bracket' and material
> to '6061-T6', then regenerate the drawing."**
> → `set_parameter` ×2 → `regenerate_drawing`

---

## How drawing layout works

* **Units & placement** — view points are in the drawing's units (inches or mm,
  per the template). The defaults (`base_x=4`, `base_y=3`, `spacing=4`) suit a
  small ANSI A / ISO A4 sheet. For larger parts or sheets, ask Claude to
  increase `spacing` or shift the base point. If a view lands off-sheet or
  overlaps, that's the knob to turn.
* **Projection convention** — `create_part_drawing` follows **third-angle**
  projection (ANSI default): TOP above FRONT, RIGHT to the right of FRONT. The
  actual projected geometry also honours the drawing's projection-type setting
  in Creo.
* **Orientations** — general views need a **saved view name** that exists in the
  model. Standard templates provide FRONT/TOP/RIGHT/etc.; the trimetric default
  is usually `"Default Orientation"`. Use `list_saved_views` to confirm, or
  create/save the orientation you want in Creo first.
* **Templates** — `template` is a drawing template/format on Creo's
  `pro_format_dir` / template search path (e.g. `a_drawing`, or your company
  title block). It is **not** a file path.

---

## Troubleshooting

| Symptom | Fix |
| ------- | --- |
| `Cannot reach the CREOSON server …` | Start `CreosonSetup.exe` and click *Start*; confirm port 9056; check `CREOSON_HOST`. |
| `CREOSON did not return a session id` | Make sure **Creo is running** and CREOSON is attached to it. |
| A view fails: *orientation not found* | Run `list_saved_views`; pass an orientation that exists (or save one in Creo). |
| Views overlap / fall off the sheet | Increase `spacing` or adjust `base_x`/`base_y`. |
| `file_regenerate`/assemble errors on Creo 7+ | Set `CREO_VERSION` to your major version. |
| Template not found | Use a template **name** on Creo's search path, not a path; verify `pro_format_dir`. |

Start with **`check_creo_connection`** — it isolates "is the bridge up?" from
"did the Creo operation fail?"

---

## Development

```bash
uv venv && uv pip install -e ".[dev]"
pytest            # layout geometry tests (no Creo needed)
```

The view-placement math lives in `src/creo_mcp/layout.py` and is unit-tested
without a Creo session; CREOSON calls are isolated in
`src/creo_mcp/connection.py`; the MCP tools are in `src/creo_mcp/server.py`.

---

## License

MIT — see [LICENSE](LICENSE). CREOSON and `creopyson` are separate projects
under their own licenses.
