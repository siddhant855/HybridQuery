import streamlit as st
import traceback
from datetime import datetime, timedelta
st.set_page_config(page_title='Analytics · HybridQuery', page_icon=None, layout='wide', initial_sidebar_state='expanded')
for key, default in {'db_connected': False, 'docs_uploaded': [], 'chat_history': [], 'total_queries': 0, 'project_id': None, 'schema_info': None, 'schema_columns': [], 'total_chunks': 0}.items():
    if key not in st.session_state:
        st.session_state[key] = default
st.markdown('\n    <div style="margin-bottom:1.25rem;">\n        <div class="section-header"> Analytics Dashboard</div>\n        <div class="section-subheader">\n            Monitor query performance, cost distribution, latency trends, and route usage across your sessions.\n        </div>\n    </div>\n    ', unsafe_allow_html=True)

@st.cache_data(ttl=30)
def load_query_logs():
    try:
        from src.db.models import QueryLog
        from src.config import settings
        from sqlalchemy import create_engine
        from sqlalchemy.orm import Session as SASession
        engine = create_engine(settings.internal_db_url)
        with SASession(engine) as session:
            logs = session.query(QueryLog).order_by(QueryLog.created_at.desc()).all()
            records = []
            for log in logs:
                records.append({'id': str(log.id), 'timestamp': log.created_at, 'question': log.question, 'route': log.route, 'latency_ms': log.latency_ms, 'tokens': log.token_count, 'cost_usd': log.cost_usd, 'guardrail_flags': log.guardrail_flags, 'answer': log.answer[:100] + '…' if log.answer and len(log.answer) > 100 else log.answer})
            return records
    except Exception:
        return None
query_logs = load_query_logs()
if query_logs is None:
    query_logs = []
    for i, msg in enumerate(st.session_state.chat_history):
        if msg['role'] == 'assistant' and 'state' in msg:
            state = msg['state']
            query_logs.append({'id': str(i), 'timestamp': datetime.now() - timedelta(minutes=len(st.session_state.chat_history) - i), 'question': st.session_state.chat_history[i - 1]['content'] if i > 0 else '', 'route': state.get('route', 'unknown'), 'latency_ms': state.get('latency_ms', 0), 'tokens': state.get('total_tokens', 0), 'cost_usd': state.get('total_cost', 0.0), 'guardrail_flags': state.get('guardrail_flags', []), 'answer': msg['content'][:100] + '…' if len(msg['content']) > 100 else msg['content']})
import pandas as pd
df_logs = pd.DataFrame(query_logs) if query_logs else pd.DataFrame()
st.markdown('<div class="section-header" style="font-size:1.05rem;"> Filters</div>', unsafe_allow_html=True)
filter_col1, filter_col2, filter_col3 = st.columns([2, 2, 1])
with filter_col1:
    date_range = st.date_input('Date Range', value=(datetime.now().date() - timedelta(days=30), datetime.now().date()), help='Filter queries by date range.')
with filter_col2:
    available_routes = ['SQL', 'RAG', 'Hybrid']
    if not df_logs.empty and 'route' in df_logs.columns:
        available_routes = sorted(df_logs['route'].str.upper().unique().tolist()) or available_routes
    selected_routes = st.multiselect('Route Type', options=available_routes, default=available_routes, help='Filter by query route.')
with filter_col3:
    st.markdown('<br>', unsafe_allow_html=True)
    if st.button(' Refresh', use_container_width=True):
        load_query_logs.clear()
        st.rerun()
if not df_logs.empty:
    if 'timestamp' in df_logs.columns:
        df_logs['timestamp'] = pd.to_datetime(df_logs['timestamp'])
        if isinstance(date_range, tuple) and len(date_range) == 2:
            start_date, end_date = date_range
            mask = (df_logs['timestamp'].dt.date >= start_date) & (df_logs['timestamp'].dt.date <= end_date)
            df_logs = df_logs[mask]
    if 'route' in df_logs.columns and selected_routes:
        df_logs = df_logs[df_logs['route'].str.upper().isin(selected_routes)]
st.markdown('<br>', unsafe_allow_html=True)
if not df_logs.empty:
    total_queries = len(df_logs)
    avg_latency = int(df_logs['latency_ms'].mean()) if 'latency_ms' in df_logs.columns else 0
    total_cost = df_logs['cost_usd'].sum() if 'cost_usd' in df_logs.columns else 0.0
    most_common = df_logs['route'].mode().iloc[0].upper() if 'route' in df_logs.columns and (not df_logs['route'].mode().empty) else '—'
else:
    total_queries = st.session_state.total_queries
    avg_latency = 0
    total_cost = 0.0
    most_common = '—'
