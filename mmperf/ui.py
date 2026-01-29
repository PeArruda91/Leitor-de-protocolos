import re
import uuid
from datetime import datetime
from pathlib import Path

import pandas as pd
import streamlit as st
from reportlab.platypus.doctemplate import LayoutError

from .branding import (
    BRAND_GOLD_HEX, BRAND_BLACK_HEX, BRAND_BLACK_2_HEX, BRAND_WHITE_HEX, BRAND_SOFT_HEX,
    BRAND_TITLE_PDF, APP_TITLE, APP_CAPTION
)
from .extract import extract_records_from_bytes
from .sessions_store import (
    list_saved_sessions, load_session_from_disk, save_session_to_disk,
    delete_session_from_disk, session_files_path
)
from .transforms import (
    df_normalize_raw, add_normalized_columns, export_csv_bytes, export_json_bytes, file_sha256
)
from .pdf_export import build_session_pdf_bytes_premium


def ensure_state():
    if "active_session" not in st.session_state:
        st.session_state.active_session = None
    if "df" not in st.session_state:
        st.session_state.df = pd.DataFrame(columns=["arquivo", "protocolo", "titular", "procurador"])
    if "file_names" not in st.session_state:
        st.session_state.file_names = []
    if "saved_pdf_paths" not in st.session_state:
        st.session_state.saved_pdf_paths = []
    if "processing" not in st.session_state:
        st.session_state.processing = False
    if "name_mode" not in st.session_state:
        st.session_state.name_mode = "Somente limpar espaços"
    if "apply_normalization_to_display" not in st.session_state:
        st.session_state.apply_normalization_to_display = False
    if "pdf_bytes_detalhado" not in st.session_state:
        st.session_state.pdf_bytes_detalhado = None
    if "pdf_bytes_dedup" not in st.session_state:
        st.session_state.pdf_bytes_dedup = None


def inject_css():
    st.markdown(f"""
    <style>
    :root{{
      --gold:{BRAND_GOLD_HEX};
      --black:{BRAND_BLACK_HEX};
      --black2:{BRAND_BLACK_2_HEX};
      --soft:{BRAND_SOFT_HEX};
      --white:{BRAND_WHITE_HEX};
    }}
    .stApp {{ background: var(--black); color: var(--white); }}

    section[data-testid="stSidebar"]{{ background: var(--black2); border-right: 1px solid rgba(255,255,255,0.06); }}
    section[data-testid="stSidebar"] *{{ color: var(--white) !important; }}
    section[data-testid="stSidebar"] a{{ color: var(--gold) !important; }}

    h1, h2, h3, p, label, span {{ color: var(--white) !important; }}
    h1::after{{
      content:"";
      display:block;
      height:3px;
      width:110px;
      background: var(--gold);
      margin-top:10px;
      border-radius:4px;
    }}

    div[data-testid="stExpander"]{{
      border: 1px solid rgba(200,169,81,0.22);
      border-radius: 12px;
      overflow: hidden;
      background: var(--black2);
    }}
    div[data-testid="stExpander"] summary{{ background: rgba(255,255,255,0.03); }}

    div[data-testid="stDataFrame"]{{
      border: 1px solid rgba(200,169,81,0.18);
      border-radius: 12px;
      overflow: hidden;
      background: var(--black2);
    }}

    .stButton>button{{
      border-radius: 10px;
      border: 1px solid rgba(255,255,255,0.10);
      padding: 0.6rem 1rem;
      background: rgba(255,255,255,0.04);
      color: var(--white);
    }}
    .stButton>button[kind="primary"]{{
      background: var(--gold);
      color: #111;
      border: 1px solid rgba(0,0,0,0.25);
      font-weight: 800;
    }}
    .stButton>button[kind="primary"]:hover{{ filter: brightness(0.96); }}
    </style>
    """, unsafe_allow_html=True)


