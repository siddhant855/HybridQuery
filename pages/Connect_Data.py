import streamlit as st
import time
import traceback
st.set_page_config(page_title='Connect Data · HybridQuery', page_icon=None, layout='wide', initial_sidebar_state='expanded')
for key, default in {'db_connected': False, 'db_dialect': None, 'db_host': None, 'db_port': None, 'db_name': None, 'db_user': None, 'connection_manager': None, 'schema_info': None, 'schema_columns': [], 'docs_uploaded': [], 'total_chunks': 0, 'project_id': None, 'chat_history': [], 'total_queries': 0}.items():
    if key not in st.session_state:
        st.session_state[key] = default
st.header(' Connect Your Data')
st.write('Link a database for SQL queries, upload documents for RAG retrieval, or both for Hybrid intelligence.')
tab_db, tab_docs = st.tabs(['  Database Connection', '  Document Upload'])
with tab_db:
    st.markdown('<br>', unsafe_allow_html=True)
    with st.container():
        st.subheader('Connection Details')
        dialect = st.selectbox('Database Dialect', options=['PostgreSQL', 'MySQL'], index=0, help='Choose your database engine.')
        col_host, col_port = st.columns([3, 1])
        with col_host:
            host = st.text_input('Host', value='localhost', placeholder='e.g. db.example.com')
        with col_port:
            default_port = 5432 if dialect == 'PostgreSQL' else 3306
            port = st.text_input('Port', value=str(default_port), placeholder=str(default_port))
        col_user, col_db = st.columns(2)
        with col_user:
            username = st.text_input('Username', placeholder='e.g. postgres')
        with col_db:
            database = st.text_input('Database Name', placeholder='e.g. my_app_db')
        password = st.text_input('Password', type='password', placeholder='••••••••')
    st.markdown('<br>', unsafe_allow_html=True)
    col_btn, col_spacer = st.columns([1, 3])
    with col_btn:
        test_clicked = st.button(' Test Connection', type='primary', use_container_width=True)
    if test_clicked:
        if not all([host, port, username, database, password]):
            st.error('Please fill in all connection fields before testing.')
        else:
            with st.status('Connecting to database...', expanded=True) as status:
                try:
                    st.write(' Establishing connection…')
                    time.sleep(0.3)
                    from src.db.connection_manager import ConnectionManager
                    dialect_key = 'postgresql' if dialect == 'PostgreSQL' else 'mysql'
                    conn_mgr = ConnectionManager(dialect=dialect_key, host=host, port=int(port), username=username, password=password, database=database)
                    conn_mgr.connect()
                    conn_mgr.test_connection()
                    st.write(' Connection established!')
                    st.write(' Introspecting schema…')
                    from src.db.schema_introspector import SchemaIntrospector
                    introspector = SchemaIntrospector(conn_mgr)
                    schema_data = introspector.introspect()
                    st.write(f' Discovered {len(schema_data)} tables')
                    st.session_state.db_connected = True
                    st.session_state.db_dialect = dialect
                    st.session_state.db_host = host
                    st.session_state.db_port = port
                    st.session_state.db_name = database
                    st.session_state.db_user = username
                    st.session_state.connection_manager = conn_mgr
                    st.session_state.schema_info = schema_data
                    columns = []
                    if isinstance(schema_data, list):
                        for table in schema_data:
                            tname = table.get('table_name', table.get('name', ''))
                            for col in table.get('columns', []):
                                cname = col.get('column_name', col.get('name', ''))
                                columns.append(f'{tname}.{cname}')
                    st.session_state.schema_columns = columns
                    status.update(label='Connected successfully!', state='complete')
                except Exception as exc:
                    status.update(label='Connection failed', state='error')
                    st.error(f'**Connection failed:** {exc}')
                    st.code(traceback.format_exc(), language='text')
    if st.session_state.db_connected and st.session_state.schema_info:
        st.subheader(' Introspected Schema')
        st.write('Tables and columns discovered in your database. Expand a table for column details.')
        st.success(f' **{st.session_state.db_dialect}** · {st.session_state.db_host}:{st.session_state.db_port} / {st.session_state.db_name}')
        schema_data = st.session_state.schema_info
        if isinstance(schema_data, list):
            for table in schema_data:
                tname = table.get('table_name', table.get('name', 'unknown'))
                columns = table.get('columns', [])
                with st.expander(f'  **{tname}**  ({len(columns)} columns)', expanded=False):
                    if columns:
                        import pandas as pd
                        df = pd.DataFrame(columns)
                        display_cols = []
                        for c in ['column_name', 'name']:
                            if c in df.columns:
                                display_cols.append(c)
                                break
                        for c in ['data_type', 'type']:
                            if c in df.columns:
                                display_cols.append(c)
                                break
                        for c in ['nullable', 'is_nullable']:
                            if c in df.columns:
                                display_cols.append(c)
                                break
                        for c in ['description', 'comment']:
                            if c in df.columns:
                                display_cols.append(c)
                                break
                        if display_cols:
                            st.dataframe(df[display_cols], use_container_width=True, hide_index=True)
                        else:
                            st.dataframe(df, use_container_width=True, hide_index=True)
                    else:
                        st.caption('No columns found.')
        elif isinstance(schema_data, dict):
            for tname, columns in schema_data.items():
                with st.expander(f'  **{tname}**', expanded=False):
                    if isinstance(columns, list):
                        import pandas as pd
                        st.dataframe(pd.DataFrame(columns), use_container_width=True, hide_index=True)
                    else:
                        st.write(columns)
        else:
            st.json(schema_data)
    elif not st.session_state.db_connected:
        st.info(' **No database connected**\nEnter your database credentials above and click **Test Connection** to discover your schema.')