m1, m2, m3, m4 = st.columns(4, gap='medium')
with m1:
    st.markdown(f'\n        <div class="metric-card blue">\n            <div class="metric-label">Total Queries</div>\n            <div class="metric-value">{total_queries}</div>\n            <div class="metric-delta">All time</div>\n        </div>\n        ', unsafe_allow_html=True)
with m2:
    st.markdown(f'\n        <div class="metric-card green">\n            <div class="metric-label">Avg Latency</div>\n            <div class="metric-value">{avg_latency:,}ms</div>\n            <div class="metric-delta">Per query</div>\n        </div>\n        ', unsafe_allow_html=True)
with m3:
    st.markdown(f'\n        <div class="metric-card purple">\n            <div class="metric-label">Total Cost</div>\n            <div class="metric-value">${total_cost:.4f}</div>\n            <div class="metric-delta">USD estimated</div>\n        </div>\n        ', unsafe_allow_html=True)
with m4:
    st.markdown(f'\n        <div class="metric-card amber">\n            <div class="metric-label">Top Route</div>\n            <div class="metric-value">{most_common}</div>\n            <div class="metric-delta">Most common</div>\n        </div>\n        ', unsafe_allow_html=True)
st.markdown('<br>', unsafe_allow_html=True)
if not df_logs.empty:
    st.markdown('<div class="section-header" style="font-size:1.15rem;"> Performance Charts</div>', unsafe_allow_html=True)
    chart_col1, chart_col2 = st.columns(2, gap='medium')
    with chart_col1:
        st.markdown('##### Queries by Route')
        if 'route' in df_logs.columns:
            route_counts = df_logs['route'].str.upper().value_counts()
            st.bar_chart(route_counts, color='#667eea')
    with chart_col2:
        st.markdown('##### Latency Over Time')
        if 'timestamp' in df_logs.columns and 'latency_ms' in df_logs.columns:
            latency_df = df_logs.set_index('timestamp')[['latency_ms']].sort_index()
            st.line_chart(latency_df, color='#22d3ee')
    st.markdown('<br>', unsafe_allow_html=True)
    chart_col3, chart_col4 = st.columns(2, gap='medium')
    with chart_col3:
        st.markdown('##### Token Usage by Route')
        if 'route' in df_logs.columns and 'tokens' in df_logs.columns:
            token_by_route = df_logs.groupby(df_logs['route'].str.upper())['tokens'].sum()
            st.bar_chart(token_by_route, color='#10b981')
    with chart_col4:
        st.markdown('##### Cost by Route')
        if 'route' in df_logs.columns and 'cost_usd' in df_logs.columns:
            cost_by_route = df_logs.groupby(df_logs['route'].str.upper())['cost_usd'].sum()
            st.bar_chart(cost_by_route, color='#f59e0b')
    st.markdown('<br>', unsafe_allow_html=True)
    st.markdown('<div class="section-header" style="font-size:1.15rem;"> Query History</div><div class="section-subheader">Full log of all queries with routing, performance, and cost data.</div>', unsafe_allow_html=True)
    display_cols = []
    col_config = {}
    for c in ['timestamp', 'question', 'route', 'latency_ms', 'tokens', 'cost_usd']:
        if c in df_logs.columns:
            display_cols.append(c)
    if display_cols:
        display_df = df_logs[display_cols].copy()
        if 'question' in display_df.columns:
            display_df['question'] = display_df['question'].apply(lambda q: q[:80] + '…' if isinstance(q, str) and len(q) > 80 else q)
        col_config = {'timestamp': st.column_config.DatetimeColumn('Time', width='medium'), 'question': st.column_config.TextColumn('Question', width='large'), 'route': st.column_config.TextColumn('Route', width='small'), 'latency_ms': st.column_config.NumberColumn('Latency (ms)', width='small'), 'tokens': st.column_config.NumberColumn('Tokens', width='small'), 'cost_usd': st.column_config.NumberColumn('Cost ($)', format='%.5f', width='small')}
        st.dataframe(display_df, use_container_width=True, hide_index=True, column_config={k: v for k, v in col_config.items() if k in display_cols})
    else:
        st.dataframe(df_logs, use_container_width=True, hide_index=True)
else:
    st.markdown('\n        <div class="empty-state">\n            <div class="empty-icon"></div>\n            <div class="empty-title">No query data yet</div>\n            <div class="empty-desc">\n                Start asking questions on the <strong> Query</strong> page.\n                Analytics will appear here as you interact with the system.\n            </div>\n        </div>\n        ', unsafe_allow_html=True)