def process_uploaded_files(files, save_pdfs: bool, progress_bar, status_box):
    active = st.session_state.active_session
    if not active:
        return None

    all_records = []
    file_names = []
    saved_paths = []

    total = len(files)
    sess_files_dir = session_files_path(active["id"])

    for i, f in enumerate(files, start=1):
        status_box.write(f"Processando: {f.name} ({i}/{total})")
        b = f.read()
        file_names.append(f.name)

        all_records.extend(extract_records_from_bytes(b, f.name))

        if save_pdfs:
            h = file_sha256(b)[:12]
            safe_name = re.sub(r"[^a-zA-Z0-9._-]+", "_", f.name)
            out = sess_files_dir / f"{h}__{safe_name}"
            out.write_bytes(b)
            saved_paths.append(str(out))

        progress_bar.progress(int(i * 100 / total))

    df = df_normalize_raw(pd.DataFrame(all_records))

    st.session_state.df = df
    st.session_state.file_names = file_names
    if save_pdfs:
        st.session_state.saved_pdf_paths = saved_paths

    active["file_names"] = file_names
    active["rows"] = df.to_dict(orient="records")
    active["saved_pdf_paths"] = st.session_state.saved_pdf_paths
    active["settings"] = {
        "name_mode": st.session_state.name_mode,
        "apply_normalization_to_display": st.session_state.apply_normalization_to_display,
    }

    status_box.write("Concluído.")
    return df


def reprocess_session(progress_bar, status_box):
    active = st.session_state.active_session
    if not active:
        return None

    paths = active.get("saved_pdf_paths") or st.session_state.saved_pdf_paths
    paths = [p for p in paths if p and Path(p).exists()]

    if not paths:
        st.warning("Esta sessão não tem PDFs salvos. Ative 'Salvar PDFs na sessão' e processe novamente.")
        return None

    all_records = []
    file_names = []
    total = len(paths)

    for i, p in enumerate(paths, start=1):
        pth = Path(p)
        status_box.write(f"Reprocessando: {pth.name} ({i}/{total})")
        b = pth.read_bytes()

        name = pth.name.split("__", 1)[-1] if "__" in pth.name else pth.name
        file_names.append(name)

        all_records.extend(extract_records_from_bytes(b, name))
        progress_bar.progress(int(i * 100 / total))

    df = df_normalize_raw(pd.DataFrame(all_records))

    st.session_state.df = df
    st.session_state.file_names = file_names

    active["file_names"] = file_names
    active["rows"] = df.to_dict(orient="records")

    status_box.write("Reprocessamento concluído.")
    return df


