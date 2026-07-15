import streamlit as st
import time
import uuid
try:
    from src.agents.graph import run_query
except ImportError:
    run_query = None
st.set_page_config(page_title='Query', page_icon=None, layout='wide')
st.title(' Query Interface')
if not st.session_state.get('db_connected') and (not st.session_state.get('docs_uploaded')):
    st.warning(' No data connected. Please connect a database or upload documents in the Connect Data tab before querying.')
    st.stop()
if 'trace_session_id' not in st.session_state:
    st.session_state.trace_session_id = uuid.uuid4().hex
for msg in st.session_state.chat_history:
    with st.chat_message(msg['role']):
        st.markdown(msg['content'])
        if 'sql' in msg:
            with st.expander(' SQL Provenance'):
                st.code(msg['sql'], language='sql')
        if 'route' in msg:
            st.caption(f"Route: `{msg['route']}`")
if (question := st.chat_input('Ask a question about your data...')):
    st.session_state.chat_history.append({'role': 'user', 'content': question})
    with st.chat_message('user'):
        st.markdown(question)
    with st.chat_message('assistant'):
        if run_query is None:
            st.error('Backend not initialized. Could not run query.')
        else:
            with st.status(' Agents are thinking...', expanded=True) as status:
                st.write('Calling LangGraph pipeline...')
                try:
                    result = run_query(question, st.session_state.project_id, session_id=st.session_state.trace_session_id)
                    st.write(' Pipeline finished.')
                    for hop in result.get('agent_hops', []):
                        status.write(f"- {hop['agent']}: {hop['status']} ({hop['duration_ms']}ms)")
                    status.update(label='Done!', state='complete', expanded=False)
                    answer = result.get('output_redacted', result.get('final_answer', result.get('rag_answer', 'No answer generated.')))
                    st.markdown(answer)
                    sql = result.get('sql_validation', {}).get('sanitized_sql', '')
                    route = result.get('route', 'unknown')
                    msg_data = {'role': 'assistant', 'content': answer, 'route': route}
                    if sql:
                        msg_data['sql'] = sql
                        with st.expander(' SQL Provenance'):
                            st.code(sql, language='sql')
                    st.session_state.chat_history.append(msg_data)
                except Exception as e:
                    st.error(f'Error running pipeline: {str(e)}')
                    status.update(label='Failed', state='error', expanded=True)