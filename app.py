import io
from typing import Optional, Tuple

import pandas as pd
import seaborn as sns
import streamlit as st
import altair as alt


st.set_page_config(
    page_title="Explorador de CSV",
    page_icon="📊",
    layout="wide",
    initial_sidebar_state="expanded",
)


@st.cache_data(show_spinner=False)
def load_csv(file_bytes: bytes, sep: Optional[str]) -> pd.DataFrame:
    sample = file_bytes[:10000]
    if sep is None:
        # Tenta detectar separador automaticamente com base na frequência de caracteres comuns
        candidate_separators = [",", ";", "\t", "|"]
        counts = {s: sample.decode(errors="ignore").count(s) for s in candidate_separators}
        sep = max(counts, key=counts.get)
    buffer = io.BytesIO(file_bytes)
    return pd.read_csv(buffer, sep=sep)


@st.cache_data(show_spinner=False)
def load_sample(name: str) -> pd.DataFrame:
    return sns.load_dataset(name)


def get_column_types(df: pd.DataFrame) -> Tuple[list[str], list[str]]:
    numeric_cols = [c for c in df.columns if pd.api.types.is_numeric_dtype(df[c])]
    categorical_cols = [c for c in df.columns if c not in numeric_cols]
    return numeric_cols, categorical_cols


def sidebar_data_selector() -> Optional[pd.DataFrame]:
    st.sidebar.header("Fonte de dados")
    source = st.sidebar.radio(
        "Escolha a fonte:",
        options=["CSV", "Exemplo (Iris)", "Exemplo (Tips)"]
    )

    if source == "CSV":
        uploaded = st.sidebar.file_uploader("Envie um arquivo CSV", type=["csv"]) 
        sep_choice = st.sidebar.selectbox("Separador (auto recomenda)", ["Auto", ",", ";", "\\t", "|"])
        sep = None if sep_choice == "Auto" else ("\t" if sep_choice == "\\t" else sep_choice)
        if uploaded is not None:
            data = uploaded.read()
            try:
                df = load_csv(data, sep)
                return df
            except Exception as exc:
                st.sidebar.error(f"Falha ao ler CSV: {exc}")
                return None
        return None

    if source == "Exemplo (Iris)":
        return load_sample("iris")

    if source == "Exemplo (Tips)":
        return load_sample("tips")

    return None


def render_overview(df: pd.DataFrame) -> None:
    st.subheader("Visão geral")
    c1, c2, c3 = st.columns(3)
    c1.metric("Linhas", f"{len(df):,}")
    c2.metric("Colunas", f"{df.shape[1]:,}")
    mem_mb = df.memory_usage(deep=True).sum() / (1024 * 1024)
    c3.metric("Memória (MB)", f"{mem_mb:.2f}")

    with st.expander("Prévia dos dados"):
        st.dataframe(df.head(100), use_container_width=True)

    numeric_cols, categorical_cols = get_column_types(df)
    st.markdown(
        f"Colunas numéricas: {', '.join(numeric_cols) if numeric_cols else '—'}  "+
        f"Colunas categóricas: {', '.join(categorical_cols) if categorical_cols else '—'}"
    )


def sidebar_simple_filter(df: pd.DataFrame) -> pd.DataFrame:
    st.sidebar.header("Filtro (opcional)")
    column = st.sidebar.selectbox("Coluna para filtrar", options=["Nenhum"] + list(df.columns))
    if column == "Nenhum":
        return df

    series = df[column]
    if pd.api.types.is_numeric_dtype(series):
        min_val = float(pd.to_numeric(series, errors="coerce").min())
        max_val = float(pd.to_numeric(series, errors="coerce").max())
        low, high = st.sidebar.slider(
            "Faixa",
            min_value=min_val,
            max_value=max_val,
            value=(min_val, max_val),
            step=(max((max_val - min_val) / 100.0, 1e-9)),
        )
        mask = series.between(low, high)
        return df[mask]
    else:
        choices = sorted([str(v) for v in series.dropna().unique().tolist()])[:2000]
        selected = st.sidebar.multiselect("Valores", options=choices)
        if not selected:
            return df
        return df[series.astype(str).isin(selected)]


def render_histogram(df: pd.DataFrame) -> None:
    st.subheader("Histograma")
    numeric_cols, categorical_cols = get_column_types(df)
    if not numeric_cols:
        st.info("Não há colunas numéricas para exibir histograma.")
        return

    c1, c2, c3 = st.columns([2, 1, 1])
    with c1:
        x_col = st.selectbox("Coluna", options=numeric_cols, key="hist_x")
    with c2:
        bins = st.slider("Bins", min_value=5, max_value=100, value=30, step=1, key="hist_bins")
    with c3:
        color_col = st.selectbox("Cor (opcional)", options=["Nenhum"] + categorical_cols, key="hist_color")

    base = alt.Chart(df).transform_bin(
        ["bin_min", "bin_max"], x_col, bin={"maxbins": bins}
    ).transform_calculate(
        bin_center="(datum.bin_min + datum.bin_max) / 2"
    )

    color_encoding = alt.Color(color_col) if color_col != "Nenhum" else alt.value("steelblue")

    chart = base.mark_bar(opacity=0.8).encode(
        x=alt.X("bin_center:Q", title=x_col),
        y=alt.Y("count():Q", title="Contagem"),
        color=color_encoding,
        tooltip=[alt.Tooltip("count():Q", title="Contagem")],
    ).properties(height=360)

    st.altair_chart(chart, use_container_width=True)


def render_scatter(df: pd.DataFrame) -> None:
    st.subheader("Dispersão")
    numeric_cols, categorical_cols = get_column_types(df)
    if len(numeric_cols) < 2:
        st.info("São necessárias ao menos duas colunas numéricas para o gráfico de dispersão.")
        return

    c1, c2, c3 = st.columns([2, 2, 1])
    with c1:
        x_col = st.selectbox("Eixo X", options=numeric_cols, key="scatter_x")
    with c2:
        y_col = st.selectbox("Eixo Y", options=[c for c in numeric_cols if c != x_col], key="scatter_y")
    with c3:
        color_col = st.selectbox("Cor (opcional)", options=["Nenhum"] + categorical_cols, key="scatter_color")

    color_encoding = alt.Color(color_col) if color_col != "Nenhum" else alt.value("#3182bd")

    chart = alt.Chart(df).mark_circle(size=60, opacity=0.6).encode(
        x=alt.X(f"{x_col}:Q"),
        y=alt.Y(f"{y_col}:Q"),
        color=color_encoding,
        tooltip=[x_col, y_col] + ([color_col] if color_col != "Nenhum" else []),
    ).interactive().properties(height=420)

    st.altair_chart(chart, use_container_width=True)


def render_download(df: pd.DataFrame) -> None:
    st.subheader("Download")
    csv_bytes = df.to_csv(index=False).encode("utf-8")
    st.download_button(
        label="Baixar CSV filtrado",
        data=csv_bytes,
        file_name="dados_filtrados.csv",
        mime="text/csv",
        use_container_width=True,
    )


def main() -> None:
    st.title("📊 Explorador de CSV com Streamlit")
    st.caption("Envie um CSV ou use um dataset de exemplo para explorar rapidamente.")

    df = sidebar_data_selector()
    if df is None:
        st.info("Selecione uma fonte de dados na barra lateral para começar.")
        return

    # Filtro simples
    filtered_df = sidebar_simple_filter(df)

    render_overview(filtered_df)

    st.divider()
    render_histogram(filtered_df)

    st.divider()
    render_scatter(filtered_df)

    st.divider()
    render_download(filtered_df)


if __name__ == "__main__":
    main()

