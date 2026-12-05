"""Download the latest mermaid.min.js into the bundled assets. Run before releasing: python build_script/update_mermaid_js.py"""
import urllib.request
from pathlib import Path

URL = "https://cdn.jsdelivr.net/npm/mermaid@11/dist/mermaid.min.js"  # change the major version to upgrade
DST = Path(__file__).parent.parent / "src/ml_writing_helper/converter/assets/mermaid.min.js"

with urllib.request.urlopen(URL, timeout=60) as r:
    DST.write_bytes(r.read())
print(f"Updated {DST} ({DST.stat().st_size} bytes)")