with tab_docs:
    st.markdown('<br>', unsafe_allow_html=True)
    st.subheader('Upload Documents')
    st.write('Upload PDF, DOCX, Excel, or CSV files. They will be parsed, chunked, embedded, and stored for retrieval-augmented generation.')
    uploaded_files = st.file_uploader('Drop files here or click to browse', accept_multiple_files=True, type=['pdf', 'docx', 'xlsx', 'xls', 'csv'], help='Supported: PDF, DOCX, XLSX, XLS, CSV. Max 50 MB per file.')
    if uploaded_files:
        st.markdown('<br>', unsafe_allow_html=True)
        col_upload_btn, _ = st.columns([1, 3])
        with col_upload_btn:
            ingest_clicked = st.button(' Ingest Files', type='primary', use_container_width=True)
        if ingest_clicked:
            results = []
            progress_bar = st.progress(0, text='Starting ingestion…')
            for i, uploaded_file in enumerate(uploaded_files):
                progress = i / len(uploaded_files)
                progress_bar.progress(progress, text=f'Processing {uploaded_file.name}… ({i + 1}/{len(uploaded_files)})')
                result = {'filename': uploaded_file.name, 'size': f'{uploaded_file.size / 1024:.1f} KB', 'status': ' Error', 'chunks': 0, 'error': ''}
                try:
                    from src.ingestion.pipeline import IngestionPipeline
                    from src.ingestion.embedder import Embedder
                    from src.db.vector_store import VectorStore
                    from sqlalchemy import create_engine
                    from sqlalchemy.orm import sessionmaker
                    from src.config import settings
                    import uuid

                    engine = create_engine(settings.internal_db_url)
                    SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
                    session = SessionLocal()

                    embedder = Embedder()
                    vector_store = VectorStore(engine)
                    pipeline = IngestionPipeline(embedder=embedder, vector_store=vector_store, session=session)
                    
                    try:
                        p_id = uuid.UUID(str(st.session_state.project_id))
                    except ValueError:
                        p_id = uuid.UUID('00000000-0000-0000-0000-000000000000')

                    file_tuple = (uploaded_file.getvalue(), uploaded_file.name)
                    ingest_result = pipeline.ingest_files(files=[file_tuple], project_id=p_id)
                    if isinstance(ingest_result, dict):
                        chunks = ingest_result.get('chunks_created', 0)
                        result['chunks'] = chunks
                        result['status'] = ' Success'
                    elif isinstance(ingest_result, list) and len(ingest_result) > 0:
                        r = ingest_result[0]
                        # r is an IngestionResult dataclass
                        result['chunks'] = getattr(r, 'chunks_created', 0)
                        result['status'] = ' Success' if getattr(r, 'success', True) else ' Error'
                        result['error'] = getattr(r, 'error', '') or ''
                    else:
                        result['status'] = ' Success'
                    if result['status'] == ' Success':
                        if uploaded_file.name not in st.session_state.docs_uploaded:
                            st.session_state.docs_uploaded.append(uploaded_file.name)
                        st.session_state.total_chunks += result['chunks']
                except Exception as exc:
                    result['status'] = ' Error'
                    result['error'] = str(exc)
                results.append(result)
            progress_bar.progress(1.0, text='Ingestion complete!')
            st.subheader('Ingestion Results')
            import pandas as pd
            results_df = pd.DataFrame(results)
            st.dataframe(results_df[['filename', 'size', 'status', 'chunks', 'error']], use_container_width=True, hide_index=True, column_config={'filename': st.column_config.TextColumn('File', width='medium'), 'size': st.column_config.TextColumn('Size', width='small'), 'status': st.column_config.TextColumn('Status', width='small'), 'chunks': st.column_config.NumberColumn('Chunks', width='small'), 'error': st.column_config.TextColumn('Error', width='large')})
    st.divider()
    st.subheader('Uploaded Documents')
    if st.session_state.docs_uploaded:
        for idx, doc_name in enumerate(st.session_state.docs_uploaded):
            col_doc, col_del = st.columns([5, 1])
            with col_doc:
                st.write(f' **{doc_name}**')
            with col_del:
                if st.button('', key=f'del_doc_{idx}', help=f'Remove {doc_name}'):
                    st.session_state.docs_uploaded.remove(doc_name)
                    st.rerun()
    else:
        st.info(' **No documents uploaded**\nUpload PDF, DOCX, Excel, or CSV files above to enable document-based retrieval (RAG).')