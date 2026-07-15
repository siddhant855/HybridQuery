import streamlit as st
st.set_page_config(page_title='HybridQuery Platform', page_icon=None, layout='wide', initial_sidebar_state='expanded')
if 'project_id' not in st.session_state:
    st.session_state.project_id = 'default_project'
if 'db_connected' not in st.session_state:
    st.session_state.db_connected = False
if 'docs_uploaded' not in st.session_state:
    st.session_state.docs_uploaded = []
if 'chat_history' not in st.session_state:
    st.session_state.chat_history = []
if 'schema_info' not in st.session_state:
    st.session_state.schema_info = []
st.title(' HybridQuery')
st.subheader('Domain-Agnostic Text-to-SQL + RAG Intelligence Platform')
st.write('HybridQuery intelligently routes your natural language questions to a **SQL Agent** for structured data, a **RAG Agent** for unstructured documents, or combines them for deep, hybrid insights.')
st.divider()
col1, col2, col3 = st.columns(3)
with col1:
    with st.container(border=True):
        st.subheader(' Connect Data')
        st.write('Link your PostgreSQL or MySQL database and upload PDFs, Excel sheets, and documents.')
        if st.session_state.db_connected or st.session_state.docs_uploaded:
            st.success(' Data Connected')
        else:
            st.warning(' No Data Connected')
        st.page_link("pages/Connect_Data.py", label="Manage Connections")
with col2:
    with st.container(border=True):
        st.subheader(' Ask Questions')
        st.write('Query your connected data using natural language. Get answers with SQL and document provenance.')
        st.info(f' {len(st.session_state.chat_history)} Messages in History')
        st.page_link("pages/Query.py", label="Open Chat")
with col3:
    with st.container(border=True):
        st.subheader(' Analytics & Eval')
        st.write('Monitor query costs, guardrail blocks, and benchmark agent performance (Valid SQL, Faithfulness).')
        st.info(' Guardrails Active')
        st.page_link("pages/Analytics.py", label="View Dashboards")
st.divider()
with st.expander('Show System Architecture & Status', expanded=False):
    st.markdown('\n        - **Routing Layer**: Llama-3.1-8b determines if the question requires DB (SQL), Docs (RAG), or Both.\n        - **Guardrails**: Presidio (PII redaction) & Llama-guard-3 (Injection detection).\n        - **Generation**: Llama-3.3-70b generates SQL and synthesizes final answers.\n        - **Execution**: Safe, read-only isolated query execution via SQLAlchemy.\n        ')