def render_app():
    ensure_state()
    st.title(APP_TITLE)
    st.caption(APP_CAPTION)
    inject_css()

    # Sidebar: Sessões
    with st.sidebar:
        st.header("Sessões")

        saved = list_saved_sessions()
        options = ["(Nenhuma)"] + [f'{s["name"]} — {s["id"]}' for s in saved]
        selected = st.selectbox("Carregar sessão salva", options, index=0)

        cA, cB = st.columns(2)
        with cA:
            if st.button("Carregar", use_container_width=True):
                if selected != "(Nenhuma)":
                    sid = selected.split("—")[-1].strip()
                    loaded = load_session_from_disk(sid)
                    if loaded:
                        st.session_state.active_session = loaded
                        st.session_state.file_names = loaded.get("file_names", [])
                        st.session_state.saved_pdf_paths = loaded.get("saved_pdf_paths", [])
                        st.session_state.df = df_normalize_raw(pd.DataFrame(loaded.get("rows", [])))

                        settings = loaded.get("settings", {})
                        st.session_state.name_mode = settings.get("name_mode", st.session_state.name_mode)
                        st.session_state.apply_normalization_to_display = settings.get(
                            "apply_normalization_to_display",
                            st.session_state.apply_normalization_to_display
                        )

                        st.session_state.pdf_bytes_detalhado = None
                        st.session_state.pdf_bytes_dedup = None
                    else:
                        st.warning("Sessão não encontrada no disco.")

        with cB:
            if st.button("Deletar", use_container_width=True):
                if selected != "(Nenhuma)":
                    sid = selected.split("—")[-1].strip()
                    delete_session_from_disk(sid)
                    if st.session_state.active_session and st.session_state.active_session.get("id") == sid:
                        st.session_state.active_session = None
                        st.session_state.df = pd.DataFrame(columns=["arquivo", "protocolo", "titular", "procurador"])
                        st.session_state.file_names = []
                        st.session_state.saved_pdf_paths = []
                        st.session_state.pdf_bytes_detalhado = None
                        st.session_state.pdf_bytes_dedup = None
                    st.rerun()

        st.divider()
        st.subheader("Nova sessão")
        default_name = f"Sessão {datetime.now().strftime('%Y-%m-%d %H:%M')}"
        new_name = st.text_input("Nome", value=default_name)

        if st.button("Criar nova sessão", type="primary", use_container_width=True):
            sid = uuid.uuid4().hex[:12]
            st.session_state.active_session = {
                "id": sid,
                "name": new_name.strip() or default_name,
                "created_at": datetime.now().isoformat(timespec="seconds"),
                "file_names": [],
                "rows": [],
                "saved_pdf_paths": [],
                "settings": {},
            }
            st.session_state.df = pd.DataFrame(columns=["arquivo", "protocolo", "titular", "procurador"])
            st.session_state.file_names = []
            st.session_state.saved_pdf_paths = []
            st.session_state.pdf_bytes_detalhado = None
            st.session_state.pdf_bytes_dedup = None
            st.rerun()

    # Sessão ativa
    active = st.session_state.active_session
    if not active:
        st.info("Crie uma nova sessão (barra lateral) ou carregue uma existente.")
        st.stop()

    st.subheader(f"Sessão ativa: {active['name']}  •  ID: {active['id']}")

    # Configs
    with st.expander("Configurações de qualidade de vida", expanded=True):
        c1, c2, c3 = st.columns([3, 3, 4])
        with c1:
            st.session_state.name_mode = st.selectbox(
                "Tratamento de nomes",
                ["Somente limpar espaços", "Padronizar caixa"],
                index=0 if st.session_state.name_mode == "Somente limpar espaços" else 1
            )
        with c2:
            st.session_state.apply_normalization_to_display = st.checkbox(
                "Aplicar tratamento também na exibição (UI/Export)",
                value=st.session_state.apply_normalization_to_display
            )
        with c3:
            view_mode = st.radio(
                "Modo de visualização",
                ["Detalhado (por protocolo)", "Deduplicado (por titular)"],
                horizontal=True,
                index=1
            )

    # Upload e ações
    files = st.file_uploader("Carregar PDF(s) para esta sessão", type=["pdf"], accept_multiple_files=True)

    cA, cB, cC, _ = st.columns([2, 2, 2, 6])
    with cA:
        save_pdfs = st.checkbox("Salvar PDFs na sessão (opcional)", value=False)
    with cB:
        processar = st.button("Processar PDFs", type="primary", use_container_width=True, disabled=st.session_state.processing)
    with cC:
        reprocessar = st.button("Reprocessar sessão (PDFs salvos)", use_container_width=True, disabled=st.session_state.processing)

    colS1, _ = st.columns([2, 8])
    with colS1:
        salvar = st.button("Salvar sessão", use_container_width=True, disabled=st.session_state.processing)

    status_box = st.empty()
    progress_bar = st.progress(0)

    if processar:
        if not files:
            st.warning("Carregue pelo menos 1 PDF.")
        else:
            st.session_state.processing = True
            try:
                progress_bar.progress(0)
                status_box.write("Iniciando processamento...")
                df_new = process_uploaded_files(files, save_pdfs, progress_bar, status_box)
                save_session_to_disk(active)
                st.session_state.pdf_bytes_detalhado = None
                st.session_state.pdf_bytes_dedup = None
                if df_new is not None:
                    st.success(f"Processado: {len(st.session_state.file_names)} arquivo(s), {len(df_new)} registro(s).")
            finally:
                st.session_state.processing = False
                progress_bar.progress(100)

    if reprocessar:
        st.session_state.processing = True
        try:
            progress_bar.progress(0)
            status_box.write("Iniciando reprocessamento...")
            df_new = reprocess_session(progress_bar, status_box)
            if df_new is not None:
                save_session_to_disk(active)
                st.session_state.pdf_bytes_detalhado = None
                st.session_state.pdf_bytes_dedup = None
                st.success(f"Reprocessado: {len(st.session_state.file_names)} arquivo(s), {len(df_new)} registro(s).")
        finally:
            st.session_state.processing = False
            progress_bar.progress(100)

    if salvar:
        df_now = df_normalize_raw(st.session_state.df)
        active["file_names"] = st.session_state.file_names
        active["rows"] = df_now.to_dict(orient="records")
        active["saved_pdf_paths"] = st.session_state.saved_pdf_paths
        active["settings"] = {
            "name_mode": st.session_state.name_mode,
            "apply_normalization_to_display": st.session_state.apply_normalization_to_display,
        }
        path = save_session_to_disk(active)
        st.success(f"Sessão salva em: {path}")

    # Dados
    df = df_normalize_raw(st.session_state.df)

    st.divider()
    st.write("Arquivos na sessão:", ", ".join(st.session_state.file_names) if st.session_state.file_names else "—")
    st.write("PDFs salvos:", "Sim" if (active.get("saved_pdf_paths") or st.session_state.saved_pdf_paths) else "Não")

    if df.empty:
        st.warning("Ainda não há dados extraídos nesta sessão. Carregue PDF(s) e clique em **Processar PDFs**.")
        st.stop()

    df2 = add_normalized_columns(df, st.session_state.name_mode)

    if st.session_state.apply_normalization_to_display:
        df2["titular"] = df2["titular_norm"]
        df2["procurador"] = df2["procurador_norm"]

    # Filtros
    st.subheader("Filtros")

    fc1, fc2, fc3 = st.columns(3)
    with fc1:
        filtro_protocolo = st.text_input("Filtrar por protocolo (contém)")
    with fc2:
        titulares = sorted([t for t in df2["titular_norm"].unique().tolist() if t != ""])
        opcoes_titular = ["(Todos)"] + titulares
        filtro_titular = st.selectbox("Filtrar titular", opcoes_titular, index=0)
    with fc3:
        procuradores = sorted([p for p in df2["procurador_norm"].unique().tolist() if p != ""])
        opcoes_proc = ["(Todos)", "(Sem procurador)"] + procuradores
        filtro_procurador = st.selectbox("Filtrar procurador", opcoes_proc, index=0)

    filtered = df2.copy()
    if filtro_protocolo:
        filtered = filtered[filtered["protocolo"].astype(str).str.contains(filtro_protocolo, na=False)]
    if filtro_titular != "(Todos)":
        filtered = filtered[filtered["titular_norm"] == filtro_titular]
    if filtro_procurador == "(Sem procurador)":
        filtered = filtered[filtered["procurador_norm"] == ""]
    elif filtro_procurador != "(Todos)":
        filtered = filtered[filtered["procurador_norm"] == filtro_procurador]

    st.subheader("Resultados")
    if filtered.empty:
        st.write("Encontrados: **0**")
        st.stop()

    generated_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    pdf_filters = {
        "protocolo_contém": filtro_protocolo or "(vazio)",
        "titular": filtro_titular,
        "procurador": filtro_procurador,
    }

    try:
        if view_mode.startswith("Detalhado"):
            show_df = filtered[["arquivo", "protocolo", "titular", "procurador"]].copy()
            st.write(f"Registros (detalhado): **{len(show_df)}**")
            st.dataframe(show_df, use_container_width=True, hide_index=True)

            st.subheader("Exportar (detalhado)")
            d1, d2 = st.columns(2)
            with d1:
                st.download_button("Baixar CSV", data=export_csv_bytes(show_df),
                                   file_name=f"{active['id']}_detalhado.csv", mime="text/csv", use_container_width=True)
            with d2:
                st.download_button("Baixar JSON", data=export_json_bytes(show_df),
                                   file_name=f"{active['id']}_detalhado.json", mime="application/json", use_container_width=True)

            st.divider()
            st.markdown("### PDF da sessão (detalhado)")

            if st.button("Gerar PDF (detalhado)", use_container_width=True, disabled=st.session_state.processing):
                meta_lines = [
                    f"<b>Sessão:</b> {active['name']}  •  <b>ID:</b> {active['id']}",
                    f"<b>Gerado em:</b> {generated_at}",
                    f"<b>Arquivos na sessão:</b> {len(st.session_state.file_names)}",
                    f"<b>Registros (após filtros):</b> {len(show_df)}",
                    f"<b>Tratamento de nomes:</b> {st.session_state.name_mode}",
                    f"<b>Aplicar na exibição/export:</b> {'Sim' if st.session_state.apply_normalization_to_display else 'Não'}",
                    f"<b>Filtros:</b> protocolo contém = {pdf_filters['protocolo_contém']} | titular = {pdf_filters['titular']} | procurador = {pdf_filters['procurador']}",
                ]
                st.session_state.pdf_bytes_detalhado = build_session_pdf_bytes_premium(
                    brand_title=BRAND_TITLE_PDF,
                    report_title="Relatório da Sessão (Detalhado)",
                    meta_lines=meta_lines,
                    df_out=show_df,
                    mode_label="Detalhado (por protocolo)",
                )
                st.success("PDF gerado. Use o botão abaixo para baixar.")

            if st.session_state.pdf_bytes_detalhado:
                st.download_button("Baixar PDF gerado (detalhado)",
                                   data=st.session_state.pdf_bytes_detalhado,
                                   file_name=f"{active['id']}_detalhado.pdf",
                                   mime="application/pdf",
                                   use_container_width=True)

        else:
            grouped = (
                filtered.groupby("titular_norm", dropna=False, as_index=False)
                .agg(
                    titular=("titular", "first"),
                    protocolos=("protocolo", lambda s: ", ".join(sorted(set(map(str, s))))),
                    qtd_protocolos=("protocolo", lambda s: len(set(map(str, s)))),
                    procuradores=("procurador", lambda s: ", ".join(sorted(set([x for x in map(str, s) if x.strip()])))),
                    arquivos=("arquivo", lambda s: ", ".join(sorted(set(map(str, s))))),
                )
            )
            out_df = grouped[["titular", "qtd_protocolos", "protocolos", "procuradores", "arquivos"]].copy()

            st.write(f"Titulares (únicos): **{len(out_df)}**")
            st.dataframe(out_df, use_container_width=True, hide_index=True)

            st.subheader("Exportar (deduplicado por titular)")
            d1, d2 = st.columns(2)
            with d1:
                st.download_button("Baixar CSV", data=export_csv_bytes(out_df),
                                   file_name=f"{active['id']}_titulares_unicos.csv", mime="text/csv", use_container_width=True)
            with d2:
                st.download_button("Baixar JSON", data=export_json_bytes(out_df),
                                   file_name=f"{active['id']}_titulares_unicos.json", mime="application/json", use_container_width=True)

            st.divider()
            st.markdown("### PDF da sessão (deduplicado)")

            if st.button("Gerar PDF (deduplicado)", use_container_width=True, disabled=st.session_state.processing):
                meta_lines = [
                    f"<b>Sessão:</b> {active['name']}  •  <b>ID:</b> {active['id']}",
                    f"<b>Gerado em:</b> {generated_at}",
                    f"<b>Arquivos na sessão:</b> {len(st.session_state.file_names)}",
                    f"<b>Titulares únicos (após filtros):</b> {len(out_df)}",
                    f"<b>Tratamento de nomes:</b> {st.session_state.name_mode}",
                    f"<b>Aplicar na exibição/export:</b> {'Sim' if st.session_state.apply_normalization_to_display else 'Não'}",
                    f"<b>Filtros:</b> protocolo contém = {pdf_filters['protocolo_contém']} | titular = {pdf_filters['titular']} | procurador = {pdf_filters['procurador']}",
                ]
                st.session_state.pdf_bytes_dedup = build_session_pdf_bytes_premium(
                    brand_title=BRAND_TITLE_PDF,
                    report_title="Relatório da Sessão (Deduplicado)",
                    meta_lines=meta_lines,
                    df_out=out_df,
                    mode_label="Deduplicado (por titular)",
                )
                st.success("PDF gerado. Use o botão abaixo para baixar.")

            if st.session_state.pdf_bytes_dedup:
                st.download_button("Baixar PDF gerado (deduplicado)",
                                   data=st.session_state.pdf_bytes_dedup,
                                   file_name=f"{active['id']}_titulares_unicos.pdf",
                                   mime="application/pdf",
                                   use_container_width=True)

    except LayoutError:
        st.error(
            "Não foi possível gerar o PDF por excesso de conteúdo em alguma célula. "
            "CSV/JSON permanecem completos. "
            "Se quiser, eu ativo um modo 'Top 10 protocolos' no PDF deduplicado."
        )
