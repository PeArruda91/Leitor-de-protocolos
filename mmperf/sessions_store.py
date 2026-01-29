import json
from pathlib import Path

SESS_DIR = Path("sessions")
FILES_DIR = SESS_DIR / "files"
SESS_DIR.mkdir(exist_ok=True)
FILES_DIR.mkdir(exist_ok=True)

def list_saved_sessions():
    sessions = []
    for p in sorted(SESS_DIR.glob("*.json"), key=lambda x: x.stat().st_mtime, reverse=True):
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
            sessions.append({
                "id": data.get("id", p.stem),
                "name": data.get("name", p.stem),
                "created_at": data.get("created_at", ""),
                "path": str(p),
            })
        except Exception:
            continue
    return sessions

def session_json_path(session_id: str) -> Path:
    return SESS_DIR / f"{session_id}.json"

def session_files_path(session_id: str) -> Path:
    p = FILES_DIR / session_id
    p.mkdir(parents=True, exist_ok=True)
    return p

def save_session_to_disk(session_dict: dict):
    sid = session_dict["id"]
    path = session_json_path(sid)
    path.write_text(json.dumps(session_dict, ensure_ascii=False, indent=2), encoding="utf-8")
    return path

def load_session_from_disk(session_id: str) -> dict | None:
    path = session_json_path(session_id)
    if not path.exists():
        return None
    return json.loads(path.read_text(encoding="utf-8"))

def delete_session_from_disk(session_id: str):
    path = session_json_path(session_id)
    if path.exists():
        path.unlink()

    # apaga PDFs salvos
    p = FILES_DIR / session_id
    if p.exists() and p.is_dir():
        for f in p.glob("*"):
            try:
                f.unlink()
            except Exception:
                pass
        try:
            p.rmdir()
        except Exception:
            pass
