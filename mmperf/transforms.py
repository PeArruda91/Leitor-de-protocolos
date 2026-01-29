import re
import json
import hashlib
import pandas as pd

def collapse_spaces(s: str) -> str:
    return re.sub(r"\s+", " ", (s or "").strip())

def normalize_name(s: str, mode: str, kind: str) -> str:
    """
    mode:
      - "Somente limpar espaços"
      - "Padronizar caixa"
    kind:
      - "titular" (empresa -> UPPER)
      - "procurador" (pessoa -> Title Case)
    """
    s = collapse_spaces(s)
    if mode == "Somente limpar espaços":
        return s
    if kind == "titular":
        return s.upper()
    return s.title()

def df_normalize_raw(df: pd.DataFrame) -> pd.DataFrame:
    if df is None or df.empty:
        return pd.DataFrame(columns=["arquivo", "protocolo", "titular", "procurador"])
    df = df.copy()
    for col in ["arquivo", "protocolo", "titular", "procurador"]:
        if col not in df.columns:
            df[col] = ""
        df[col] = df[col].fillna("").astype(str).str.strip()
    return df

def add_normalized_columns(df: pd.DataFrame, name_mode: str) -> pd.DataFrame:
    df = df.copy()
    df["titular_norm"] = df["titular"].apply(lambda x: normalize_name(x, name_mode, "titular"))
    df["procurador_norm"] = df["procurador"].apply(lambda x: normalize_name(x, name_mode, "procurador"))
    return df

def export_csv_bytes(df: pd.DataFrame) -> bytes:
    return df.to_csv(index=False).encode("utf-8")

def export_json_bytes(df: pd.DataFrame) -> bytes:
    return json.dumps(df.to_dict(orient="records"), ensure_ascii=False, indent=2).encode("utf-8")

def file_sha256(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()

# ---- Anti-LayoutError no PDF (deduplicado) ----
def truncate_for_pdf(s: str, max_chars: int = 600) -> str:
    s = "" if s is None else str(s)
    s = re.sub(r"\s+", " ", s).strip()
    if len(s) <= max_chars:
        return s
    return s[:max_chars].rstrip() + "… (truncado no PDF; veja CSV/JSON para completo)"

def shrink_dedup_fields_for_pdf(df: pd.DataFrame) -> pd.DataFrame:
    df_pdf = df.copy()
    if "protocolos" in df_pdf.columns:
        df_pdf["protocolos"] = df_pdf["protocolos"].apply(lambda x: truncate_for_pdf(x, 650))
    if "procuradores" in df_pdf.columns:
        df_pdf["procuradores"] = df_pdf["procuradores"].apply(lambda x: truncate_for_pdf(x, 450))
    if "arquivos" in df_pdf.columns:
        df_pdf["arquivos"] = df_pdf["arquivos"].apply(lambda x: truncate_for_pdf(x, 450))
    if "titular" in df_pdf.columns:
        df_pdf["titular"] = df_pdf["titular"].apply(lambda x: truncate_for_pdf(x, 180))
    return df_pdf
