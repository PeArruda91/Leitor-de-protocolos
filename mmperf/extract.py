import re
import fitz  # PyMuPDF

PROTO_RE = re.compile(r"^\s*(\d{9})\b")  # 9 dígitos no começo da linha
TITULAR_RE = re.compile(r"^\s*Titular:\s*(.+?)\s*$", re.IGNORECASE)
PROCURADOR_RE = re.compile(r"^\s*Procurador:\s*(.+?)\s*$", re.IGNORECASE)

def extract_records_from_bytes(pdf_bytes: bytes, filename: str) -> list[dict]:
    """
    Extrai registros: protocolo (9 dígitos no início da linha), titular e procurador.
    Requer PDF com camada de texto.
    """
    doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    records: list[dict] = []
    current: dict | None = None

    for page in doc:
        text = page.get_text("text") or ""
        for raw_line in text.splitlines():
            line = raw_line.strip()
            if not line:
                continue

            m = PROTO_RE.match(line)
            if m:
                if current:
                    records.append(current)
                current = {"arquivo": filename, "protocolo": m.group(1), "titular": "", "procurador": ""}
                continue

            if current:
                mt = TITULAR_RE.match(line)
                if mt and not current["titular"]:
                    current["titular"] = mt.group(1).strip()
                    continue

                mp = PROCURADOR_RE.match(line)
                if mp and not current["procurador"]:
                    current["procurador"] = mp.group(1).strip()
                    continue

    if current:
        records.append(current)

    return records
